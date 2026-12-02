"""Final mount readbacks reach the GUI before success and failure continuations."""

import queue
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_mount_boundaries import mount_service

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountState
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.controller import Controller


@pytest.mark.parametrize(
    "state",
    [
        ConfigState.READY,
        ConfigState.CHANGED,
        ConfigState.LOCKED,
        ConfigState.UNAVAILABLE,
    ],
)
@pytest.mark.parametrize("failure", [None, "reload", "continuation"])
def test_final_stop_delivers_configuration_before_continuation_or_error(
    unit_configs, monkeypatch, state, failure
):
    service, item, process = mount_service(unit_configs, cache_dirs=True)
    assert service.take_configuration_view() is None
    original_call = process.call.side_effect

    def call(route, values=None):
        if route == "core/quit":
            process.alive.return_value = False
            return {}
        return original_call(route, values)

    process.call.side_effect = call
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)
    view = ConfigView(None, state)
    reload = MagicMock(
        return_value=view,
        side_effect=OperationError(Issue.STATE_STORAGE)
        if failure == "reload"
        else None,
    )
    monkeypatch.setattr(service.configurations, "reload", reload)
    delivered = []
    owner = Controller.__new__(Controller)
    owner.transfers = None
    owner.busy = owner.background = owner.closing = False
    owner._ = lambda text: text
    owner._enable = lambda enabled: None
    owner.frame = SimpleNamespace(SetStatusText=lambda text: None)
    owner.logger = MagicMock()
    owner.operation_activity = OperationActivity(owner.logger)
    owner.activity_status = MagicMock()
    owner.events = []
    owner.results = queue.Queue()
    owner.mounts = SimpleNamespace(service=service)
    owner.configuration = SimpleNamespace(
        render=lambda result: delivered.append(("configuration", result))
    )
    owner.error = lambda issue: delivered.append(("error", issue))
    # Execute the worker synchronously here; the real native matrix verifies
    # thread/queue delivery. Completion still must wait for the queued callback.
    owner.executor = SimpleNamespace(submit=lambda work: work())

    def work():
        result = service.stop(item.profile_id, writers_closed=True)
        if failure == "continuation":
            raise OperationError(Issue.MOUNT_START)
        return result

    owner.submit(
        work,
        lambda result: delivered.append(("stopped", result.state)),
        "mount",
    )
    assert not delivered
    assert not service.active() and service.store.previous(item.profile_id) is None
    reload.assert_called_once_with()
    owner.results.get_nowait()()
    assert delivered[0] == (
        "configuration",
        ConfigView(None, ConfigState.UNAVAILABLE) if failure == "reload" else view,
    )
    assert delivered[1] == (
        ("error", Issue.STATE_STORAGE if failure == "reload" else Issue.MOUNT_START)
        if failure
        else ("stopped", MountState.STOPPED)
    )
    assert service.take_configuration_view() is None
    assert process.cache.is_dir()


@pytest.mark.parametrize("stop", ["blocked", "force", "another_active"])
def test_nonfinal_or_unclean_stop_does_not_reload_configuration(
    unit_configs, monkeypatch, stop
):
    service, item, process = mount_service(unit_configs)
    reload = MagicMock()
    monkeypatch.setattr(service.configurations, "reload", reload)
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)
    if stop == "another_active":
        service.processes["other"] = MagicMock()
        original_call = process.call.side_effect

        def call(route, values=None):
            if route == "core/quit":
                process.alive.return_value = False
                return {}
            return original_call(route, values)

        process.call.side_effect = call
    elif stop == "blocked":
        process.call.side_effect = OperationError(Issue.RC)
    result = service.stop(item.profile_id, writers_closed=True, force=stop == "force")
    assert result.state == (
        MountState.BLOCKED if stop == "blocked" else MountState.STOPPED
    )
    reload.assert_not_called()
    assert service.take_configuration_view() is None
    assert process.cache.is_dir()


@pytest.mark.parametrize("readback_fails", [False, True])
def test_session_stop_verifies_unmount_before_final_configuration_readback(
    unit_configs, monkeypatch, readback_fails
):
    service, item, process = mount_service(unit_configs)
    original_call = process.call.side_effect

    def call(route, values=None):
        if route == "core/quit":
            process.alive.return_value = False
            return {}
        return original_call(route, values)

    process.call.side_effect = call
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)
    view = ConfigView(None, ConfigState.READY)
    reload = MagicMock(
        return_value=view,
        side_effect=OperationError(Issue.STATE_STORAGE) if readback_fails else None,
    )
    monkeypatch.setattr(service.configurations, "reload", reload)

    assert service.stop_for_session(Event(), writers_closed=False) == Issue.NONE
    reload.assert_not_called()
    assert not service.active() and service.take_configuration_view() is None
    observation = service.inspect(item.profile_id)
    assert observation.state == MountState.STOPPED and observation.retained

    if readback_fails:
        with pytest.raises(OperationError, match="state_storage"):
            service.reload_after_session_stop()
        assert service.take_configuration_view() == ConfigView(
            None, ConfigState.UNAVAILABLE
        )
    else:
        service.reload_after_session_stop()
        assert service.take_configuration_view() == view
    assert service.inspect(item.profile_id) == observation
    service.reload_after_session_stop()
    reload.assert_called_once_with()
