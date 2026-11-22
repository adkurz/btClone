"""Temporary transfers use the real editor, review and rclone worker."""

import time

import pytest
import win32con
import win32gui
import wx
from native_mount_helpers import UI_CASES
from native_mount_helpers import native_mount as native_mount
from native_setup_helpers import click
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.transfers import TransferKind, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_review_dialog import TransferReviewDialog


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_temporary_transfer_from_activity_can_refresh_cancel_and_start(
    native_mount, monkeypatch, source, mode, language
):
    state = native_mount
    owner, app, frame = state.owner, state.app, state.owner.frame
    service = state.read_on_worker(lambda: TransferService(state.config))
    owner.transfers = ui = TransferController(owner, service)

    def unexpected_bisync_defaults(*args):
        raise AssertionError(
            "Opening a temporary transfer must not query Bisync defaults"
        )

    monkeypatch.setattr(
        "btclone.application.transfers.read_bisync_defaults", unexpected_bisync_defaults
    )
    target = state.root / "temporary-output"
    payload = b"temporary transfer"
    bandwidth = 0
    state.read_on_worker(lambda: (state.backend / "payload.txt").write_bytes(payload))
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
    frame.activity_text.SetFocus()
    app.Yield()

    accept_form = False
    forms, reviews, errors = [], [], []
    show_form = TransferForm.ShowModal
    show_review = TransferReviewDialog.ShowModal

    def edit(dialog):
        def enter():
            try:
                forms.append(dialog.profile_id)
                assert "name" not in dialog.fields
                assert dialog.bisync_options is None
                assert "source_backup" not in dialog.endpoints
                kinds = []
                for index in range(dialog.kind.GetCount()):
                    dialog.kind.SetSelection(index)
                    kinds.append(dialog.operation())
                assert kinds == [
                    TransferKind.COPY,
                    TransferKind.MOVE,
                    TransferKind.SYNC,
                ]
                dialog.kind.SetSelection(0)
                if accept_form:
                    dialog.fields["source"].ChangeValue(str(state.backend))
                    dialog.fields["destination"].ChangeValue(str(target))
                    dialog.fields["bandwidth"].ChangeValue(str(bandwidth))
                    dialog.save()
                else:
                    dialog.EndModal(wx.ID_CANCEL)
            except BaseException as exc:
                errors.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(enter)
        return show_form(dialog)

    def review(dialog):
        reviews.append(dialog.run)
        deadline = time.monotonic() + 15

        def choose():
            try:
                if time.monotonic() > deadline:
                    raise AssertionError("Temporary preview did not become ready")
                if owner.busy or not dialog.valid():
                    wx.CallLater(25, choose)
                    return
                assert dialog.run.temporary
                assert frame.transfers.rows == ()
                assert not target.exists()
                if len(reviews) == 1:
                    dialog.renew()
                elif len(reviews) == 2:
                    dialog.EndModal(wx.ID_CANCEL)
                else:
                    dialog.accept()
            except BaseException as exc:
                errors.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        wx.CallAfter(choose)
        return show_review(dialog)

    monkeypatch.setattr(TransferForm, "ShowModal", edit)
    monkeypatch.setattr(TransferReviewDialog, "ShowModal", review)

    def open_temporary():
        identity = frame.actions["transfer_temporary"]
        assert frame.GetMenuBar().IsEnabled(identity)
        frame.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.EVT_MENU.typeId, identity)
        )

    open_temporary()
    pump(app, lambda: len(forms) == 1 and not owner.busy)
    assert not reviews and not state.read_on_worker(service.history)

    accept_form = True
    open_temporary()
    pump(
        app,
        lambda: len(reviews) == 2 and not owner.busy and not ui.preparing,
        timeout=25,
    )
    assert not errors and not state.errors
    assert reviews[0].profile == reviews[1].profile
    assert reviews[0].run_id != reviews[1].run_id
    assert service.review is None
    assert wx.Window.FindFocus() == frame.activity_text
    dismissed_ids = (reviews[1].run_id, reviews[0].run_id)
    assert (
        tuple(run.run_id for run in state.read_on_worker(service.history))
        == dismissed_ids
    )

    open_temporary()
    pump(
        app,
        lambda: (
            not owner.busy
            and ui.current is not None
            and ui.current.state == TransferState.SUCCEEDED
        ),
        timeout=25,
    )
    assert not errors and not state.errors and len(forms) == len(reviews) == 3
    assert wx.Window.FindFocus() == frame.activity_text
    assert not state.read_on_worker(service.profiles)
    assert (
        state.read_on_worker(lambda: (target / "payload.txt").read_bytes()) == payload
    )
    history = frame.transfer_history.runs
    assert history == state.read_on_worker(service.history)
    assert frame.transfer_history.table.GetItemCount() == len(history) == 3
    assert all(run.temporary for run in history)
    assert history[0] == ui.current and not history[0].preview
    assert history[0].profile == reviews[2].profile
    assert tuple(run.run_id for run in history[1:]) == dismissed_ids

    progress = frame.transfer_progress
    assert progress.IsShownOnScreen() and progress.run == history[0]
    assert not progress.gauge.IsShown()
    assert progress.details.IsEnabled() and not progress.cancel.IsEnabled()
    assert progress.hide_area.IsShownOnScreen()
    assert frame.notebook.GetCurrentPage() == frame.activity
    assert frame.transfer_history.selected_run() is None
    opened = []
    monkeypatch.setattr(ui.history, "show", opened.append)
    click(progress.details)
    assert opened == [history[0]]
    click(progress.hide_area)
    assert not progress.IsShownOnScreen()
    ui.reload()
    pump(app, lambda: not owner.busy)
    assert not progress.IsShownOnScreen()
    assert frame.transfer_history.runs == history

    # Give rclone enough data to observe progress before requesting cancellation.
    target = state.root / "cancelled-output"
    bandwidth = 128 * 1024
    state.read_on_worker(
        lambda: (state.backend / "payload.txt").write_bytes(payload * 400_000)
    )
    preparation = []
    started = ui.started
    gauge = progress.gauge
    handle = gauge.GetHandle()
    assert win32gui.GetClassName(handle) == "msctls_progress32"

    def observe_start(run):
        if not run.preview:
            assert gauge.IsShownOnScreen()
            assert not progress.hide_area.IsShown()
            assert (
                win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & 0x08
            )  # PBS_MARQUEE
            preparation.append(
                (
                    progress.run,
                    tuple(
                        progress.metrics.GetItemText(index)
                        for index in range(1, progress.metrics.GetItemCount())
                    ),
                    progress.details.IsEnabled(),
                    progress.cancel.IsEnabled(),
                )
            )
        started(run)

    monkeypatch.setattr(ui, "started", observe_start)
    open_temporary()

    def measured():
        run = progress.run
        return (
            run is not None
            and run.state == TransferState.RUNNING
            and run.metrics.bytes is not None
            and run.metrics.total is not None
            and 0 < run.metrics.bytes < run.metrics.total
        )

    pump(app, measured, timeout=20)
    assert len(preparation) == 1
    reviewed, rows, details_enabled, cancel_enabled = preparation[0]
    assert reviewed == reviews[-1] and not details_enabled and cancel_enabled
    assert len(rows) == 4 and all(owner._("Unknown") in row for row in rows)
    assert "%" in progress.metrics.GetItemText(2)
    assert (
        gauge.GetValue()
        == progress.run.metrics.bytes * 100 // progress.run.metrics.total
    )
    assert not win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & 0x08
    assert not progress.hide_area.IsShown()
    assert frame.notebook.GetCurrentPage() == frame.activity
    assert wx.Window.FindFocus() == frame.activity_text
    assert frame.activity_text.Navigate(wx.NavigationKeyEvent.IsForward)
    assert wx.Window.FindFocus() == progress.metrics
    progress.metrics.Select(1)
    progress.metrics.Focus(1)
    before_text = progress.metrics.GetItemText(1)
    before = progress.run.metrics.bytes
    pump(
        app,
        lambda: (
            measured()
            and progress.run.metrics.bytes > before
            and progress.metrics.GetItemText(1) != before_text
        ),
    )
    assert wx.Window.FindFocus() == progress.metrics
    assert progress.metrics.GetFocusedItem() == progress.metrics.GetFirstSelected() == 1
    assert progress.metrics.Navigate(wx.NavigationKeyEvent.IsForward)
    assert wx.Window.FindFocus() == progress.details
    assert progress.details.Navigate(wx.NavigationKeyEvent.IsForward)
    assert wx.Window.FindFocus() == progress.cancel
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
    frame.remotes.table.SetFocus()
    app.Yield()
    assert progress.IsShownOnScreen() and wx.Window.FindFocus() == frame.remotes.table
    run_id = progress.run.run_id
    click(progress.cancel)
    assert progress.run.state == TransferState.RUNNING
    assert not progress.cancel.IsEnabled()
    assert not progress.hide_area.IsShown()
    pump(app, lambda: progress.run.state == TransferState.CANCELLED)
    assert frame.notebook.GetCurrentPage() == frame.remotes
    assert progress.run.run_id == run_id and not progress.cancel.IsEnabled()
    assert not gauge.IsShown()
    assert progress.hide_area.IsShownOnScreen()
    click(progress.details)
    assert opened[-1] == progress.run
    assert not errors and not state.errors
