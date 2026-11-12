"""Discarded/expired manual authority must neither start jobs nor block schedules."""

import threading
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_scheduler_service import scheduler as scheduler
from test_scheduling import NOW
from test_scheduling import schedule as schedule
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, OperationError, SizeUnit
from btclone.domain.transfers import TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_review import (
    restore_profile_focus,
    review_and_start,
    start_reviewed,
)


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


@pytest.mark.parametrize("age,expired", [(0, False), (299, False), (301, True)])
def test_expiration_keeps_unexpired_authority_and_readable_catalog(
    monkeypatch, age, expired
):
    service = TransferService.__new__(TransferService)
    reviewed = run(state=TransferState.REVIEW)
    service.review = original = reviewed, object(), 1000.0 - age
    service.preview_catalog = catalog = object()
    monkeypatch.setattr("btclone.application.transfers.time.monotonic", lambda: 1000.0)
    service.expire_review()
    assert service.review is None if expired else service.review is original
    assert service.preview_catalog is catalog
    service.review = None
    service.expire_review()


@pytest.mark.parametrize("expired", [False, True])
def test_idle_scheduler_releases_only_expired_manual_authority(
    scheduler, expired, monkeypatch
):
    transfers = scheduler.transfers
    reviewed = run(state=TransferState.REVIEW)
    transfers.review = reviewed, object(), 0 if expired else 1000
    transfers.expire_review.side_effect = lambda: TransferService.expire_review(
        transfers
    )
    transfers.revoke_review.side_effect = lambda identity: (
        TransferService.revoke_review(transfers, identity)
    )
    monkeypatch.setattr("btclone.application.transfers.time.monotonic", lambda: 1000.0)
    started = scheduler.tick(NOW + timedelta(hours=2))
    assert bool(started) is expired
    assert bool(scheduler.store.history()) is expired
    assert transfers.review is None if expired else transfers.review[0] == reviewed


def test_pending_automatic_preview_is_not_expired_by_idle_dispatch(scheduler):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_run=True), NOW)
    preview = scheduler.tick(NOW + timedelta(hours=2))
    reviewed = replace(preview, state=TransferState.REVIEW)
    scheduler.advance(reviewed, allow_launch=False)
    scheduler.transfers.expire_review.reset_mock()
    assert scheduler.tick(NOW + timedelta(hours=4)) is None
    scheduler.transfers.expire_review.assert_not_called()
    assert scheduler.pending_preview == reviewed
    scheduler.transfers.execute.assert_not_called()


def controller():
    pending = []
    service = SimpleNamespace(
        cancel=threading.Event(),
        running_mounts=MagicMock(return_value=False),
        execute=MagicMock(),
        revoke_review=MagicMock(),
    )
    ui = SimpleNamespace(
        owner=SimpleNamespace(
            closing=False,
            frame=SimpleNamespace(IsActive=lambda: True),
            submit=lambda *a, **k: pending.append((a, k)),
        ),
        service=service,
        scheduling=SimpleNamespace(paused=False),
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
    return ui, pending


@pytest.mark.parametrize("destination", ["notebook", "control", "hidden", "inactive"])
def test_deferred_profile_focus_only_replaces_a_fallback(destination, monkeypatch):
    ui, _ = controller()
    frame, table = ui.owner.frame, ui.view.table
    frame.IsActive = MagicMock(return_value=False)
    frame.notebook = object()
    table.IsBeingDeleted.return_value = False
    table.IsShownOnScreen.return_value = True
    table.IsEnabled.return_value = True
    call_after = MagicMock()
    monkeypatch.setattr("btclone.ui.transfer_review.wx.CallAfter", call_after)
    focus = object() if destination == "control" else frame.notebook
    monkeypatch.setattr("btclone.ui.transfer_review.wx.Window.FindFocus", lambda: focus)

    restore_profile_focus(ui)
    table.SetFocus.assert_not_called()
    call_after.assert_called_once()

    frame.IsActive.return_value = destination != "inactive"
    table.IsShownOnScreen.return_value = destination != "hidden"
    (retry, controller_arg), kwargs = call_after.call_args
    retry(controller_arg, **kwargs)
    assert table.SetFocus.call_count == (destination == "notebook")
    call_after.assert_called_once()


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


def test_declining_mount_warning_releases_review_without_execution(monkeypatch):
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)
    monkeypatch.setattr("btclone.ui.transfer_review.confirmation", lambda *args: False)
    start_reviewed(ui, reviewed)
    args, _ = pending.pop()
    args[1](True)
    assert ui.preparing and len(pending) == 1
    args, _ = pending.pop()
    args[1](args[0]())
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)
    ui.service.execute.assert_not_called()
    assert not ui.preparing


def test_failed_mount_warning_releases_review_without_execution(monkeypatch):
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)
    monkeypatch.setattr(
        "btclone.ui.transfer_review.confirmation",
        MagicMock(side_effect=RuntimeError("injected native warning failure")),
    )
    start_reviewed(ui, reviewed)
    args, _ = pending.pop()
    with pytest.raises(RuntimeError, match="warning failure"):
        args[1](True)
    assert ui.preparing and len(pending) == 1
    args, _ = pending.pop()
    args[1](args[0]())
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)
    ui.service.execute.assert_not_called()
    assert not ui.preparing


@pytest.mark.parametrize("stage", ["mount-check", "execute"])
def test_failed_start_revokes_its_authority_on_the_worker(stage):
    ui, pending = controller()
    reviewed = run(state=TransferState.REVIEW)
    method = ui.service.running_mounts if stage == "mount-check" else ui.service.execute
    method.side_effect = OperationError(Issue.CHECK_FAILED)
    start_reviewed(ui, reviewed)
    args, _ = pending.pop()
    if stage == "execute":
        args[1](args[0]())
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
    ui.service.revoke_review.assert_not_called()
    args, _ = pending.pop()
    args[1](args[0]())
    ui.service.execute.assert_called_once_with(
        reviewed.run_id, confirmed=True, mounts_confirmed=False
    )
    ui.service.revoke_review.assert_called_once_with(reviewed.run_id)
    ui.started.assert_called_once_with(executed)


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
