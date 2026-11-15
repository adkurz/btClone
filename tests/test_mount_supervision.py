"""Persistent budgets and negative recovery paths never touch arbitrary processes."""

import math
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_mount_boundaries import profile

from btclone.application.mount_supervision import MountSupervisor
from btclone.domain.models import Issue, OperationError
from btclone.domain.mount_recovery import MAX_ATTEMPTS, RecoveryPolicy, retry_delay
from btclone.domain.mounts import MountObservation, MountState, WriteStatus
from btclone.infrastructure.mount_recovery_store import RecoveryStore
from btclone.infrastructure.mount_store import MountStore


@pytest.fixture
def supervised(workspace, monkeypatch):
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    service = MagicMock()
    service.store = store
    service.profiles.return_value = (item,)
    service.profile.side_effect = lambda identity: next(
        p for p in store.profiles() if p.profile_id == identity
    )
    context = SimpleNamespace(
        binding=SimpleNamespace(path=str(workspace / "config"), observation="same")
    )
    process = MagicMock()
    process.force_requested = False
    process.live_configuration = None
    process.process = SimpleNamespace(pid=123)
    process.context = context
    process.profile = item
    process.cache = workspace
    service.processes = {item.profile_id: process}
    service.configurations.verified_active.return_value = context.binding
    observation = MountObservation(
        item.profile_id,
        MountState.MOUNTED,
        "Z:",
        123,
        True,
        True,
        writes=WriteStatus(0, 0, 0, 0, False),
    )
    service.inspect.return_value = observation
    service.observations = {item.profile_id: observation}
    monkeypatch.setattr(
        "btclone.application.mount_supervision.observe", lambda path: "same"
    )
    monkeypatch.setattr(
        "btclone.application.mount_supervision.shutil.disk_usage",
        lambda path: SimpleNamespace(free=10**12),
    )
    supervisor = MountSupervisor(service)
    return supervisor, service, item, process


@pytest.mark.parametrize(
    "changes",
    [
        dict(attempts=-1),
        dict(attempts=True),
        dict(attempts=6),
        dict(due=math.inf),
        dict(due=-1),
        dict(due="5"),
        dict(desired=1),
        dict(automatic=None),
        dict(issue="rc"),
    ],
)
def test_policy_rejects_corruption(changes):
    with pytest.raises(OperationError, match="state_storage"):
        RecoveryPolicy(**changes)


def test_jitter_and_budget_bounds():
    assert [retry_delay(i, 0) for i in range(1, 6)] == [5, 10, 20, 40, 80]
    assert retry_delay(5, 1) == 100
    for attempt, jitter in [(0, 0), (6, 0), (1, -1), (1, 2)]:
        with pytest.raises(ValueError):
            retry_delay(attempt, jitter)


def test_manual_resume_requires_matching_reviewed_intent(supervised):
    supervisor, service, item, _ = supervised
    service.processes.clear()
    with pytest.raises(OperationError, match="mount_recovery"):
        supervisor.retry(item.profile_id, recover=True)
    service.store.launch(item.profile_id, "Z:", "C:/test-cache")
    with pytest.raises(OperationError, match="mount_recovery"):
        supervisor.retry(item.profile_id, recover=False)
    service.start.assert_not_called()


@pytest.mark.parametrize("retained", [False, True])
@pytest.mark.parametrize(
    "failure", [OperationError(Issue.VERSION), RuntimeError("private")]
)
def test_manual_failure_keeps_safe_actionable_diagnosis(supervised, retained, failure):
    supervisor, service, item, _ = supervised
    service.processes.clear()
    if retained:
        service.store.launch(item.profile_id, "Z:", "C:/test-cache")
    service.start.side_effect = failure
    with pytest.raises(type(failure)):
        supervisor.retry(item.profile_id)
    expected = (
        Issue.MOUNT_RECOVERY
        if retained
        else Issue.VERSION
        if isinstance(failure, OperationError)
        else Issue.UNEXPECTED
    )
    assert supervisor.store.read(item.profile_id).issue == expected
    service.failed_operation.assert_called_once_with(item.profile_id, expected)


