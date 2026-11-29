"""Synthetic input restores only its test-thread state on success and failure."""

from dataclasses import replace

import pytest
import win32api
import win32con
import wx
from mnemonic_helpers import assert_unique_mnemonics
from native_keyboard_helpers import (
    MODIFIERS,
    after_native_messages,
    keyboard_modifiers,
    post_key,
)
from test_native import app as app
from test_native import pump
from test_transfers import run

from btclone.domain.models import Issue, Language, SizeUnit
from btclone.domain.transfers import TransferMetrics, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("failure", [False, True])
def test_modifier_scope_restores_after_success_or_exception(failure):
    original = win32api.GetKeyboardState()

    def run():
        with keyboard_modifiers((win32con.VK_CONTROL, win32con.VK_LCONTROL)):
            assert win32api.GetKeyState(win32con.VK_CONTROL) < 0
            if failure:
                raise RuntimeError("test input failed")

    if failure:
        with pytest.raises(RuntimeError, match="test input failed"):
            run()
    else:
        run()
    restored = win32api.GetKeyboardState()
    assert tuple(restored[key] for key in MODIFIERS) == tuple(
        original[key] for key in MODIFIERS
    )


@pytest.mark.native
def test_native_check_runs_after_already_posted_keyboard_message(app):
    frame = wx.Frame(None)
    table = wx.ListCtrl(frame, style=wx.LC_REPORT)
    order = []
    table.Bind(wx.EVT_KEY_UP, lambda event: order.append("native key-up"))
    frame.Show()
    app.Yield()
    table.SetFocus()
    app.Yield()
    pending = None

    def check():
        order.append("check")
        app.ExitMainLoop()

    def start():
        nonlocal pending
        post_key(table, win32con.VK_F2)
        pending = after_native_messages(check)

    deadline = wx.CallLater(8000, app.ExitMainLoop)
    try:
        wx.CallAfter(start)
        with keyboard_modifiers():
            app.MainLoop()
        assert order == ["native key-up", "check"]
    finally:
        deadline.Stop()
        if pending is not None:
            pending.Stop()
        frame.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("shift", [False, True])
