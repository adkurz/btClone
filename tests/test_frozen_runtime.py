"""Isolated native loader tests; never change the pytest process DLL directory."""

import subprocess
import sys

import pytest


@pytest.mark.integration
def test_frozen_runtime_clears_child_search_and_supports_native_import(tmp_path):
    code = """
import ctypes, sys
from ctypes import wintypes
import rclone_manager.infrastructure.frozen_runtime as runtime
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.SetDllDirectoryW.argtypes = [wintypes.LPCWSTR]
kernel.SetDllDirectoryW.restype = wintypes.BOOL
kernel.GetDllDirectoryW.argtypes = [wintypes.DWORD, wintypes.LPWSTR]
kernel.GetDllDirectoryW.restype = wintypes.DWORD
root = sys.argv[1]
assert kernel.SetDllDirectoryW(root)
runtime.prepare_external_program_runtime()
buffer = ctypes.create_unicode_buffer(32768)
assert kernel.GetDllDirectoryW(len(buffer), buffer) > 0
sys.frozen = True
sys._MEIPASS = root
runtime.prepare_external_program_runtime()
assert kernel.GetDllDirectoryW(len(buffer), buffer) == 0
assert runtime._bundle_directory_handle is not None
import win32cred, wx
assert wx.version()
assert not any(name.startswith('keyring') for name in sys.modules)
runtime.prepare_external_program_runtime()
assert kernel.GetDllDirectoryW(len(buffer), buffer) == 0
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], check=True, timeout=15)


def test_missing_frozen_runtime_fails_closed(monkeypatch):
    from rclone_manager.domain.models import Issue, OperationError
    from rclone_manager.infrastructure import frozen_runtime

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", "relative", raising=False)
    with pytest.raises(OperationError) as error:
        frozen_runtime.prepare_external_program_runtime()
    assert error.value.issue == Issue.CHECK_FAILED
    assert frozen_runtime._bundle_directory_handle is None


@pytest.mark.parametrize("failure", ["register", "reset"])
def test_native_loader_failure_has_no_fallback_or_leaked_handle(
    monkeypatch, tmp_path, failure
):
    from rclone_manager.domain.models import Issue, OperationError
    from rclone_manager.infrastructure import frozen_runtime

    class Handle:
        closed = False

        def close(self):
            self.closed = True

    class Reset:
        def __call__(self, value):
            assert value is None
            return False

    class Kernel:
        SetDllDirectoryW = Reset()

    handle = Handle()

    def register(_path):
        if failure == "register":
            raise OSError("test registration denial")
        return handle

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(frozen_runtime.os, "add_dll_directory", register)
    monkeypatch.setattr(
        frozen_runtime.ctypes, "WinDLL", lambda *args, **kwargs: Kernel()
    )
    with pytest.raises(OperationError) as error:
        frozen_runtime.prepare_external_program_runtime()
    assert error.value.issue == Issue.CHECK_FAILED
    assert handle.closed == (failure == "reset")
    assert frozen_runtime._bundle_directory_handle is None
