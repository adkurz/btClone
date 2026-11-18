"""Quiescence and executable changes preserve running contexts and transaction guards."""

from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from btclone.application.mount_maintenance import (
    change_configuration,
    revalidate_executable,
)
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Assessment, Issue, OperationError, State
from btclone.domain.mounts import MountObservation, MountState, WriteStatus


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "invalid",
        "capability",
        "changed_source",
        "changed_ready",
        "unchanged",
    ],
)
def test_executable_validation_reprobes_without_retargeting(monkeypatch, failure):
    service = MagicMock()
    previous = Assessment(
        State.READY, path="C:/rclone.exe", sha256="old", identity="old"
    )
    service.configurations.executable = None if failure == "missing" else previous
    selected = (
        previous
        if failure == "unchanged"
        else replace(previous, sha256="new", identity="new")
    )
    if failure == "invalid":
        selected = replace(selected, state=State.INVALID, issue=Issue.VERSION)
    monkeypatch.setattr(
        "btclone.application.mount_maintenance.WindowsDependencies.rclone",
        lambda self, path: selected,
    )
    monkeypatch.setattr(
        "btclone.application.mount_maintenance.executable_lease",
        lambda *args: nullcontext(),
    )
    monkeypatch.setattr(
        "btclone.application.mount_maintenance.run_probe",
        lambda *args, **kw: (
            b""
            if failure == "capability"
            else b"--vfs-cache-mode --network-mode --rc-htpasswd"
        ),
    )
    view = ConfigView(
        None, ConfigState.CHANGED if failure == "changed_source" else ConfigState.READY
    )
    service.configurations.reload.return_value = view
    if failure in {"missing", "invalid", "capability", "changed_source"}:
        with pytest.raises(OperationError):
            revalidate_executable(service)
    else:
        revalidate_executable(service)
    service.stop.assert_not_called()
    if failure.startswith("changed"):
        assert service.configurations.executable == selected
        service.configurations.reload.assert_called_once_with()
        service.publish_configuration.assert_called_once_with(view)
    else:
        service.configurations.reload.assert_not_called()


@pytest.mark.parametrize(
    "failure",
    [
        "open",
        "blocked",
        "error",
        "retained",
        "change",
        "restart",
        "no_restart",
        "not_ready",
        "success",
    ],
)
def test_quiescence_precedes_change_and_fresh_restart(failure):
    service = MagicMock()
    service.processes = {"a": object(), "b": object()}
    events = []
    service.supervisor.pause.side_effect = lambda identity: events.append(
        ("pause", identity)
    )

    def inspect(identity):
        events.append(("inspect", identity))
        return MountObservation(
            identity, writes=WriteStatus(cache_open=failure == "open")
        )

    service.inspect.side_effect = inspect

    def stop(identity, **kwargs):
        events.append(("stop", identity))
        state = MountState.BLOCKED if failure == "blocked" else MountState.STOPPED
        issue = Issue.MOUNT_RECOVERY if failure == "error" else Issue.NONE
        return MountObservation(
            identity, state, issue=issue, retained=failure == "retained"
        )

    service.stop.side_effect = stop
    view = ConfigView(
        None, ConfigState.LOCKED if failure == "not_ready" else ConfigState.READY
    )

    def change():
        events.append(("change", None))
        if failure == "change":
            raise OperationError(Issue.CONFIG_CONFLICT)
        return view

    def start(identity):
        events.append(("start", identity))
        if failure == "restart":
            raise OperationError(Issue.CONFIG_LOCKED)
        return MountObservation(identity, MountState.MOUNTED)

    service.start.side_effect = start
    if failure in {"open", "blocked", "error", "retained", "change"}:
        with pytest.raises(OperationError) as rejected:
            change_configuration(service, change, restart=True, quiesce=True)
        service.start.assert_not_called()
        if failure == "open":
            assert rejected.value.issue == Issue.MOUNT_WRITES
            service.stop.assert_not_called()
        if failure != "change":
            assert ("change", None) not in events
    else:
        actual, observations = change_configuration(
            service, change, restart=failure != "no_restart", quiesce=True
        )
        assert actual == view
        assert events[:2] == [("pause", "a"), ("pause", "b")]
        assert events[2:6] == [
            ("inspect", "a"),
            ("stop", "a"),
            ("inspect", "b"),
            ("stop", "b"),
        ]
        assert events[6] == ("change", None)
        if failure in {"no_restart", "not_ready"}:
            assert not observations
        elif failure == "restart":
            assert service.failed_operation.call_count == 2
        else:
            assert len(observations) == 2
