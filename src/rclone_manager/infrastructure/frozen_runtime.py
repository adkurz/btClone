"""Keep bundled DLL lookup local to the manager, never inherited by rclone."""

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from rclone_manager.domain.models import Issue, OperationError

# Own the AddDllDirectory handle for the process lifetime. Unlike SetDllDirectory,
# this search entry supports later native imports without leaking to child apps.
_bundle_directory_handle: object | None = None


def prepare_external_program_runtime() -> None:
    """Replace PyInstaller's inherited DLL directory before starting any worker.

    Source runs leave the loader unchanged. Frozen Windows runs register bundled
    DLLs for Python's explicit LOAD_LIBRARY_SEARCH_USER_DIRS imports, then reset
    the legacy directory inherited by external processes. This is done once on
    the GUI thread before workers exist, avoiding process-wide launch races.
    """
    global _bundle_directory_handle
    if not getattr(sys, "frozen", False) or _bundle_directory_handle is not None:
        return
    try:
        directory = Path(getattr(sys, "_MEIPASS", ""))
        if not directory.is_absolute() or not directory.is_dir():
            raise OSError("Missing bundle runtime")
        handle = os.add_dll_directory(str(directory))
        try:
            set_directory = ctypes.WinDLL(
                "kernel32", use_last_error=True
            ).SetDllDirectoryW
            set_directory.argtypes = [wintypes.LPCWSTR]
            set_directory.restype = wintypes.BOOL
            if not set_directory(None):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            handle.close()
            raise
        _bundle_directory_handle = handle
    except OSError as exc:
        raise OperationError(Issue.CHECK_FAILED) from exc
