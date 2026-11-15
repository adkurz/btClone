"""Unsafe source changes, stale rclone data and repeat failures stay actionable."""

from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from remote_servers import oauth_token as token

from btclone.application.mount_configuration import reconcile, refresh
from btclone.application.mount_supervision import MountSupervisor
from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
    LaunchContext,
    Observation,
)
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.domain.mount_recovery import RecoveryPolicy
from btclone.domain.mounts import CacheMode, MountObservation, MountState, WriteStatus


@pytest.fixture
def refreshable(workspace, monkeypatch):
    path = str(workspace / "config.conf")
    expected = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        path,
        str(workspace),
        Observation(
            path, path, "0" * 64, "original", ConfigProtectionMode.PLAINTEXT, True, True
        ),
        location_context=(("HOME", "C:/approved"),),
    )
    original = {"disk": {"type": "local", "token": token()}}
    current = {"disk": {"type": "local", "token": token(access_token="renewed-canary")}}
    live = LiveConfiguration(expected)
    process = MagicMock()
    process.live_configuration = live
    process.call.return_value = current
    observed = replace(expected.observation, sha256="1" * 64, identity="new")
    observe = MagicMock(return_value=observed)
    monkeypatch.setattr("btclone.application.mount_configuration.observe", observe)
    monkeypatch.setattr(
        "btclone.application.mount_configuration.location_context",
        lambda source: expected.location_context,
    )
    monkeypatch.setattr(
        "btclone.application.mount_configuration.config_lease",
        lambda identity: nullcontext(),
    )
    service = MagicMock()
    config = service.configurations
    config.repository.active.return_value = expected
    config.definitions.return_value = current
    config.observe_binding.side_effect = lambda binding, **kw: replace(
        binding, observation=observe(binding.path)
    )
    config.with_remote_rows.side_effect = lambda view: view
    config.discover.return_value = Path(expected.path)
    return service, process, expected, observed, observe, original


def test_refresh_updates_only_metadata_and_clears_no_authority(refreshable):
    service, process, expected, observed, _, _ = refreshable
    result = reconcile(service, process)
    assert result == replace(expected, observation=observed)
    assert process.live_configuration.binding == result
    service.configurations.repository.save.assert_called_once_with(result, expected)
    process.call.assert_not_called()
    assert service.publish_configuration.call_args.args[0].binding == result
    assert service.publish_configuration.call_args.args[0].state == ConfigState.READY
    process.dispose.assert_not_called()
    service.start.assert_not_called()
    reconcile(service, process)
    assert service.configurations.definitions.call_count == 1


@pytest.mark.parametrize(
    "failure",
    [
        "source",
        "path",
        "cwd",
        "environment",
        "default",
        "pending",
        "invalid",
        "rc",
        "storage",
        "dead",
        "rows",
    ],
)
def test_refresh_refuses_unsafe_or_unverified_state_and_publishes_failure(
    refreshable, monkeypatch, failure
):
    service, process, expected, observed, observer, original = refreshable
    config = service.configurations
    issue = Issue.CONFIG_CONFLICT
    if failure == "source":
        config.repository.active.return_value = replace(
            expected, config_id=str(uuid4())
        )
    elif failure == "path":
        other = str(Path(expected.cwd) / "other.conf")
        config.repository.active.return_value = replace(
            expected,
            path=other,
            observation=replace(expected.observation, path=other, target=other),
        )
    elif failure == "cwd":
        config.repository.active.return_value = replace(
            expected, cwd=str(Path(expected.cwd) / "other")
        )
    elif failure in {"target", "protection", "permission", "privacy"}:
        change = {
            "target": {"target": str(Path(expected.cwd) / "other")},
            "protection": {"protection": ConfigProtectionMode.ENCRYPTED},
            "permission": {"writable": False},
            "privacy": {"private": False},
        }[failure]
        observer.return_value = replace(observed, **change)
    elif failure == "environment":
        monkeypatch.setattr(
            "btclone.application.mount_configuration.location_context",
            lambda source: (),
        )
    elif failure == "default":
        expected = replace(expected, source=ConfigSourceMode.RCLONE_DEFAULT)
        config.repository.active.return_value = expected
        config.discover.return_value = Path(expected.cwd) / "other.conf"
    elif failure in {"pending", "invalid", "rc", "storage"}:
        issue = {
            "pending": Issue.CONFIG_RECOVERY,
            "invalid": Issue.CONFIG_INVALID,
            "rc": Issue.RC,
            "storage": Issue.STATE_STORAGE,
        }[failure]
        target = config.require_idle if failure == "pending" else config.definitions
        target.side_effect = OperationError(issue)
    elif failure == "racing":
        observer.side_effect = [observed, replace(observed, sha256="2" * 64)]
    elif failure == "stale":
        process.call.return_value = original
    elif failure == "unrelated_stale":
        config.definitions.return_value = {
            **process.call.return_value,
            "other": {"type": "local"},
        }
    elif failure == "dead":
        process.alive.return_value = False
    elif failure == "malformed":
        process.call.return_value = {"disk": []}
        issue = Issue.CONFIG_INVALID
    elif failure == "rows":
        config.with_remote_rows.side_effect = OperationError(issue)
    with pytest.raises(OperationError) as error:
        refresh(service, expected, process=process)
    assert error.value.issue == issue
    view = service.publish_configuration.call_args.args[0]
    assert view.state != ConfigState.READY and view.remote_rows is None
    if failure != "rows":
        config.repository.save.assert_not_called()
    process.dispose.assert_not_called()
    service.start.assert_not_called()


