"""Saved recovery consent cannot itself launch or replay an interrupted mount."""

import json
from dataclasses import asdict, replace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_mount_boundaries import profile
from test_mount_supervision import supervised as supervised

from btclone.application.mount_supervision import MountSupervisor
from btclone.domain.models import Issue, OperationError
from btclone.domain.mount_recovery import RecoveryPolicy
from btclone.domain.mounts import MountObservation, MountState
from btclone.infrastructure.mount_recovery_store import RecoveryStore
from btclone.infrastructure.mount_store import MountStore, decode


@pytest.mark.parametrize("invalid", [1, 0, None, "true", [], {}])
def test_recovery_preference_requires_an_actual_boolean(workspace, invalid):
    with pytest.raises(OperationError, match="mount_input"):
        profile(automatic_recovery=invalid)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    with pytest.raises(OperationError, match="mount_input"):
        store.set_automatic_recovery(item.profile_id, invalid)
    raw = asdict(item)
    raw["automatic_recovery"] = invalid
    with pytest.raises(OperationError, match="state_storage"):
        decode(json.dumps(raw))
    assert store.profiles() == (item,)


def test_legacy_profile_is_disabled_without_rewriting_or_migrating_session_consent(
    workspace,
):
    store = MountStore(workspace)
    item = profile()
    raw = asdict(item)
    del raw["automatic_recovery"]
    value = json.dumps(raw)
    with store.connect() as db:
        db.execute("INSERT INTO profiles VALUES (?,?)", (item.profile_id, value))
    policies = RecoveryStore(store)
    policies.write(item.profile_id, RecoveryPolicy(True, True, 3))
    assert MountStore(workspace).profiles() == (item,)
    with store.connect() as db:
        assert db.execute("SELECT value FROM profiles").fetchone()[0] == value
    assert policies.read(item.profile_id).automatic


@pytest.mark.parametrize("retained", [False, True])
def test_preference_update_preserves_other_profiles_settings_and_launches(
    workspace, retained
):
    store = MountStore(workspace)
    item, other = profile(), profile()
    store.save(item)
    store.save(other)
    policies = RecoveryStore(store)
    policy = RecoveryPolicy(True, True, 4, 100, Issue.RC)
    policies.write(item.profile_id, policy)
    if retained:
        store.launch(item.profile_id, "Z:", "C:/retained-cache")
    previous = store.previous(item.profile_id)
    for enabled in (True, False, True):
        store.set_automatic_recovery(item.profile_id, enabled)
        profiles = MountStore(workspace).profiles()
        assert set(profiles) == {replace(item, automatic_recovery=enabled), other}
        assert store.previous(item.profile_id) == previous
        assert policies.read(item.profile_id) == policy
    if retained:
        with pytest.raises(OperationError, match="mount_busy"):
            store.save(replace(item, target="Y:"))
        with pytest.raises(OperationError, match="mount_busy"):
            store.delete(item.profile_id)
    with pytest.raises(OperationError, match="mount_input"):
        store.set_automatic_recovery(str(uuid4()), True)


@pytest.mark.parametrize("bad", ["broken", "identity"])
def test_corrupt_profile_cannot_be_repaired_by_toggling_recovery(workspace, bad):
    store = MountStore(workspace)
    item = profile()
    value = "{" if bad == "broken" else json.dumps(asdict(profile()))
    with store.connect() as db:
        db.execute("INSERT INTO profiles VALUES (?,?)", (item.profile_id, value))
    with pytest.raises(OperationError, match="state_storage"):
        store.set_automatic_recovery(item.profile_id, True)
    with store.connect() as db:
        assert db.execute("SELECT value FROM profiles").fetchone()[0] == value


@pytest.mark.parametrize("retained", [False, True])
def test_enable_stopped_or_retained_saves_without_arming_or_launching(
    supervised, retained
):
    supervisor, service, item, process = supervised
    identity = item.profile_id
    service.processes.clear()
    service.inspect.return_value = MountObservation(identity, retained=retained)
    if retained:
        service.store.launch(identity, "Z:", "C:/retained-cache")
        supervisor.store.write(identity, RecoveryPolicy(True, True, 3))
    previous = service.store.previous(identity)
    supervisor.enable(identity)
    assert service.store.profiles()[0].automatic_recovery
    assert not supervisor.pending() and not supervisor.inspect(identity).automatic
    assert supervisor.store.read(identity).attempts == (3 if retained else 0)
    rebuilt = MountSupervisor(service)
    rebuilt.inspect(identity)
    assert not rebuilt.pending()
    assert service.store.previous(identity) == previous
    service.start.assert_not_called()
    process.dispose.assert_not_called()


