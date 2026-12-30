"""Temporary transfers use the real editor, review and rclone worker."""

from collections.abc import Callable
from pathlib import Path

import pytest
import win32con
import win32gui
import wx
from native_mount_helpers import UI_CASES, NativeMount
from native_mount_helpers import native_mount as native_mount
from native_setup_helpers import click
from test_native import pump

from btclone.application.transfers import TransferService
from btclone.domain.transfers import TransferKind, TransferRun, TransferState
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_review_dialog import TransferReviewDialog

PAYLOAD = b"temporary transfer"
PBS_MARQUEE = 0x08


def check_temporary_fields(dialog: TransferForm) -> None:
    assert "name" not in dialog.fields
    assert dialog.bisync_options is None
    assert "source_backup" not in dialog.endpoints
    kinds = []
    for index in range(dialog.kind.GetCount()):
        dialog.kind.SetSelection(index)
        kinds.append(dialog.operation())
    assert kinds == [TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC]
    dialog.kind.SetSelection(0)


def dismiss(dialog: wx.Dialog) -> None:
    dialog.EndModal(wx.ID_CANCEL)


def drive_dialog(dialog, show, act, errors, ready=None):
    # Keep callback failures visible to pytest and bound the nested event loop.
    def abort():
        errors.append(AssertionError(f"{type(dialog).__name__} did not close"))
        dismiss(dialog)

    def advance():
        nonlocal timer
        try:
            if ready is None or ready():
                act()
            else:
                timer = wx.CallLater(25, advance)
        except BaseException as exc:
            errors.append(exc)
            dismiss(dialog)

    deadline = wx.CallLater(15000, abort)
    timer = wx.CallLater(1, advance)
    try:
        return show(dialog)
    finally:
        timer.Stop()
        deadline.Stop()


def open_temporary(
    state: NativeMount,
    monkeypatch: pytest.MonkeyPatch,
    target: Path | None,
    *choices: Callable[[TransferReviewDialog], None],
    bandwidth: int = 0,
) -> list[TransferRun]:
    """Drive one menu invocation. A missing target cancels the editor."""
    owner, frame = state.owner, state.owner.frame
    show_form = TransferForm.ShowModal
    show_review = TransferReviewDialog.ShowModal
    actions = iter(choices)
    reviews, errors = [], []
    forms = 0

    def edit(dialog):
        nonlocal forms

        def enter():
            check_temporary_fields(dialog)
            if target is None:
                dismiss(dialog)
                return
            dialog.fields["source"].ChangeValue(str(state.backend))
            dialog.fields["destination"].ChangeValue(str(target))
            dialog.fields["bandwidth"].ChangeValue(str(bandwidth))
            dialog.save()

        result = drive_dialog(dialog, show_form, enter, errors)
        forms += 1
        return result

    def review(dialog):
        exists = owner.executor.submit(target.exists) if target is not None else None

        def ready():
            return (
                not owner.busy and dialog.valid() and (exists is None or exists.done())
            )

        def choose():
            assert exists is not None and not exists.result()
            assert dialog.run.temporary
            assert frame.transfers.rows == ()
            action = next(actions, None)
            assert action is not None, "Unexpected temporary preview"
            action(dialog)

        result = drive_dialog(dialog, show_review, choose, errors, ready)
        reviews.append(dialog.run)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(TransferForm, "ShowModal", edit)
        patch.setattr(TransferReviewDialog, "ShowModal", review)
        identity = frame.actions["transfer_temporary"]
        assert frame.GetMenuBar().IsEnabled(identity)
        frame.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.EVT_MENU.typeId, identity)
        )
        pump(
            state.app,
            lambda: (
                bool(errors or state.errors)
                or (
                    forms
                    and len(reviews) == len(choices)
                    and not owner.busy
                    and not owner.transfers.preparing
                )
            ),
            timeout=25,
        )
    if errors:
        raise errors[0]
    assert not state.errors and forms == 1
    return reviews


def check_dismissed_previews(
    state: NativeMount, monkeypatch: pytest.MonkeyPatch
) -> tuple[str, str]:
    service = state.owner.transfers.service
    assert not open_temporary(state, monkeypatch, None)
    assert not state.read_on_worker(service.history)

    first, refreshed = open_temporary(
        state,
        monkeypatch,
        state.root / "temporary-output",
        TransferReviewDialog.renew,
        dismiss,
    )
    assert first.profile == refreshed.profile
    assert first.run_id != refreshed.run_id
    assert service.review is None
    dismissed_ids = (refreshed.run_id, first.run_id)
    assert (
        tuple(run.run_id for run in state.read_on_worker(service.history))
        == dismissed_ids
    )
    return dismissed_ids


