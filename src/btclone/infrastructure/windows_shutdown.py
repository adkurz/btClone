"""Windows shutdown ordering and the native reason displayed for a veto."""

import ctypes
from ctypes import wintypes

from btclone.domain.models import Issue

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