@pytest.mark.parametrize("state", ["ready", "disabled", "activity"])
def test_transfer_shortcuts_dispatch_only_the_available_command(app, state, shift):
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    key = "transfer_temporary" if shift else "transfer_create"
    action = frame.actions[key]
    frame.GetMenuBar().Enable(action, state != "disabled")
    commands, processed = [], []
    for key in ("transfer_create", "transfer_temporary"):
        frame.Bind(
            wx.EVT_MENU,
            lambda event: commands.append(event.GetId()),
            id=frame.actions[key],
        )
    frame.Show()
    frame.Raise()
    focus = frame.remotes.table
    if state == "activity":
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
        focus = frame.activity_text
    app.Yield()
    focus.SetFocus()
    app.Yield()
    try:
        assert wx.Window.FindFocus() == focus
        modifiers = (win32con.VK_CONTROL, win32con.VK_LCONTROL)
        if shift:
            modifiers += (win32con.VK_SHIFT, win32con.VK_LSHIFT)
        with keyboard_modifiers(modifiers):
            post_key(focus, ord("T"))
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        assert commands == ([action] if state in {"ready", "activity"} else [])
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize(
    "state",
    [None, TransferState.REVIEW, TransferState.RUNNING, TransferState.SUCCEEDED],
)
def test_temporary_transfer_mnemonic_focuses_measurements(app, state):
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    progress = frame.transfer_progress
    activity = frame.activity_text
    if state is not None:
        progress.set_run(
            run(temporary=True, state=state, preview=state == TransferState.REVIEW)
        )
        progress.refresh(
            SizeUnit.AUTOMATIC,
            can_cancel=state.active or state == TransferState.REVIEW,
            cancel_requested=False,
        )
    frame.Show()
    frame.Raise()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
    activity.SetFocus()
    app.Yield()
    try:
        assert wx.Window.FindFocus() == activity
        box = progress.GetSizer().GetStaticBox()
        menu = frame.GetMenuBar()
        assert_unique_mnemonics(
            [menu.GetMenuLabel(index) for index in range(menu.GetMenuCount())]
            + [box.GetLabel(), progress.details.GetLabel(), progress.cancel.GetLabel()]
        )
        processed = []
        with keyboard_modifiers((win32con.VK_MENU, win32con.VK_LMENU)):
            post_key(activity, ord("M"))
            after_native_messages(lambda: processed.append(True))
            pump(app, lambda: bool(processed))
        expected = activity if state is None else progress.metrics
        assert wx.Window.FindFocus() == expected
        if state is not None:
            assert (
                progress.metrics.GetFocusedItem()
                == progress.metrics.GetFirstSelected()
                == 0
            )
        assert frame.notebook.GetCurrentPage() == frame.activity
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.native
def test_temporary_transfer_live_update_keeps_focused_row(app):
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    progress = frame.transfer_progress
    table = progress.metrics
    active = run(
        temporary=True,
        state=TransferState.RUNNING,
        preview=False,
        metrics=TransferMetrics(bytes=20_000_000, total=100_000_000),
    )

    def refresh(current):
        progress.set_run(current)
        progress.refresh(SizeUnit.AUTOMATIC, can_cancel=True, cancel_requested=False)

    try:
        refresh(active)
        frame.Show()
        frame.Raise()
        table.SetFocus()
        app.Yield()
        with keyboard_modifiers():
            post_key(table, win32con.VK_DOWN)
            pump(app, lambda: table.GetFirstSelected() == 1)
        assert table.GetColumnCount() == 2
        assert not table.HasFlag(wx.LC_NO_HEADER)
        assert [table.GetColumn(index).GetText() for index in range(2)] == [
            "Field",
            "Value",
        ]
        assert table.GetItemRect(4).GetBottom() < table.GetClientSize().height
        labels = [table.GetItemText(index) for index in range(table.GetItemCount())]
        transferred = table.GetItemText(1, 1)
        percent = table.GetItemText(2, 1)
        refresh(replace(active, metrics=replace(active.metrics, bytes=35_000_000)))
        assert table.GetItemText(1, 1) != transferred
        assert table.GetItemText(2, 1) != percent
        assert [
            table.GetItemText(index) for index in range(table.GetItemCount())
        ] == labels
        assert table.GetFocusedItem() == table.GetFirstSelected() == 1
        assert wx.Window.FindFocus() == table
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("failed_during_launch", [False, True])
def test_failed_temporary_transfer_area_can_be_hidden_with_keyboard(
    app, failed_during_launch
):
    language = Language.ENGLISH
    frame = MainFrame(Translation(language), language)
    progress = frame.transfer_progress
    failed = run(temporary=True, state=TransferState.FAILED, preview=False)

    def refresh(*, launch_active=False):
        progress.refresh(
            SizeUnit.AUTOMATIC,
            can_cancel=False,
            cancel_requested=False,
            launch_active=launch_active,
        )

    try:
        if failed_during_launch:
            progress.set_run(
                replace(
                    run(temporary=True, state=TransferState.REVIEW),
                    profile=failed.profile,
                )
            )
            progress.launch_issue = Issue.TRANSFER_FAILED
            refresh(launch_active=True)
            assert not progress.hide_area.IsShown()
        else:
            progress.set_run(replace(failed, state=TransferState.CANCELLING))
            refresh()
            assert not progress.hide_area.IsShown()
            progress.set_run(failed)
        refresh()
        frame.Show()
        frame.Raise()
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
        (progress.metrics if failed_during_launch else progress.details).SetFocus()
        app.Yield()
        assert progress.hide_area.IsShownOnScreen()
        assert wx.Window.FindFocus().Navigate(wx.NavigationKeyEvent.IsForward)
        assert wx.Window.FindFocus() == progress.hide_area
        with keyboard_modifiers():
            post_key(progress.hide_area, win32con.VK_SPACE)
            pump(app, lambda: not progress.IsShownOnScreen())
        assert frame.notebook.GetCurrentPage() == frame.activity
        assert wx.Window.FindFocus() == frame.notebook
        progress.set_run(failed)
        refresh()
        assert not progress.IsShown()
    finally:
        frame.Destroy()
        app.Yield()