def check_completed_copy(
    state: NativeMount, monkeypatch: pytest.MonkeyPatch, dismissed_ids: tuple[str, str]
) -> None:
    owner, app, frame = state.owner, state.app, state.owner.frame
    ui = owner.transfers
    service = ui.service
    target = state.root / "temporary-output"
    (review,) = open_temporary(state, monkeypatch, target, TransferReviewDialog.accept)
    pump(
        app,
        lambda: (
            not owner.busy
            and ui.current is not None
            and ui.current.state == TransferState.SUCCEEDED
        ),
        timeout=25,
    )
    assert not state.errors
    assert not state.read_on_worker(service.profiles)
    assert (
        state.read_on_worker(lambda: (target / "payload.txt").read_bytes()) == PAYLOAD
    )
    history = frame.transfer_history.runs
    assert history == state.read_on_worker(service.history)
    assert frame.transfer_history.table.GetItemCount() == len(history) == 3
    assert all(run.temporary for run in history)
    assert history[0] == ui.current and not history[0].preview
    assert history[0].profile == review.profile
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


def check_preparation(ui: TransferController) -> None:
    progress = ui.progress
    gauge = progress.gauge
    assert gauge.IsShownOnScreen()
    assert not progress.hide_area.IsShown()
    assert win32gui.GetWindowLong(gauge.GetHandle(), win32con.GWL_STYLE) & PBS_MARQUEE
    assert not progress.details.IsEnabled() and progress.cancel.IsEnabled()
    rows = tuple(
        progress.metrics.GetItemText(index, 1)
        for index in range(1, progress.metrics.GetItemCount())
    )
    assert rows == (ui._("Unknown"),) * 4


def check_live_progress(state: NativeMount, monkeypatch: pytest.MonkeyPatch) -> None:
    owner, app, frame = state.owner, state.app, state.owner.frame
    ui = owner.transfers
    progress = frame.transfer_progress
    # Give rclone enough data to observe progress before requesting cancellation.
    target = state.root / "cancelled-output"
    state.read_on_worker(
        lambda: (state.backend / "payload.txt").write_bytes(PAYLOAD * 400_000)
    )
    preparation, errors = [], []
    started = ui.started
    gauge = progress.gauge
    handle = gauge.GetHandle()
    assert win32gui.GetClassName(handle) == "msctls_progress32"

    def observe_start(run):
        if not run.preview:
            preparation.append(progress.run)
            try:
                check_preparation(ui)
            except AssertionError as exc:
                errors.append(exc)
        started(run)

    with monkeypatch.context() as patch:
        patch.setattr(ui, "started", observe_start)
        (review,) = open_temporary(
            state, patch, target, TransferReviewDialog.accept, bandwidth=128 * 1024
        )

    if errors:
        raise errors[0]
    assert preparation == [review]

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
    assert "%" in progress.metrics.GetItemText(2, 1)
    assert (
        gauge.GetValue()
        == progress.run.metrics.bytes * 100 // progress.run.metrics.total
    )
    assert not win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & PBS_MARQUEE
    assert not progress.hide_area.IsShown()
    assert frame.notebook.GetCurrentPage() == frame.activity

    progress.metrics.Select(1)
    progress.metrics.Focus(1)
    before_text = progress.metrics.GetItemText(1, 1)
    before = progress.run.metrics.bytes
    pump(
        app,
        lambda: (
            measured()
            and progress.run.metrics.bytes > before
            and progress.metrics.GetItemText(1, 1) != before_text
        ),
    )
    assert progress.metrics.GetFocusedItem() == progress.metrics.GetFirstSelected() == 1


def check_cancellation_from_remotes(
    state: NativeMount, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, frame = state.app, state.owner.frame
    ui = state.owner.transfers
    service, progress = ui.service, frame.transfer_progress
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
    frame.remotes.table.SetFocus()
    app.Yield()
    assert progress.IsShownOnScreen()
    run_id = progress.run.run_id
    answers = iter([wx.ID_NO, wx.ID_YES])
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda dialog: next(answers))
    click(progress.cancel)
    assert progress.cancel.IsEnabled() and not service.cancel.is_set()
    assert not service.pool.cancelling(run_id)
    click(progress.cancel)
    assert progress.run.state == TransferState.RUNNING
    assert not progress.cancel.IsEnabled()
    assert not progress.hide_area.IsShown()
    pump(app, lambda: progress.run.state == TransferState.CANCELLED)
    assert frame.notebook.GetCurrentPage() == frame.remotes
    assert progress.run.run_id == run_id and not progress.cancel.IsEnabled()
    assert not progress.gauge.IsShown()
    assert progress.hide_area.IsShownOnScreen()
    opened = []
    monkeypatch.setattr(ui.history, "show", opened.append)
    click(progress.details)
    assert opened == [progress.run]
    assert not state.errors


@pytest.mark.native
@pytest.mark.integration
@pytest.mark.parametrize("source,mode,language", UI_CASES)
def test_temporary_transfer_from_activity_can_refresh_cancel_and_start(
    native_mount, monkeypatch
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
    state.read_on_worker(lambda: (state.backend / "payload.txt").write_bytes(PAYLOAD))
    ui.reload()
    pump(app, lambda: ui.loaded and not owner.busy)
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
    frame.activity_text.SetFocus()
    app.Yield()

    # Keep one window so the next run must reopen the dismissed progress area.
    dismissed_ids = check_dismissed_previews(state, monkeypatch)
    check_completed_copy(state, monkeypatch, dismissed_ids)
    check_live_progress(state, monkeypatch)
    check_cancellation_from_remotes(state, monkeypatch)