@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("fault", ["read", "write"])
def test_full_or_corrupt_policy_storage_revokes_replay_and_zero_claims(
    supervised, monkeypatch, active, fault
):
    supervisor, service, item, process = supervised
    identity = item.profile_id
    supervisor.enable(identity)
    if not active:
        service.processes.clear()
    if fault == "read":
        monkeypatch.setattr(
            supervisor.store,
            "read",
            MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
        )
    else:
        monkeypatch.setattr(
            supervisor.store,
            "write",
            MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
        )
        service.inspect.return_value = (
            replace(service.inspect.return_value, writes=WriteStatus(1, 0, 1, 0))
            if active
            else MountObservation(identity)
        )
    result = supervisor.inspect(identity)
    assert (
        result.state == MountState.NEEDS_ACTION and result.issue == Issue.STATE_STORAGE
    )
    assert result.pid == (123 if active else None)
    assert not result.ready and not result.rc and not result.writes.clear
    assert result.writes.queued is None and not supervisor.pending()
    assert not result.automatic
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_observed_automatic_state_is_current_session_authority(supervised):
    supervisor, service, item, _ = supervised
    identity = item.profile_id
    assert not supervisor.inspect(identity).automatic
    supervisor.enable(identity)
    assert supervisor.inspect(identity).automatic
    assert not MountSupervisor(service).inspect(identity).automatic
    supervisor.pause(identity)
    assert not supervisor.inspect(identity).automatic


def test_nonstorage_policy_failure_is_not_hidden(supervised, monkeypatch):
    supervisor, _, item, _ = supervised
    monkeypatch.setattr(
        supervisor.store,
        "read",
        MagicMock(side_effect=OperationError(Issue.CONFIG_CONTEXT)),
    )
    with pytest.raises(OperationError, match="config_context"):
        supervisor.inspect(item.profile_id)


def test_unexpected_live_configuration_read_revokes_replay_before_reporting(
    supervised, monkeypatch
):
    supervisor, service, item, process = supervised
    supervisor.enable(item.profile_id)
    monkeypatch.setattr(
        "btclone.application.mount_supervision.observe",
        MagicMock(side_effect=RuntimeError("private-read-canary")),
    )
    with pytest.raises(RuntimeError):
        supervisor.inspect(item.profile_id)
    assert not supervisor.pending()
    assert supervisor.store.read(item.profile_id).issue == Issue.UNEXPECTED
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_persistent_budget_restart_and_pause(supervised):
    supervisor, service, item, process = supervised
    identity = item.profile_id
    assert supervisor.store.read(identity) == RecoveryPolicy()
    supervisor.enable(identity)
    assert supervisor.pending()
    supervisor.store.write(identity, RecoveryPolicy(True, True, 4, 100, Issue.RC))
    supervisor.launched(identity)
    assert supervisor.store.read(identity).attempts == 4
    process.alive.return_value = False
    service.processes.clear()
    service.inspect.return_value = MountObservation(
        identity, issue=Issue.MOUNT_RECOVERY, retained=True
    )
    rebuilt = MountSupervisor(service)
    result = rebuilt.inspect_all()[0]
    assert result.state == MountState.NEEDS_ACTION and result.retry_attempts == 4
    service.start.assert_not_called()
    supervisor.pause(identity, stopped=True)
    assert not supervisor.pending() and not supervisor.store.read(identity).desired
    assert supervisor.inspect(identity).issue == Issue.MOUNT_RECOVERY


@pytest.mark.parametrize(
    "column,value",
    [
        ("desired", 7),
        ("automatic", -1),
        ("attempts", 99),
        ("due", -3),
        ("issue", "unsafe"),
    ],
)
def test_database_corruption_fails_closed(supervised, column, value):
    supervisor, service, item, _ = supervised
    supervisor.enable(item.profile_id)
    with service.store.connect() as db:
        db.execute(f"UPDATE recovery SET {column}=?", (value,))
    with pytest.raises(OperationError):
        RecoveryStore(service.store).read(item.profile_id)


def dead(supervised):
    supervisor, service, item, process = supervised
    supervisor.enable(item.profile_id)
    process.alive.return_value = False
    service.processes.clear()
    service.inspect.return_value = MountObservation(
        item.profile_id, MountState.STOPPED, issue=Issue.MOUNT_RECOVERY, retained=True
    )
    return supervisor, service, item


def test_backoff_charges_before_launch_and_exhausts(supervised):
    supervisor, service, item = dead(supervised)
    identity = item.profile_id

    def failed_start(*args, **kwargs):
        policy = supervisor.store.read(identity)
        assert policy.attempts == service.start.call_count
        return MountObservation(identity, MountState.FAILED, issue=Issue.MOUNT_START)

    service.start.side_effect = failed_start
    for count in range(MAX_ATTEMPTS):
        result = supervisor.inspect(identity)
        assert result.state == MountState.RECOVERING and result.retry_at > 0
        assert supervisor.inspect(identity).state == MountState.RECOVERING
        assert service.start.call_count == count
        supervisor.monotonic_due[identity] = 0
        supervisor.inspect(identity)
        assert supervisor.store.read(identity).attempts == count + 1
    assert supervisor.inspect(identity).state == MountState.NEEDS_ACTION
    assert service.start.call_count == MAX_ATTEMPTS


