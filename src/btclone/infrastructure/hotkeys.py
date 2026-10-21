"""GUI-thread Windows hotkey ownership with transactional replacement."""

import ctypes
from ctypes import wintypes

from btclone.domain.hotkeys import Hotkey
from btclone.domain.models import Issue, OperationError

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = (
    wintypes.HWND,
    ctypes.c_int,
    wintypes.UINT,
    wintypes.UINT,
)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.restype = wintypes.BOOL
MOD_NOREPEAT = 0x4000


class WindowHotkey:
    """Reserve a candidate beside the old key until persistence succeeds.

    All calls must run on the window's GUI thread. No hooks, worker, polling or
    elevation are needed. Windows releases registrations when the HWND dies.
    """

    def __init__(self, handle: int) -> None:
        self.handle = handle
        self.active: tuple[int, Hotkey] | None = None
        self.candidate: tuple[int, Hotkey] | None = None

    def prepare(self, hotkey: Hotkey) -> None:
        """Keep the old binding intact on a conflict or failed settings save."""
        self.rollback()
        if self.active and self.active[1] == hotkey:
            return
        identity = 0xBC11 if self.active and self.active[0] == 0xBC10 else 0xBC10
        if not user32.RegisterHotKey(
            self.handle, identity, hotkey.modifiers | MOD_NOREPEAT, hotkey.key
        ):
            raise OperationError(Issue.HOTKEY_UNAVAILABLE)
        self.candidate = identity, hotkey

    def foreground(self) -> bool:
        """Request activation only after a user explicitly restores the window.

        Windows may deny activation; the existing frame attention indicator is
        the fallback. Never attach another application's input thread.
        """
        return bool(user32.SetForegroundWindow(self.handle))

    def _release(self, identity: int) -> None:
        if not user32.UnregisterHotKey(self.handle, identity):
            raise OperationError(Issue.HOTKEY_UNAVAILABLE)

    def commit(self) -> None:
        if self.candidate:
            if self.active:
                self._release(self.active[0])
            self.active, self.candidate = self.candidate, None

    def rollback(self) -> None:
        if self.candidate:
            self._release(self.candidate[0])
            self.candidate = None

    def close(self) -> None:
        self.rollback()
        if self.active:
            self._release(self.active[0])
            self.active = None
