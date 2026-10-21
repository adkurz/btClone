"""Explicit current-user Run registration; no elevation, shell or global PATH."""

import hashlib
import subprocess
import sys
import winreg
from contextlib import suppress
from pathlib import Path
from typing import Protocol

from btclone.domain.models import Issue, OperationError

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


class LoginRegistration(Protocol):
    def enabled(self) -> bool: ...
    def set_enabled(self, enabled: bool) -> None: ...


def login_command(directory: Path) -> str:
    """Quote each argument for Windows; source runs use their exact environment."""
    executable = Path(sys.executable)
    arguments = [str(executable)]
    if not getattr(sys, "frozen", False):
        executable = executable.with_name("pythonw.exe")
        arguments = [str(executable), "-m", "btclone"]
    if (
        not directory.is_absolute()
        or not executable.is_absolute()
        or str(directory).startswith("\\\\")
        or str(executable).startswith("\\\\")
        or not executable.is_file()
    ):
        raise OperationError(Issue.LOGIN_STARTUP)
    arguments += ["--login", "--state-dir", str(directory)]
    command = subprocess.list2cmdline(arguments)
    # Windows Run values are documented as limited to 260 characters.
    if len(command) > 260 or any(c in command for c in "\r\n\x00"):
        raise OperationError(Issue.LOGIN_STARTUP)
    return command


class WindowsLoginStartup:
    """Own one exact state-root registration, preserving unrelated values.

    A moved portable folder requires explicit Save to update its old registration.
    The adapter never trusts or launches an existing registry command.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        identity = hashlib.sha256(str(directory).casefold().encode()).hexdigest()[:24]
        self.name = "btClone-" + identity

    @property
    def command(self) -> str:
        return login_command(self.directory)

    def enabled(self) -> bool:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                value, kind = winreg.QueryValueEx(key, self.name)
            return kind == winreg.REG_SZ and value == self.command
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise OperationError(Issue.LOGIN_STARTUP) from exc

    def set_enabled(self, enabled: bool) -> None:
        if type(enabled) is not bool:
            raise OperationError(Issue.LOGIN_STARTUP)
        try:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE
            ) as key:
                if enabled:
                    winreg.SetValueEx(key, self.name, 0, winreg.REG_SZ, self.command)
                else:
                    with suppress(FileNotFoundError):
                        winreg.DeleteValue(key, self.name)
            if self.enabled() != enabled:
                raise OperationError(Issue.LOGIN_STARTUP)
        except OSError as exc:
            raise OperationError(Issue.LOGIN_STARTUP) from exc