@pytest.mark.parametrize(
    "failure",
    [
        Issue.CONFIG_LOCKED,
        Issue.CONFIG_CONFLICT,
        Issue.MOUNT_BUSY,
        Issue.MOUNT_IDENTITY,
        Issue.VERSION,
    ],
)
def test_retry_failure_disarms_replay(supervised, failure):
    supervisor, service, item = dead(supervised)
    supervisor.inspect(item.profile_id)
    supervisor.monotonic_due[item.profile_id] = 0
    service.start.side_effect = OperationError(failure)
    result = supervisor.inspect(item.profile_id)
    assert result.issue == failure and result.state == MountState.NEEDS_ACTION
    assert not supervisor.pending()
    supervisor.inspect(item.profile_id)
    assert service.start.call_count == 1


@pytest.mark.parametrize(
    "failure", ["changed", "locked", "unexpected", "launch_unexpected"]
)
def test_automatic_review_errors_never_loop(supervised, failure):
    supervisor, service, item = dead(supervised)
    if failure == "changed":
        service.configurations.verified_active.return_value = object()
    elif failure == "locked":
        service.configurations.verified_active.side_effect = OperationError(
            Issue.CONFIG_LOCKED
        )
    elif failure == "unexpected":
        service.configurations.verified_active.side_effect = RuntimeError("private")
    else:
        supervisor.inspect(item.profile_id)
        supervisor.monotonic_due[item.profile_id] = 0
        service.start.side_effect = RuntimeError("private")
    if "unexpected" in failure:
        with pytest.raises(RuntimeError):
            supervisor.inspect(item.profile_id)
    else:
        assert supervisor.inspect(item.profile_id).state == MountState.NEEDS_ACTION
    assert not supervisor.pending()


@pytest.mark.parametrize("fault", ["changed", "missing", "space", "writes", "healthy"])
def test_live_faults_preserve_owned_process(supervised, monkeypatch, fault):
    supervisor, service, item, process = supervised
    supervisor.enable(item.profile_id)
    if fault == "changed":
        monkeypatch.setattr(
            "btclone.application.mount_supervision.observe", lambda path: "new"
        )
    if fault == "missing":

        def missing(path):
            raise OperationError(Issue.CONFIG_MISSING)

        monkeypatch.setattr("btclone.application.mount_supervision.observe", missing)
    if fault == "space":
        monkeypatch.setattr(
            "btclone.application.mount_supervision.shutil.disk_usage",
            lambda path: SimpleNamespace(free=0),
        )
    if fault == "writes":
        service.inspect.return_value = replace(
            service.inspect.return_value, writes=WriteStatus(1, 0, 1, 0)
        )
    result = supervisor.inspect(item.profile_id)
    assert (result.state == MountState.NEEDS_ACTION) == (fault != "healthy")
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_live_rc_backoff_and_manual_budget_reset(supervised):
    supervisor, service, item, process = supervised
    identity = item.profile_id
    supervisor.enable(identity)
    service.inspect.return_value = replace(
        service.inspect.return_value,
        state=MountState.DEGRADED,
        issue=Issue.RC,
        ready=False,
        rc=False,
    )
    first = supervisor.inspect(identity)
    assert first.retry_attempts == 1
    calls = service.inspect.call_count
    assert not supervisor.inspect(identity).ready
    assert service.inspect.call_count == calls
    supervisor.monotonic_due[identity] = 0
    service.inspect.return_value = replace(
        service.inspect.return_value,
        state=MountState.MOUNTED,
        issue=Issue.NONE,
        ready=True,
        rc=True,
    )
    assert supervisor.inspect(identity).ready
    assert supervisor.store.read(identity).attempts == 1
    supervisor.store.write(identity, RecoveryPolicy(True, True, 5, 1, Issue.RC))
    assert supervisor.inspect(identity).state == MountState.NEEDS_ACTION
    assert supervisor.retry(identity).pid == 123
    assert supervisor.store.read(identity) == RecoveryPolicy(True)
    assert not supervisor.pending()
    supervisor.enable(identity)
    assert supervisor.store.read(identity).attempts == 0
    assert supervisor.retry(identity).pid == 123
    service.start.assert_not_called()
    process.alive.return_value = False
    supervisor.enable(identity)
    assert not supervisor.pending()
    service.processes.clear()
    supervisor.enable(identity)
    assert service.store.profiles()[0].automatic_recovery
    assert not supervisor.pending()
    service.start.return_value = MountObservation(identity, MountState.MOUNTED)
    assert supervisor.retry(identity).state == MountState.MOUNTED
