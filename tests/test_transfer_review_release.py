"""Discarding a manual preview releases its authority and restores focus."""

import threading
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_scheduler_service import scheduler as scheduler
from test_scheduling import schedule as schedule
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError, SizeUnit
from btclone.domain.transfers import TransferState
from btclone.ui.scheduling import SchedulingController
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_queue import QueueController
from btclone.ui.transfer_review import (
    TransferLaunch,
    review_and_start,
    start_reviewed,
)


@pytest.mark.parametrize("outcome", ["ready", "blocked", "changed", "shutdown"])
def test_direct_shortcut_waits_for_poll_and_rechecks_selection(outcome):
    ui = TransferController.__new__(TransferController)
    ui.owner = SimpleNamespace(busy=True, background=True, submit=MagicMock())
    ui.service = MagicMock()
    ui.service.active.return_value = False
    ui.service.can_run_now.return_value = outcome != "blocked"
    ui.view, ui.history, ui.enable = MagicMock(), MagicMock(), MagicMock()
    profile = run().profile
    ui.view.selected.return_value = profile
    ui.availability = MagicMock(return_value={"run_now": True})
    ui.run_now()
    check, checked, _ = ui.owner.submit.call_args.args
    ui.service.cancel.clear.assert_not_called()
    allowed = check()
    ui.service.can_run_now.assert_called_once_with(profile)
    ui.owner.busy = False
    if outcome == "changed":
        ui.view.selected.return_value = run().profile
    if outcome == "shutdown":
        ui.availability.return_value = {"run_now": False}
    checked(allowed)
    if outcome == "ready":
        assert ui.owner.submit.call_count == 2
        ui.owner.submit.call_args.args[0]()
        assert ui.service.start.call_args.args == (profile.profile_id,)
    else:
        ui.owner.submit.assert_called_once()
        ui.service.cancel.clear.assert_not_called()


@pytest.mark.parametrize("stage", ["preparing", "running", "replaced"])
@pytest.mark.parametrize("parallel", [False, True])
def test_cancel_dialog_tracks_only_the_original_launch(monkeypatch, stage, parallel):
    ui = TransferController.__new__(TransferController)
    ui.owner = SimpleNamespace(closing=False, frame=MagicMock())
    ui.service = SimpleNamespace(
        cancel=threading.Event(), cancel_run_id=None, queue=MagicMock()
    )
    ui.view, ui.queue, ui.enable = MagicMock(), MagicMock(), MagicMock()
    ui._ = lambda message: message
    ui.current = None
    ui.active_runs = {}
    ui.preparing = True
    started = run(state=TransferState.RUNNING, preview=False)
    signal = threading.Event() if parallel else None
    ui.launch = TransferLaunch(started.profile, parallel_cancel=signal)
    ui.view.selected.return_value = started.profile

    def answer(*args, **kwargs):
        if stage != "preparing":
            ui.started(started)
        if stage == "replaced":
            ui.active_runs.clear()
            ui.started(
                run(profile=started.profile, state=TransferState.RUNNING, preview=False)
            )
        return True

    monkeypatch.setattr("btclone.ui.transfer_controller.confirmation", answer)
    ui.confirm_cancel(ui.cancel_target())
    assert ui.service.cancel.is_set() == (stage == "preparing" and not parallel)
    if parallel:
        assert signal.is_set() == (stage == "preparing")
    assert ui.service.cancel_run_id == (started.run_id if stage == "running" else None)


@pytest.mark.parametrize("matching", [False, True])
def test_revocation_releases_only_matching_authority_and_keeps_catalog(matching):
    service = TransferService.__new__(TransferService)
    reviewed = run(state=TransferState.REVIEW)
    service.review = original = reviewed, object(), 1000.0
    service.preview_catalog = catalog = object()
    service.store = MagicMock()
    service.revoke_review(reviewed.run_id if matching else str(uuid4()))
    assert service.review is None if matching else service.review is original
    assert service.preview_catalog is catalog
    service.store.record.assert_not_called()
    service.revoke_review(str(uuid4()))  # Empty and already dismissed are safe.


def controller():
    pending = []
    service = SimpleNamespace(
        cancel=threading.Event(),
        running_mounts=MagicMock(return_value=False),
        execute=MagicMock(),
        revoke_review=MagicMock(return_value=None),
    )
    ui = SimpleNamespace(
        owner=SimpleNamespace(
            closing=False,
            frame=SimpleNamespace(IsActive=lambda: True),
            submit=lambda *a, **k: pending.append((a, k)),
        ),
        service=service,
        view=SimpleNamespace(
            table=MagicMock(),
            translation=SimpleNamespace(language="en"),
            size_unit=SizeUnit.AUTOMATIC,
        ),
        _=lambda value: value,
        enable=MagicMock(),
        failed=MagicMock(),
        started=MagicMock(),
        selection_changed=MagicMock(),
        preparing=False,
        review_id="old",
    )
    ui.scheduling = SchedulingController(ui, None)
    return ui, pending


