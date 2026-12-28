"""Native manual queue commands and reviewed temporary transfers with real rclone."""

import time

import pytest
import wx
from native_context_helpers import context_command
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from native_setup_helpers import click
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.transfer_queue import QueueState
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_review_dialog import TransferReviewDialog


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_queue_review_and_serial_execution(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app = state.owner, state.app
    frame = owner.frame
    first, second = state.root / "profile-copy", state.root / "draft-copy"

    def setup():
        service = TransferService(state.config)
        (state.backend / "data.txt").write_bytes(b"queue")
        profile = TransferProfile.new(
            state.config.verified_active().config_id,
            "saved",
            Endpoint(str(state.backend)),
            Endpoint(str(first)),
        )
        service.save(profile)
        return service

    service = state.read_on_worker(setup)
    owner.transfers = ui = TransferController(owner, service)
    queue = ui.queue
    view = frame.transfer_queue
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    click(view.pause)
    pump(app, lambda: view.snapshot.paused and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(ui.view))
    ui.view.table.Select(0)
    ui.view.table.Focus(0)
    monkeypatch.setattr(queue, "confirm", lambda: True)
    context_command(monkeypatch, ui.view.table, ui.captions["enqueue"])
    pump(app, lambda: len(view.snapshot.entries) == 1 and not owner.busy)
    original = TransferForm.ShowModal

    def edit(dialog):
        def save():
            dialog.fields["source"].ChangeValue(str(state.backend))
            dialog.fields["destination"].ChangeValue(str(second))
            dialog.defer.SetValue(True)
            dialog.save()

        wx.CallAfter(save)
        return original(dialog)

    monkeypatch.setattr(TransferForm, "ShowModal", edit)
    ui.create_temporary()
    pump(app, lambda: len(view.snapshot.entries) == 2 and not owner.busy, timeout=20)
    frame.notebook.SetSelection(frame.notebook.FindPage(view))
    table = view.table
    table.Select(1)
    table.Focus(1)
    draft = view.selected()
    assert draft.temporary and draft.state == QueueState.REVIEW
    assert not service.active() and not state.read_on_worker(service.history)
    context_command(monkeypatch, table, queue.captions["first"])
    pump(app, lambda: table.GetFirstSelected() == 0 and not owner.busy)
    assert view.selected() == draft
    original_review = TransferReviewDialog.ShowModal
    failures = []

    def review(dialog):
        deadline = time.monotonic() + 15

        def approve():
            if time.monotonic() > deadline:
                failures.append("preview unavailable")
                dialog.EndModal(wx.ID_CANCEL)
            elif owner.busy or not dialog.valid() or not dialog.enqueue.IsEnabled():
                wx.CallLater(25, approve)
            elif dialog.start.IsShown():
                failures.append("unexpected queue actions")
                dialog.EndModal(wx.ID_CANCEL)
            else:
                click(dialog.enqueue)

        wx.CallAfter(approve)
        return original_review(dialog)

    monkeypatch.setattr(TransferReviewDialog, "ShowModal", review)
    context_command(monkeypatch, table, queue.captions["review"])
    assert not failures
    pump(app, lambda: not owner.busy and view.selected().state == QueueState.WAITING)
    assert service.review is None
    context_command(monkeypatch, table, queue.captions["hold"])
    pump(app, lambda: not owner.busy and view.selected().state == QueueState.HELD)
    assert not first.exists() and not second.exists()
    click(view.pause)
    pump(app, lambda: not owner.busy and len(view.snapshot.entries) == 1, timeout=30)
    assert (first / "data.txt").read_bytes() == b"queue" and not second.exists()
    context_command(monkeypatch, table, queue.captions["release"])
    pump(app, lambda: not owner.busy and not view.snapshot.entries, timeout=30)
    assert (second / "data.txt").read_bytes() == b"queue"
    history = state.read_on_worker(service.history)
    assert [r.temporary for r in history] == [True, False]
    assert all(r.state == TransferState.SUCCEEDED for r in history)
    click(view.pause)
    pump(app, lambda: view.snapshot.paused and not owner.busy)
    queue.add_profile()
    pump(app, lambda: len(view.snapshot.entries) == 1 and not owner.busy)
    answers = iter([wx.ID_CANCEL, wx.ID_YES, wx.ID_NO])
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: next(answers))
    assert not ui.exit.request() and not ui.scheduling.launch_paused
    assert ui.exit.request() and ui.scheduling.launch_paused
    ui.exit.release()
    assert not ui.exit.request()
    monkeypatch.setattr(owner.desktop, "exit", lambda: None)
    pump(app, lambda: not owner.busy and not view.snapshot.entries)
    assert not state.read_on_worker(service.queue.store.load).entries
    ui.exit.release()
    assert not state.errors
