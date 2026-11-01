"""Exit waits for owned launch intent even before any process is observable."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.application.mounts import MountService
from btclone.domain.mounts import MountObservation
from btclone.ui.mount_controller import MountController


@pytest.mark.parametrize(
    "busy,background,pending,scope,starting,allowed",
    [
        (True, True, True, False, False, False),
        (True, False, False, True, False, False),
        (False, False, False, True, False, False),
        (True, False, False, False, True, False),
        (True, False, True, False, False, False),
        (False, False, True, False, False, True),
        (True, True, False, False, False, True),
    ],
)
def test_exit_waits_for_pending_launches(
    busy, background, pending, scope, starting, allowed
):
    service = MagicMock()
    service.active.return_value = False
    service.launch_pending.return_value = scope
    service.supervisor.pending.return_value = pending
    owner = SimpleNamespace(busy=busy, background=background, frame=MagicMock())
    ui = SimpleNamespace(
        service=service, owner=owner, starting=starting, _=lambda text: text
    )
    assert MountController.request_exit(ui) == allowed
    service.stop.assert_not_called()
    if not allowed:
        owner.frame.SetStatusText.assert_called_once()


def test_nested_launch_ownership_releases_after_failure():
    service = MountService.__new__(MountService)
    service._launches = 0
    service.processes = {}
    assert not service.launch_pending()
    with service.launch_scope():
        assert service.launch_pending() and not service.active()
        with pytest.raises(RuntimeError), service.launch_scope():
            raise RuntimeError("owned preflight failed")
        assert service.launch_pending()
    assert not service.launch_pending()


@pytest.mark.parametrize("failure", [False, True])
def test_start_holds_exit_guard_before_backend_preflight(monkeypatch, failure):
    service = MountService.__new__(MountService)
    service.configurations = SimpleNamespace(
        guards=SimpleNamespace(mounts=service),
        repository=SimpleNamespace(active=lambda: None),
    )
    service._launches = 0
    service.processes = {}
    result = MountObservation("fixture")

    def preflight(*args, **kwargs):
        assert service.launch_pending() and not service.active()
        if failure:
            raise RuntimeError("preflight failed")
        return result

    monkeypatch.setattr(service, "_start", preflight)
    if failure:
        with pytest.raises(RuntimeError):
            service.start("fixture")
    else:
        assert service.start("fixture") == result
    assert not service.launch_pending()
