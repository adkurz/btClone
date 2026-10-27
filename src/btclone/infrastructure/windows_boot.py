"""Bounded read-only Windows boot observation for login scheduling."""

import ctypes as c
import threading
from ctypes import wintypes as w
from pathlib import Path

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.process import run_probe


def system_directory() -> Path:
    api = c.WinDLL("kernel32", use_last_error=True).GetSystemDirectoryW
    api.argtypes, api.restype = [w.LPWSTR, w.UINT], w.UINT
    value = c.create_unicode_buffer(32768)
    length = api(value, len(value))
    if not 0 < length < len(value):
        raise OperationError(Issue.LOGIN_STARTUP)
    return Path(value.value)


def boot_identity(cancel: threading.Event) -> str:
    """Read WMI LastBootUpTime; missing evidence never invents a login identity."""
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
