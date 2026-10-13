"""Native launcher API fixtures; these do not replace disposable MSI/UAC acceptance."""

import ctypes as c
import subprocess
import threading
from ctypes import wintypes as w
from pathlib import Path

import pytest

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure import msi


class Api:
    def __init__(self, function):
        self.function = function

    def __call__(self, *arguments):
        return self.function(*arguments)


def adapters(monkeypatch, exit_code=0, reject=False):
    observed = {}

    def execute(pointer):
        info = c.cast(pointer, c.POINTER(msi.ShellInfo)).contents
        observed.update(
            verb=info.verb,
            executable=info.file,
            arguments=info.parameters,
            flags=info.mask,
            show=info.show,
        )
        if reject:
            c.set_last_error(1223)
            return False
        info.process = 12345
        return True

    def times(handle, created, *args):
        c.cast(created, c.POINTER(w.FILETIME)).contents.dwLowDateTime = 7
        return True

    def code(handle, pointer):
        c.cast(pointer, c.POINTER(w.DWORD)).contents.value = exit_code
        return True

    class Shell:
        ShellExecuteExW = Api(execute)

    class Kernel:
        GetProcessId = Api(lambda handle: 77)
        GetProcessTimes = Api(times)
        WaitForSingleObject = Api(lambda handle, timeout: 0)
        GetExitCodeProcess = Api(code)
        CloseHandle = Api(lambda handle: observed.update(closed=handle) or True)

    monkeypatch.setattr(
        msi.c,
        "WinDLL",
        lambda name, **kwargs: Shell() if name == "shell32" else Kernel(),
    )
    monkeypatch.setattr(msi, "system_directory", lambda: Path("C:/Windows/System32"))
    return observed


@pytest.mark.parametrize("code", [0, 3010, 1602, 1603])
def test_launch_full_ui_only_exact_installer_and_journal_identity(monkeypatch, code):
    observed = adapters(monkeypatch, code)
    path = Path("C:/test-only path/ä/artifact.bin")
    started = []
    result = msi.launch_msi(
        path,
        lambda pid, created: started.append((pid, created)),
        threading.Event(),
        lambda: None,
    )
    assert result == code and started == [(77, "7")]
    assert observed["verb"] == "runas"
    assert observed["executable"] == "C:\\Windows\\System32\\msiexec.exe"
    assert observed["arguments"] == subprocess.list2cmdline(
        ["/i", str(path), "/norestart"]
    )
    assert "/quiet" not in observed["arguments"] and observed["show"] == 1
    assert observed["closed"] == 12345


def test_uac_decline_is_not_success_or_installed(monkeypatch):
    observed = adapters(monkeypatch, reject=True)
    with pytest.raises(OperationError) as failure:
        msi.launch_msi(
            Path("C:/test-only/artifact.bin"),
            lambda *args: pytest.fail("Declined UAC has no process"),
            threading.Event(),
            lambda: None,
        )
    assert failure.value.issue == Issue.ELEVATION and "closed" not in observed


def test_failed_journal_after_launch_closes_handle_without_terminating_msi(monkeypatch):
    observed = adapters(monkeypatch)

    def failed(*args):
        raise OperationError(Issue.STATE_STORAGE)

    with pytest.raises(OperationError):
        msi.launch_msi(
            Path("C:/test-only/artifact.bin"), failed, threading.Event(), lambda: None
        )
    assert observed["closed"] == 12345