def test_failed_revision_is_not_retried_until_explicit_retry(refreshable):
    service, process, _, _, _, _ = refreshable
    service.configurations.definitions.side_effect = OperationError(Issue.RC)
    for _ in range(2):
        with pytest.raises(OperationError, match="rc"):
            reconcile(service, process)
    assert service.configurations.definitions.call_count == 1
    process.live_configuration.attempted = None
    service.configurations.definitions.side_effect = None
    reconcile(service, process)
    assert service.configurations.definitions.call_count == 2


def test_restored_revision_is_revalidated_after_failed_refresh(refreshable):
    service, process, expected, _, observer, original = refreshable
    config = service.configurations
    config.definitions.side_effect = OperationError(Issue.RC)
    with pytest.raises(OperationError):
        reconcile(service, process)
    assert service.publish_configuration.call_args.args[0].state != ConfigState.READY
    # An in-place external edit can restore the original bytes and file identity.
    # It still needs fresh readback to replace the previously unavailable view.
    observer.return_value = expected.observation
    config.definitions.side_effect = None
    config.definitions.return_value = original
    process.call.return_value = original
    assert reconcile(service, process) == expected
    assert config.definitions.call_count == 2
    assert service.publish_configuration.call_args.args[0].state == ConfigState.READY
    assert process.live_configuration.issue == Issue.NONE
    reconcile(service, process)
    assert config.definitions.call_count == 2


def test_unexpected_read_failure_is_not_hidden_or_exposed_as_raw_text(refreshable):
    service, process, _, _, _, _ = refreshable
    service.configurations.definitions.side_effect = RuntimeError(
        "private-error-canary"
    )
    with pytest.raises(RuntimeError):
        reconcile(service, process)
    view = service.publish_configuration.call_args.args[0]
    assert view == ConfigView(None, ConfigState.UNAVAILABLE)
    assert "canary" not in repr(view)
    assert process.live_configuration.issue == Issue.UNEXPECTED


@pytest.mark.parametrize(
    "case",
    ["healthy-auto", "healthy-manual", "healthy-restored-manual", "writes", "rc"],
)
def test_refresh_presents_new_health_and_never_grants_replay(
    refreshable, monkeypatch, case
):
    service, process, expected, observed, _, _ = refreshable
    identity = "profile"
    context = LaunchContext(str(Path(expected.cwd) / "rclone.exe"), "0" * 64, expected)
    process.context = context
    process.profile = SimpleNamespace(vfs=SimpleNamespace(cache_mode=CacheMode.OFF))
    service.processes = {identity: process}
    initial = MountObservation(
        identity,
        MountState.MOUNTED,
        pid=123,
        ready=True,
        rc=True,
        writes=WriteStatus(0, 0, 0, 0, False),
    )
    current = (
        replace(initial, writes=WriteStatus(0, 0, 1, 0, False))
        if case == "writes"
        else (
            replace(
                initial,
                state=MountState.DEGRADED,
                ready=False,
                rc=False,
                issue=Issue.RC,
            )
            if case == "rc"
            else initial
        )
    )
    service.inspect.side_effect = [initial, current]
    supervisor = MountSupervisor.__new__(MountSupervisor)
    supervisor.service = service
    supervisor.store = MagicMock()
    automatic = case not in {"healthy-manual", "healthy-restored-manual"}
    supervisor.store.read.return_value = RecoveryPolicy(True, automatic, attempts=2)
    supervisor.authorized = {identity: context} if automatic else {}
    supervisor.monotonic_due = {}
    restored = case == "healthy-restored-manual"
    if restored:
        process.live_configuration.issue = Issue.CONFIG_CONFLICT
        process.live_configuration.attempted = observed
    observation = expected.observation if restored else observed
    monkeypatch.setattr(
        "btclone.application.mount_supervision.observe", lambda path: observation
    )
    refreshed = replace(expected, observation=observation)
    monkeypatch.setattr(
        "btclone.application.mount_supervision.reconcile", lambda *args: refreshed
    )
    result = supervisor.inspect(identity)
    assert service.inspect.call_count == 2
    assert result.issue == (
        Issue.MOUNT_WRITES
        if case == "writes"
        else Issue.RC
        if case == "rc"
        else Issue.NONE
    )
    assert result.automatic == (automatic and case != "writes")
    if case.startswith("healthy"):
        assert result.state == MountState.MOUNTED and result.retry_attempts == 2
    else:
        assert result.state in {MountState.NEEDS_ACTION, MountState.DEGRADED}
    process.dispose.assert_not_called()
    service.start.assert_not_called()
