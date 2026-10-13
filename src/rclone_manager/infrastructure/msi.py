"""Launch only the consented MSI with the native Windows UAC/full-UI boundary."""

import ctypes as c
import subprocess
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from ctypes import wintypes as w
from pathlib import Path

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.process import run_probe


class ShellInfo(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("mask", w.ULONG),
        ("hwnd", w.HWND),
        ("verb", w.LPCWSTR),
        ("file", w.LPCWSTR),
        ("parameters", w.LPCWSTR),
        ("directory", w.LPCWSTR),
        ("show", c.c_int),
        ("instance", w.HINSTANCE),
        ("id_list", c.c_void_p),
        ("class_name", w.LPCWSTR),
        ("class_key", w.HKEY),
        ("hotkey", w.DWORD),
        ("icon_or_monitor", w.HANDLE),
        ("process", w.HANDLE),
    ]


@contextmanager
def shell_apartment() -> Generator[None]:
    """ShellExecuteEx requires COM on its issuing helper thread."""
    ole = c.WinDLL("ole32", use_last_error=True)
    initialize = ole.CoInitializeEx
    initialize.argtypes, initialize.restype = [c.c_void_p, w.DWORD], c.c_long
    close = ole.CoUninitialize
    close.argtypes, close.restype = [], None
    # STA | DISABLE_OLE1DDE, as specified by Windows shell guidance.
    if initialize(None, 0x6) < 0:
        raise OperationError(Issue.INSTALLER)
    try:
        yield
    finally:
        close()


def system_directory() -> Path:
    api = c.WinDLL("kernel32", use_last_error=True).GetSystemDirectoryW
    api.argtypes, api.restype = [w.LPWSTR, w.UINT], w.UINT
    value = c.create_unicode_buffer(32768)
    length = api(value, len(value))
    if not 0 < length < len(value):
        raise OperationError(Issue.INSTALLER)
    return Path(value.value)


def boot_identity(cancel: threading.Event) -> str:
    """Documented WMI LastBootUpTime; unavailable evidence never clears a restart."""
    from datetime import datetime

    executable = system_directory() / "WindowsPowerShell/v1.0/powershell.exe"
    command = "(Get-CimInstance Win32_OperatingSystem -ErrorAction Stop).LastBootUpTime.ToUniversalTime().ToString('o')"
    raw = run_probe(
        executable,
        ("-NoProfile", "-NonInteractive", "-Command", command),
        cancel,
        timeout=15,
        output_limit=512,
    )
    try:
        text = raw.decode("utf-8").strip()
        # Normalize to seconds; CIM's boot time is an OS observation, not a
        # wall-clock-minus-uptime estimate that clock changes could invalidate.
        return datetime.fromisoformat(text).isoformat(timespec="seconds")
    except (ValueError, UnicodeError) as exc:
        raise OperationError(Issue.OUTCOME_UNKNOWN) from exc


def process_identity(handle: int) -> str:
    kernel = c.WinDLL("kernel32", use_last_error=True)
    api = kernel.GetProcessTimes
    api.argtypes = [
        w.HANDLE,
        c.POINTER(w.FILETIME),
        c.POINTER(w.FILETIME),
        c.POINTER(w.FILETIME),
        c.POINTER(w.FILETIME),
    ]
    api.restype = w.BOOL
    created, exited, system, user = (
        w.FILETIME(),
        w.FILETIME(),
        w.FILETIME(),
        w.FILETIME(),
    )
    if not api(
        handle, c.byref(created), c.byref(exited), c.byref(system), c.byref(user)
    ):
        raise OperationError(Issue.OUTCOME_UNKNOWN)
    return str((created.dwHighDateTime << 32) | created.dwLowDateTime)


def installer_running(pid: int, identity: str) -> bool:
    kernel = c.WinDLL("kernel32", use_last_error=True)
    open_process = kernel.OpenProcess
    open_process.argtypes, open_process.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
    close = kernel.CloseHandle
    close.argtypes, close.restype = [w.HANDLE], w.BOOL
    wait = kernel.WaitForSingleObject
    wait.argtypes, wait.restype = [w.HANDLE, w.DWORD], w.DWORD
    handle = open_process(
        0x00101000, False, pid
    )  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
    if not handle:
        if c.get_last_error() == 87:  # exited, PID no longer present
            return False
        raise OperationError(Issue.OUTCOME_UNKNOWN)
    try:
        if process_identity(handle) != identity:
            return False
        state = wait(handle, 0)
        if state not in (0, 258):
            raise OperationError(Issue.OUTCOME_UNKNOWN)
        return state == 258
    finally:
        close(handle)


def launch_msi(
    path: Path,
    started: Callable[[int, str], None],
    cancel: threading.Event,
    waiting: Callable[[], None],
    *,
    deadline_seconds: int = 1200,
) -> int:
    """No silent UI/license acceptance, reboot, forced kill or name-based control.

    Once launched, cancellation belongs to the installer's own Cancel action.
    A cancelled parent or deadline retains durable evidence if the outcome is
    unknown. Only this returned process handle is observed and closed.
    """
    if cancel.is_set():
        raise OperationError(Issue.CANCELLED)
    shell = c.WinDLL("shell32", use_last_error=True)
    execute = shell.ShellExecuteExW
    execute.argtypes, execute.restype = [c.POINTER(ShellInfo)], w.BOOL
    executable = system_directory() / "msiexec.exe"
    info = ShellInfo()
    info.size, info.mask, info.show = c.sizeof(info), 0x00000040 | 0x00000100, 1
    info.verb, info.file = "runas", str(executable)
    info.parameters = subprocess.list2cmdline(["/i", str(path), "/norestart"])
    info.directory = str(path.parent)
    if not execute(c.byref(info)):
        raise OperationError(
            Issue.ELEVATION if c.get_last_error() == 1223 else Issue.INSTALLER
        )
    if not info.process:
        raise OperationError(Issue.OUTCOME_UNKNOWN)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    close = kernel.CloseHandle
    close.argtypes, close.restype = [w.HANDLE], w.BOOL
    wait = kernel.WaitForSingleObject
    wait.argtypes, wait.restype = [w.HANDLE, w.DWORD], w.DWORD
    get_pid = kernel.GetProcessId
    get_pid.argtypes, get_pid.restype = [w.HANDLE], w.DWORD
    get_code = kernel.GetExitCodeProcess
    get_code.argtypes, get_code.restype = [w.HANDLE, c.POINTER(w.DWORD)], w.BOOL
    try:
        pid = int(get_pid(info.process))
        started(pid, process_identity(int(info.process)))
        deadline = time.monotonic() + deadline_seconds
        while True:
            state = wait(info.process, 100)
            if state == 0:
                code = w.DWORD()
                if not get_code(info.process, c.byref(code)):
                    raise OperationError(Issue.OUTCOME_UNKNOWN)
                return int(code.value)
            if state != 258 or time.monotonic() >= deadline:
                raise OperationError(Issue.OUTCOME_UNKNOWN)
            if cancel.is_set():
                waiting()
                # The app may detach at shutdown. Never kill msiexec; its exact
                # PID/creation time is already journaled for reconciliation.
                raise OperationError(Issue.OUTCOME_UNKNOWN)
    finally:
        close(info.process)
