"""Exit waits for owned launch intent even before any process is observable."""

from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.application.mounts import MountService
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import CacheMode, MountObservation, VfsSettings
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


@pytest.mark.parametrize("session_ending", [False, True], ids=["manual", "shutdown"])
@pytest.mark.parametrize("mode", [None, CacheMode.OFF, CacheMode.MINIMAL])
def test_uncached_writes_require_confirmation_only_for_manual_stop(
    mode, session_ending, monkeypatch
):
    service = MountService.__new__(MountService)
    process = SimpleNamespace(profile=SimpleNamespace(vfs=VfsSettings(cache_mode=mode)))
    service.processes = {"fixture": process}
    service.supervisor = MagicMock()
    service.supervisor.pending.return_value = False

    def graceful_stop(identity, *args, **kwargs):
        del service.processes[identity]
        return MountObservation(identity)

    stop = MagicMock(side_effect=graceful_stop)
    monkeypatch.setattr(service, "_graceful_stop", stop)
    cancel = Event()

    if session_ending:
        assert service.stop_for_session(cancel, writers_closed=False) == Issue.NONE
    else:
        with pytest.raises(OperationError, match="mount_writes"):
            service.stop("fixture", cancel=cancel)
        stop.assert_not_called()
        service.stop("fixture", writers_closed=True, cancel=cancel)

    stop.assert_called_once_with(
        "fixture",
        process,
        cancel,
        writers_closed=not session_ending,
        session_ending=session_ending,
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
