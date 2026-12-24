"""A responsive RC endpoint cannot replace measured filesystem readiness."""

import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_mount_boundaries import mount_service
from test_mount_recovery_integration import fixture as mount_fixture
from test_mount_recovery_integration import idle

from btclone.application.mount_supervision import MountSupervisor
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.mount_recovery import MAX_ATTEMPTS, RecoveryPolicy, retry_delay
from btclone.domain.mounts import MountState


@pytest.fixture
def unready_mount(unit_configs, monkeypatch):
    """Use the real service/store/RC parser with a missing filesystem probe."""
    service, profile, process = mount_service(unit_configs)
    process.context = SimpleNamespace(
        binding=SimpleNamespace(path=str(process.cache / "config"), observation="same"),
        rclone_version="1.76.0",
    )
    process.filesystem_ready.return_value = False
    monkeypatch.setattr(
        "btclone.application.mount_supervision.observe", lambda path: "same"
    )
    clock = {"monotonic": 1000.0, "utc": 1800000000.0}
    monkeypatch.setattr(
        "btclone.application.mount_supervision.time.monotonic",
        lambda: clock["monotonic"],
    )
    monkeypatch.setattr(
        "btclone.application.mount_supervision.time.time", lambda: clock["utc"]
    )
    monkeypatch.setattr(
        "btclone.application.mount_supervision.secrets.randbelow", lambda bound: 0
    )
    monkeypatch.setattr(
        service, "start", MagicMock(side_effect=AssertionError("live mount restarted"))
    )
    service.supervisor.launched(profile.profile_id)
    return service, profile.profile_id, process, clock


@pytest.mark.parametrize("automatic", [False, True])
def test_live_control_grace_requires_a_fresh_failure_after_ten_seconds(
    unready_mount, automatic
):
    service, identity, process, clock = unready_mount
    supervisor = service.supervisor
    process.filesystem_ready.return_value = True
    if automatic:
        supervisor.enable(identity)
    assert supervisor.inspect(identity).ready
    policy = supervisor.store.read(identity)
    working = process.call.side_effect

    def interrupt():
        process.rc_verified = False
        process.call.side_effect = OperationError(Issue.RC)

    def recover():
        process.rc_verified = True
        process.call.side_effect = working
        result = supervisor.inspect(identity)
        assert result.ready and not result.rc_grace_active

    # Separate short outages must never accumulate or use the retry budget.
    for _ in range(MAX_ATTEMPTS + 1):
        interrupt()
        start = clock["monotonic"]
        for elapsed in (0, 3, 9.99):
            clock["monotonic"] = start + elapsed
            clock["utc"] += 1000
            calls = process.call.call_count
            result = supervisor.inspect(identity)
            assert process.call.call_count > calls
            assert result.rc_grace_active and result.attention_issue == Issue.RC
            assert not result.ready and not result.writes.clear
            assert result.retry_attempts == result.retry_at == 0
            assert supervisor.store.read(identity) == policy
            assert identity not in supervisor.monotonic_due
        clock["monotonic"] = start + 11
        recover()

    interrupt()
    assert supervisor.inspect(identity).rc_grace_active
    clock["monotonic"] += 10
    confirmed = supervisor.inspect(identity)
    assert not confirmed.rc_grace_active and confirmed.issue == Issue.RC
    assert confirmed.retry_attempts == int(automatic)
    assert (identity in supervisor.monotonic_due) == automatic
    assert not supervisor.inspect(identity).rc_grace_active
    if automatic:
        clock["monotonic"] = supervisor.monotonic_due[identity]
        assert supervisor.inspect(identity).retry_attempts == 2
        clock["monotonic"] = supervisor.monotonic_due[identity]
    recover()
    assert supervisor.store.read(identity).attempts == (2 if automatic else 0)
    interrupt()
    assert supervisor.inspect(identity).rc_grace_active
    service.start.assert_not_called()
    process.dispose.assert_not_called()


def test_control_failure_before_first_ready_sample_is_immediate(unready_mount):
    service, identity, process, _ = unready_mount
    service.supervisor.enable(identity)
    process.rc_verified = False
    process.call.side_effect = OperationError(Issue.RC)
    result = service.supervisor.inspect(identity)
    assert result.issue == Issue.RC and not result.rc_grace_active
    assert result.retry_attempts == 1


def test_missing_filesystem_is_actionable_without_automatic_consent(unready_mount):
    service, identity, process, _ = unready_mount
    observation = service.supervisor.inspect(identity)
    assert observation.state == MountState.DEGRADED and not observation.ready
    assert observation.rc and observation.issue == Issue.MOUNT_START
    assert not observation.automatic and observation.retry_attempts == 0
    assert observation.retry_at == 0 and not service.supervisor.monotonic_due
    assert service.store.previous(identity) and process.alive()
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_missing_filesystem_uses_bounded_backoff_and_keeps_owned_data(unready_mount):
    service, identity, process, clock = unready_mount
    supervisor = service.supervisor
    retained = service.store.previous(identity)
    payload = process.cache / "retained.bin"
    payload.write_bytes(b"retained cache must survive readiness faults")
    supervisor.enable(identity)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        result = supervisor.inspect(identity)
        delay = retry_delay(attempt, 0)
        assert result.state == MountState.DEGRADED
        assert result.issue == Issue.MOUNT_START and not result.ready
        assert result.retry_attempts == attempt and result.automatic
        policy = supervisor.store.read(identity)
        assert policy.attempts == attempt and policy.issue == Issue.MOUNT_START
        assert policy.due == clock["utc"] + delay == result.retry_at
        assert supervisor.monotonic_due[identity] == clock["monotonic"] + delay
        calls = process.call.call_count
        waiting = supervisor.inspect(identity)
        assert not waiting.ready and not waiting.writes.clear
        assert waiting.writes.queued is None
        assert process.call.call_count == calls
        clock["monotonic"] += delay
        clock["utc"] += delay
    for _ in range(3):
        result = supervisor.inspect(identity)
        assert result.state == MountState.NEEDS_ACTION
        assert result.issue == Issue.MOUNT_START
        assert result.retry_attempts == MAX_ATTEMPTS
        assert not result.ready and not result.writes.clear
        assert process.call.call_count == calls
    assert service.processes[identity] is process and process.alive()
    assert service.store.previous(identity) == retained
    assert payload.read_bytes() == b"retained cache must survive readiness faults"
    process.dispose.assert_not_called()
    service.start.assert_not_called()


