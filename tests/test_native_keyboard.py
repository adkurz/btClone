"""Synthetic input restores only its test-thread state on success and failure."""

import pytest
import win32api
import win32con
import wx
from native_keyboard_helpers import (
    MODIFIERS,
    after_native_messages,
    keyboard_modifiers,
    post_key,
)
from test_native import app as app
from test_native import pump

from btclone.domain.models import Language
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
