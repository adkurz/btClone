"""Failure-only native focus metadata, excluding all window text and values."""

import win32gui
import wx


def focus_state(expected: wx.Window) -> dict[str, object]:
    """Describe native ownership/state without changing focus or pumping events."""

    def chain(window: wx.Window | None) -> list[dict[str, object]]:
        states: list[dict[str, object]] = []
        while window:
            handle = window.GetHandle()
            states.append(
                {
                    "class": type(window).__name__,
                    "handle": handle,
                    "enabled": window.IsEnabled(),
                    "shown": window.IsShown(),
                    "deleting": window.IsBeingDeleted(),
                    "native_enabled": bool(handle and win32gui.IsWindowEnabled(handle)),
                    "native_visible": bool(handle and win32gui.IsWindowVisible(handle)),
                }
            )
            window = window.GetParent()
        return states

    loop = wx.EventLoopBase.GetActive()
    return {
        "main_thread": wx.IsMainThread(),
        "expected": chain(expected),
        "focused": chain(wx.Window.FindFocus()),
        "loop": (
            {
                "class": type(loop).__name__,
                "main": loop.IsMain(),
                "running": loop.IsRunning(),
                "yielding": loop.IsYielding(),
            }
            if loop
            else None
        ),
        "active_handle": win32gui.GetActiveWindow(),
        "foreground_handle": win32gui.GetForegroundWindow(),
        "top_windows": [
            {
                "chain": chain(window),
                "modal": isinstance(window, wx.Dialog) and window.IsModal(),
            }
            for window in wx.GetTopLevelWindows()
            if window
        ],
    }
