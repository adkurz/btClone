"""Native shortcut dispatch, input isolation and transfer progress controls."""

from dataclasses import replace

import pytest
import win32api
import win32con
import wx
from mnemonic_helpers import assert_unique_mnemonics
from native_keyboard_helpers import (
    MODIFIERS,
    after_native_messages,
    dispatch_shortcut,
    keyboard_modifiers,
    post_key,
)
from native_setup_helpers import click
from test_native import app as app
from test_native import pump
from test_transfers import run

from btclone.domain.models import Issue, Language, SizeUnit
from btclone.domain.transfers import TransferMetrics, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("failure", [False, True])
def test_modifier_scope_restores_after_success_or_exception(app, failure):
    # Run with the same initialized native message loop as the shortcut
    # tests. A preceding subprocess test can leave input messages pending.
    app.Yield()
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
    pending = None

    def start():
        nonlocal pending
        post_key(table, win32con.VK_F2)
        pending = after_native_messages(lambda: order.append("check"))

    try:
        table.SetFocus()
        app.Yield()
        with keyboard_modifiers():
            wx.CallAfter(start)
            pump(app, lambda: "check" in order)
        assert order == ["native key-up", "check"]
    finally:
        if pending is not None:
            pending.Stop()
        frame.Destroy()
        app.Yield()


@pytest.mark.native
def test_global_shortcuts_dispatch_only_the_available_command(app):
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    commands = []
    shortcuts = [
        (ord("N"), False, "remote_create"),
        (ord("M"), False, "mount_create"),
        (ord("T"), False, "transfer_create"),
        (ord("T"), True, "transfer_temporary"),
        (0xBC, False, "preferences"),  # VK_OEM_COMMA
        (ord("Q"), False, "exit"),
    ]
    frame.Bind(wx.EVT_MENU, lambda event: commands.append(event.GetId()))
    frame.Show()
    try:
        table = frame.mounts.table
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
        table.SetFocus()
        app.Yield()
        dispatch_shortcut(app, table, win32con.VK_F1)
        assert commands == [frame.actions["manual"]]
        commands.clear()
        for key, shift, action in shortcuts:
            identity = frame.actions[action]
            assert frame.GetMenuBar().IsEnabled(identity)
            dispatch_shortcut(app, table, key, ctrl=True, shift=shift)
            assert commands == [identity], action
            commands.clear()
            if action in {"transfer_create", "transfer_temporary"}:
                frame.GetMenuBar().Enable(identity, False)
                dispatch_shortcut(app, table, key, ctrl=True, shift=shift)
                assert not commands, action
                frame.GetMenuBar().Enable(identity, True)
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
        table.Select(1)
        table.Focus(1)
        box = progress.GetSizer().GetStaticBox()
        menu = frame.GetMenuBar()
        assert_unique_mnemonics(
            [menu.GetMenuLabel(index) for index in range(menu.GetMenuCount())]
            + [box.GetLabel(), progress.details.GetLabel(), progress.cancel.GetLabel()]
        )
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
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("failed_during_launch", [False, True])
def test_failed_temporary_transfer_area_stays_hidden_after_refresh(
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
        app.Yield()
        assert progress.hide_area.IsShownOnScreen()
        assert progress.hide_area.IsEnabled()
        click(progress.hide_area)
        assert not progress.IsShownOnScreen()
        assert frame.notebook.GetCurrentPage() == frame.activity
        progress.set_run(failed)
        refresh()
        assert not progress.IsShown()
    finally:
        frame.Destroy()
        app.Yield()