@pytest.mark.parametrize("raises", [False, True])
def test_discarded_review_is_revoked_on_worker_before_actions_are_reenabled(raises):
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)

    def cancel(*args):
        if raises:
            raise RuntimeError("injected native failure")
        return False

    if raises:
        with pytest.raises(RuntimeError, match="native failure"):
            review_and_start(ui, reviewed, cancel)
    else:
        review_and_start(ui, reviewed, cancel)
    assert ui.preparing and ui.review_id == "" and len(pending) == 1
    ui.service.revoke_review.assert_not_called()
    args, _ = pending.pop()
    args[1](args[0]())  # Serialized work, then GUI completion.
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)
    assert not ui.preparing and ui.next_poll == 0
    ui.service.execute.assert_not_called()


def test_failed_start_revokes_its_authority_on_the_worker():
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)
    ui.service.execute.side_effect = OperationError(Issue.CHECK_FAILED)
    start_reviewed(ui, reviewed)
    args, _ = pending.pop()
    with pytest.raises(OperationError, match="check_failed"):
        args[0]()
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)


def test_accepting_review_keeps_authority_until_execution():
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)
    executed = run(state=TransferState.RUNNING, preview=False)
    ui.service.execute.return_value = executed
    review_and_start(ui, reviewed, lambda *args: True)
    ui.service.revoke_review.assert_not_called()
    args, _ = pending.pop()
    args[1](args[0]())
    ui.service.execute.assert_called_once_with(reviewed.run_id, confirmed=True)
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)
    ui.started.assert_called_once_with(executed)


@pytest.mark.parametrize(
    "queued", [False, True], ids=["dialog-closed", "worker-queued"]
)
def test_shutdown_discards_start_after_the_review_closed(queued):
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)
    if queued:
        start_reviewed(ui, reviewed)
        assert ui.preparing
        assert not ui.scheduling.pause()
        args, _ = pending.pop()
        result = args[0]()
        assert result == Issue.CANCELLED
        args[1](result)
        ui.failed.assert_called_once_with(Issue.CANCELLED)
    else:
        ui.scheduling.pause()
        start_reviewed(ui, reviewed)
        args, _ = pending.pop()
        assert args[0]() is None
        args[1](None)
        assert not ui.preparing
    ui.service.execute.assert_not_called()
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)
    ui.started.assert_not_called()


def test_shutdown_blocks_pending_review_queue_approval():
    ui, pending = controller()
    ui.owner.busy = False
    ui.service.queue = MagicMock()
    queue = QueueController.__new__(QueueController)
    queue.parent, queue.owner = ui, ui.owner
    queue.pending = False
    queue.reviewing = None
    queue.enable = MagicMock()
    queue.render = MagicMock()
    queue.view = MagicMock()
    reviewed = run(state=TransferState.REVIEW)
    ui.preparing = True
    queue.approve(reviewed)
    assert queue.pending and not ui.scheduling.pause()
    args, kwargs = pending.pop()
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        args[0]()
    kwargs["failed"](Issue.CANCELLED)
    assert not queue.pending and not ui.preparing
    ui.service.queue.approve.assert_not_called()
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)


@pytest.mark.parametrize("reason", ["cancelled", "selection-changed"])
def test_abandoned_completed_preparation_releases_authority(reason, monkeypatch):
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)
    ui.owner.busy = False
    ui.owner.remotes = SimpleNamespace(ready=True, config_id=reviewed.profile.config_id)
    ui.current = reviewed
    ui.review_id = reviewed.run_id
    ui.preview_dialog = None
    ui.cancel = MagicMock()
    ui.history = SimpleNamespace(before="")
    ui.service.active = lambda: False
    ui.view.selected = lambda: reviewed.profile
    dialog = MagicMock()
    dialog.cancelled = reason == "cancelled"
    if reason == "selection-changed":
        dialog.ShowModal.side_effect = lambda: setattr(
            ui.view, "selected", lambda: None
        )
    monkeypatch.setattr(
        "btclone.ui.transfer_controller.TransferPreviewDialog", lambda *args: dialog
    )
    confirm = MagicMock()
    monkeypatch.setattr("btclone.ui.transfer_controller.confirm_transfer", confirm)
    TransferController.start(ui)
    confirm.assert_not_called()
    assert ui.preparing and len(pending) == 2
    # The first queued task represents preview publication; the second releases
    # the authority of the now-abandoned completed preview.
    args, _ = pending[-1]
    args[1](args[0]())
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)
    assert not ui.preparing