def test_saved_preference_arms_new_launch_but_never_resets_automatic_attempts(
    supervised,
):
    supervisor, service, item, process = supervised
    identity = item.profile_id
    service.store.set_automatic_recovery(identity, True)
    supervisor.store.write(identity, RecoveryPolicy(True, True, 5, 100, Issue.RC))
    supervisor.launched(identity)
    assert supervisor.authorized[identity] is process.context
    assert supervisor.store.read(identity) == RecoveryPolicy(True, True)
    for attempt in range(1, 6):
        supervisor.store.write(identity, RecoveryPolicy(True, True, attempt))
        supervisor.launched(identity)
        assert supervisor.store.read(identity).attempts == attempt
    supervisor.pause(identity, stopped=True)
    assert service.store.profiles()[0].automatic_recovery
    assert not supervisor.pending()
    supervisor.launched(identity)
    assert supervisor.store.read(identity) == RecoveryPolicy(True, True)
    assert supervisor.pending()


def test_launched_requires_an_owned_process_handle(supervised):
    supervisor, service, item, process = supervised
    service.store.set_automatic_recovery(item.profile_id, True)
    process.process = None
    for _ in range(2):
        with pytest.raises(OperationError, match="mount_busy"):
            supervisor.launched(item.profile_id)
        assert not supervisor.pending()
        service.processes.clear()


@pytest.mark.parametrize("fault", ["read", "write"])
def test_pause_storage_failure_revokes_replay_without_clearing_preference(
    supervised, monkeypatch, fault
):
    supervisor, service, item, process = supervised
    supervisor.enable(item.profile_id)
    monkeypatch.setattr(
        supervisor.store,
        fault,
        MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
    )
    with pytest.raises(OperationError, match="state_storage"):
        supervisor.pause(item.profile_id)
    assert not supervisor.pending() and not supervisor.monotonic_due
    assert service.store.profiles()[0].automatic_recovery
    process.dispose.assert_not_called()
    service.start.assert_not_called()


@pytest.mark.parametrize("fault", ["preference", "policy"])
def test_failed_disable_still_revokes_replay_and_preserves_owned_data(
    supervised, monkeypatch, fault
):
    supervisor, service, item, process = supervised
    supervisor.enable(item.profile_id)
    if fault == "preference":
        target, method = service.store, "set_automatic_recovery"
    else:
        target, method = supervisor.store, "write"
    monkeypatch.setattr(
        target, method, MagicMock(side_effect=OperationError(Issue.STATE_STORAGE))
    )
    with pytest.raises(OperationError, match="state_storage"):
        supervisor.disable(item.profile_id)
    assert not supervisor.pending() and not supervisor.monotonic_due
    assert service.store.profiles()[0].automatic_recovery == (fault == "preference")
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_disable_is_durable_and_new_start_stays_manual(supervised):
    supervisor, service, item, process = supervised
    supervisor.enable(item.profile_id)
    supervisor.disable(item.profile_id)
    assert not service.store.profiles()[0].automatic_recovery
    assert not supervisor.pending()
    supervisor.launched(item.profile_id)
    assert not supervisor.pending()
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_policy_write_failure_does_not_arm_a_new_launch(supervised, monkeypatch):
    supervisor, service, item, _ = supervised
    service.store.set_automatic_recovery(item.profile_id, True)
    monkeypatch.setattr(
        supervisor.store,
        "write",
        MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
    )
    with pytest.raises(OperationError, match="state_storage"):
        supervisor.launched(item.profile_id)
    assert not supervisor.pending()


def test_regular_start_result_exposes_effective_saved_recovery(supervised):
    supervisor, service, item, process = supervised
    service.store.set_automatic_recovery(item.profile_id, True)
    service.processes.clear()
    service.store.previous = MagicMock(return_value=None)

    def start(*args, **kwargs):
        service.processes[item.profile_id] = process
        supervisor.launched(item.profile_id)
        return MountObservation(
            item.profile_id, MountState.MOUNTED, pid=123, ready=True
        )

    service.start.side_effect = start
    result = supervisor.retry(item.profile_id, recover=False)
    assert result.automatic and result.ready and supervisor.pending()
