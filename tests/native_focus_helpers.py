"""Failure-only native focus metadata, excluding all window text and values."""

import pywintypes
import win32gui
import win32process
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
    foreground = win32gui.GetForegroundWindow()
    foreground_owner: dict[str, object] = {"handle": foreground}
    if foreground:
        try:
            thread, process = win32process.GetWindowThreadProcessId(foreground)
            foreground_owner.update(
                thread=thread,
                process=process,
                window_class=win32gui.GetClassName(foreground),
            )
        except pywintypes.error as exc:
            # A foreign window may close between the snapshot's native calls.
            foreground_owner["unavailable"] = exc.winerror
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
        "foreground_handle": foreground,
        "foreground_owner": foreground_owner,
        "top_windows": [
            {
                "chain": chain(window),
                "modal": isinstance(window, wx.Dialog) and window.IsModal(),
            }
            for window in wx.GetTopLevelWindows()
            if window
        ],
    }
