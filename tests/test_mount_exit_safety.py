"""Exit waits for owned launch intent even before any process is observable."""

from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.application.mounts import MountService
from btclone.domain.models import Issue
from btclone.domain.mounts import CacheMode, MountObservation, MountState, VfsSettings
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


@pytest.mark.parametrize("mode", [None, *CacheMode])
@pytest.mark.parametrize(
    "read_only,writers_closed", [(False, False), (True, False), (False, True)]
)
def test_session_stop_requires_confirmation_for_writable_streams(
    mode, read_only, writers_closed, monkeypatch
):
    service = MountService.__new__(MountService)
    process = SimpleNamespace(
        profile=SimpleNamespace(vfs=VfsSettings(cache_mode=mode, read_only=read_only))
    )
    service.processes = {"fixture": process}
    service.supervisor = MagicMock()
    stop = MagicMock(return_value=MountObservation("fixture"))
    update = MagicMock(
        return_value=MountObservation("fixture", issue=Issue.MOUNT_WRITES)
    )
    monkeypatch.setattr(service, "_graceful_stop", stop)
    monkeypatch.setattr(service, "_update", update)
    cancel = Event()

    result = service.stop(
        "fixture", session_ending=True, writers_closed=writers_closed, cancel=cancel
    )
    if (
        not read_only
        and not writers_closed
        and mode in {None, CacheMode.OFF, CacheMode.MINIMAL}
    ):
        assert result.issue == Issue.MOUNT_WRITES
        update.assert_called_once_with(
            "fixture", MountState.BLOCKED, Issue.MOUNT_WRITES
        )
        stop.assert_not_called()
    else:
        assert result.issue == Issue.NONE
        stop.assert_called_once_with(
            "fixture",
            process,
            cancel,
            writers_closed=writers_closed,
            session_ending=True,
        )


def test_session_stop_checks_all_owned_mounts_and_pending_recovery(monkeypatch):
    service = MountService.__new__(MountService)
    service.processes = {"retained": object(), "blocked": object(), "clear": object()}
    service.supervisor = SimpleNamespace(authorized={"clear": None, "recovering": None})
    attempted = []

    def stop(identity, **kwargs):
        attempted.append((identity, kwargs))
        issue = {
            "retained": Issue.MOUNT_RECOVERY,
            "blocked": Issue.MOUNT_UPLOAD_ACTIVE,
        }.get(identity, Issue.NONE)
        return MountObservation(identity, issue=issue)

    monkeypatch.setattr(service, "stop", stop)
    cancel = Event()
    assert (
        service.stop_for_session(cancel, writers_closed=False)
        == Issue.MOUNT_UPLOAD_ACTIVE
    )
    assert [identity for identity, _ in attempted] == [
        "retained",
        "blocked",
        "clear",
        "recovering",
    ]
    assert all(
        flags == {"writers_closed": False, "cancel": cancel, "session_ending": True}
        for _, flags in attempted
    )