@pytest.mark.parametrize("previous_issue", [Issue.TIMEOUT, Issue.RC, Issue.MOUNT_START])
@pytest.mark.parametrize("authorized", [False, True])
def test_only_verified_readiness_clears_an_existing_health_fault(
    unready_mount, previous_issue, authorized
):
    service, identity, process, clock = unready_mount
    supervisor = service.supervisor
    if authorized:
        supervisor.enable(identity)
    supervisor.store.write(
        identity, RecoveryPolicy(True, True, 1, clock["utc"], previous_issue)
    )
    supervisor.monotonic_due[identity] = clock["monotonic"]
    result = supervisor.inspect(identity)
    assert not result.ready and result.issue == Issue.MOUNT_START
    policy = supervisor.store.read(identity)
    assert policy.attempts == (2 if authorized else 1)
    assert policy.issue == (Issue.MOUNT_START if authorized else previous_issue)
    if authorized:
        # Neither wall-clock jumps nor extra polls bypass the monotonic delay.
        calls = process.call.call_count
        clock["utc"] += 100000
        process.filesystem_ready.return_value = True
        assert not supervisor.inspect(identity).ready
        assert process.call.call_count == calls
        clock["monotonic"] = supervisor.monotonic_due[identity]
    else:
        process.filesystem_ready.return_value = True
    healthy = supervisor.inspect(identity)
    assert healthy.ready and healthy.state == MountState.MOUNTED
    assert healthy.issue == Issue.NONE
    policy = supervisor.store.read(identity)
    assert policy.attempts == (2 if authorized else 1)
    assert policy.due == 0 and policy.issue == Issue.NONE
    assert identity not in supervisor.monotonic_due
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_manual_health_reset_and_manager_restart_cannot_authorize_replay(unready_mount):
    service, identity, process, _ = unready_mount
    supervisor = service.supervisor
    supervisor.enable(identity)
    supervisor.store.write(
        identity, RecoveryPolicy(True, True, MAX_ATTEMPTS, 100, Issue.MOUNT_START)
    )
    assert supervisor.inspect(identity).state == MountState.NEEDS_ACTION
    assert not MountSupervisor(service).inspect(identity).automatic
    retried = supervisor.retry(identity, live_only=True)
    assert retried.issue == Issue.MOUNT_START and not retried.ready
    assert not supervisor.pending()
    assert supervisor.store.read(identity) == RecoveryPolicy(True)
    process.filesystem_ready.return_value = True
    assert supervisor.inspect(identity).ready
    service.start.assert_not_called()
    process.dispose.assert_not_called()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_pending_write_survives_readiness_exhaustion_and_manual_health_reset(
    configs, monkeypatch, mode, source
):
    """Inject only readiness loss; use real RC, VFS data, binding and owned process."""
    _, service, profile, backend = mount_fixture(
        configs, monkeypatch, mode, source, delay=10
    )
    identity = profile.profile_id
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        owned = process.process
        retained = service.store.previous(identity)
        payload = b"Retain queued bytes through readiness exhaustion\x00\xff"
        (Path(process.target + "\\") / "pending.bin").write_bytes(payload)
        deadline = time.monotonic() + 5
        while service.inspect(identity).writes.queued != 1:
            assert time.monotonic() < deadline
            time.sleep(0.1)
        service.supervisor.enable(identity)
        with monkeypatch.context() as fault:
            fault.setattr(process, "filesystem_ready", lambda: False)
            fault.setattr(
                service,
                "start",
                lambda *args, **kwargs: pytest.fail("a live mount must not restart"),
            )
            for attempt in range(1, MAX_ATTEMPTS + 1):
                if attempt > 1:
                    service.supervisor.monotonic_due[identity] = 0
                observed = service.supervisor.inspect(identity)
                assert observed.state == MountState.DEGRADED and not observed.ready
                assert observed.issue == Issue.MOUNT_START
                assert observed.writes.queued is not None
                assert observed.rc
                assert observed.retry_attempts == attempt
            exhausted = service.supervisor.inspect(identity)
            assert exhausted.state == MountState.NEEDS_ACTION
            assert not exhausted.writes.clear
            assert exhausted.retry_attempts == MAX_ATTEMPTS
            assert service.processes[identity] is process
            assert process.process is owned and process.alive()
            assert service.store.previous(identity) == retained
        # Restoring the probe alone does not replenish or bypass the budget.
        assert service.supervisor.inspect(identity).state == MountState.NEEDS_ACTION
        healthy = service.supervisor.retry(identity, live_only=True)
        assert healthy.ready and healthy.issue == Issue.NONE
        assert service.supervisor.store.read(identity) == RecoveryPolicy(True)
        assert not service.supervisor.pending() and process.process is owned
        uploaded = backend / "pending.bin"
        idle(service, identity, uploaded=uploaded)
        assert uploaded.read_bytes() == payload
        assert service.stop(identity, writers_closed=True).state == MountState.STOPPED
        assert service.store.previous(identity) is None
    finally:
        if service.active():
            service.stop(identity, force=True)
