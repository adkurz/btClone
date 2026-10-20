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
