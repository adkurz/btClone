"""Target only owned windows and scope synthetic modifiers to the test thread.

PostMessage does not define keyboard state. SetKeyboardState changes only the
calling thread's input table; no AttachThreadInput or global injection is used.
https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setkeyboardstate
"""

import ctypes
from collections.abc import Callable, Generator
from contextlib import contextmanager
from ctypes import wintypes

import win32api
import win32con
import win32gui
import win32process
import wx
from test_native import pump

MODIFIERS = (
    win32con.VK_SHIFT,
    win32con.VK_LSHIFT,
    win32con.VK_RSHIFT,
    win32con.VK_CONTROL,
    win32con.VK_LCONTROL,
    win32con.VK_RCONTROL,
    win32con.VK_MENU,
    win32con.VK_LMENU,
    win32con.VK_RMENU,
    win32con.VK_LWIN,
    win32con.VK_RWIN,
)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_set_state = _user32.SetKeyboardState
_set_state.argtypes = (ctypes.POINTER(wintypes.BYTE),)
_set_state.restype = wintypes.BOOL


def _write(state: bytes | bytearray) -> None:
    if not _set_state((wintypes.BYTE * 256).from_buffer_copy(state)):
        raise ctypes.WinError(ctypes.get_last_error())


@contextmanager
def keyboard_modifiers(pressed: tuple[int, ...] = ()) -> Generator[None]:
    """Set an explicit test-thread modifier state and restore it even on failure."""
    if any(key not in MODIFIERS for key in pressed):
        raise ValueError("Only modifier keys belong in a synthetic modifier state")
    original = win32api.GetKeyboardState()
    state = bytearray(original)
    for key in MODIFIERS:
        state[key] = 0x80 if key in pressed else 0
    try:
        _write(state)
        yield
    finally:
        _write(original)


def post_key(window: wx.Window, key: int) -> None:
    """Exercise native key dispatch in this thread's window, never another app."""
    handle = window.GetHandle()
    thread, process = win32process.GetWindowThreadProcessId(handle)
    assert thread == win32api.GetCurrentThreadId()
    assert process == win32api.GetCurrentProcessId()
    scan = win32api.MapVirtualKey(key, 0) << 16
    win32gui.PostMessage(handle, win32con.WM_KEYDOWN, key, scan | 1)
    win32gui.PostMessage(
        handle, win32con.WM_KEYUP, key, scan | 1 | (1 << 30) | (1 << 31)
    )


def after_native_messages(check: Callable[[], None]) -> wx.CallLater:
    """Run once after prior native messages, not merely wx pending callbacks.

    WM_TIMER has lower queue priority than posted/input/focus messages. Use the
    minimum positive timer interval for this ordering boundary, never to retry an
    outcome assertion. CallAfter can precede already-posted Windows key messages.
    https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-timer
    """
    return wx.CallLater(1, check)


def dispatch_shortcut(
    app: wx.App,
    window: wx.Window,
    key: int,
    *,
    ctrl: bool = False,
    shift: bool = False,
    alt: bool = False,
    complete: Callable[[], bool] | None = None,
    timeout: float = 8,
) -> None:
    """Wait for dispatch, including commands expected to do nothing.

    For a modal command, wait for the dialog to finish before exiting the loop.
    """
    modifiers = ()
    if ctrl:
        modifiers += (win32con.VK_CONTROL, win32con.VK_LCONTROL)
    if shift:
        modifiers += (win32con.VK_SHIFT, win32con.VK_LSHIFT)
    if alt:
        modifiers += (win32con.VK_MENU, win32con.VK_LMENU)
    with keyboard_modifiers(modifiers):
        post_key(window, key)
        processed = []
        pending = after_native_messages(lambda: processed.append(True))
        try:
            pump(
                app,
                lambda: bool(processed) and (complete is None or complete()),
                timeout,
            )
        finally:
            pending.Stop()
