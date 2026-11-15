"""Windows shutdown ordering and the native reason displayed for a veto."""

import ctypes
from collections.abc import Callable
from ctypes import wintypes

import win32con

from btclone.domain.models import Issue

ENDSESSION_CRITICAL = 0x40000000  # WinUser.h

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.SetProcessShutdownParameters.argtypes = (wintypes.DWORD, wintypes.DWORD)
_kernel32.SetProcessShutdownParameters.restype = wintypes.BOOL
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
_user32.GetSystemMetrics.restype = ctypes.c_int
_user32.ShutdownBlockReasonCreate.argtypes = (wintypes.HWND, wintypes.LPCWSTR)
_user32.ShutdownBlockReasonCreate.restype = wintypes.BOOL
_user32.ShutdownBlockReasonDestroy.argtypes = (wintypes.HWND,)
_user32.ShutdownBlockReasonDestroy.restype = wintypes.BOOL
_kernel32.GetCurrentThreadId.argtypes = ()
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD
_HookProc = ctypes.WINFUNCTYPE(
    wintypes.LPARAM, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
)
_user32.SetWindowsHookExW.argtypes = (
    ctypes.c_int,
    _HookProc,
    wintypes.HINSTANCE,
    wintypes.DWORD,
)
_user32.SetWindowsHookExW.restype = wintypes.HHOOK
_user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
_user32.UnhookWindowsHookEx.restype = wintypes.BOOL
_user32.CallNextHookEx.argtypes = (
    wintypes.HHOOK,
    ctypes.c_int,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
_user32.CallNextHookEx.restype = wintypes.LPARAM


class _WindowMessage(ctypes.Structure):
    _fields_ = [
        ("lparam", wintypes.LPARAM),
        ("wparam", wintypes.WPARAM),
        ("message", wintypes.UINT),
        ("window", wintypes.HWND),
    ]


class SessionMessages:
    """Observe native session flags and cancellation on the owning GUI thread."""

    def __init__(self, cancelled: Callable[[], None]) -> None:
        self.critical_query = False

        # wx emits one app-wide query and drops WM_ENDSESSION with wParam false.
        # The queried window can be a dialog, so watch the GUI thread's windows.
        def receive(code: int, wparam: int, lparam: int) -> int:
            result = _user32.CallNextHookEx(None, code, wparam, lparam)
            if code == win32con.HC_ACTION:
                message = _WindowMessage.from_address(lparam)
                if message.message == win32con.WM_QUERYENDSESSION:
                    self.critical_query = bool(message.lparam & ENDSESSION_CRITICAL)
                elif message.message == win32con.WM_ENDSESSION and not message.wparam:
                    cancelled()
            return int(result)

        self.callback = _HookProc(receive)
        self.handle = _user32.SetWindowsHookExW(
            win32con.WH_CALLWNDPROC, self.callback, None, _kernel32.GetCurrentThreadId()
        )
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        """Detach the hook before releasing the Python callback."""
        if self.handle and _user32.UnhookWindowsHookEx(self.handle):
            self.handle = None


def configure_shutdown_order() -> Issue:
    """Receive the session query ahead of owned rclone processes at level 0x280."""
    return (
        Issue.NONE
        if _kernel32.SetProcessShutdownParameters(0x281, 0)
        else Issue.UNEXPECTED
    )


def session_is_ending() -> bool:
    """Check Windows' current state, which clears when shutdown is cancelled."""
    return bool(_user32.GetSystemMetrics(0x2000))  # SM_SHUTTINGDOWN


class ShutdownReason:
    """Register a blocker on the GUI thread, including while the frame is hidden."""

    def __init__(self, handle: int) -> None:
        self.handle = handle
        self.registered = False

    def show(self, reason: str) -> bool:
        if _user32.ShutdownBlockReasonCreate(self.handle, reason):
            self.registered = True
        return self.registered

    def clear(self) -> None:
        if self.registered and _user32.ShutdownBlockReasonDestroy(self.handle):
            self.registered = False
