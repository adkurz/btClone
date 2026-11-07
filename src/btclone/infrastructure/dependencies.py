"""Real, non-mutating external dependency probes for Windows x64."""

import hashlib
import os
import re
import struct
import threading
import winreg
from datetime import UTC, datetime
from pathlib import Path

import win32api
import win32con
import win32file
import win32profile
import win32security

from btclone.domain.models import Assessment, Issue, OperationError, State
from btclone.infrastructure.install_records import rclone_locations
from btclone.infrastructure.process import run_probe


def local_absolute(value: str) -> Path:
    path = Path(value)
    if (
        not path.is_absolute()
        or str(path).startswith("\\\\")
        or ":" in str(path)[2:]
        or any(ord(char) < 32 for char in value)
        or win32file.GetDriveType(path.anchor) not in (2, 3)
    ):
        raise OperationError(Issue.PATH)
    return path


def pe_architecture(path: Path) -> str:
    """Read bounded PE headers without loading or executing an untrusted image."""
    with path.open("rb") as stream:
        header = stream.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            raise OperationError(Issue.ARCHITECTURE)
        offset = struct.unpack_from("<I", header, 60)[0]
        if offset < 64 or offset > 1024 * 1024:
            raise OperationError(Issue.ARCHITECTURE)
        stream.seek(offset)
        signature = stream.read(26)
        if len(signature) != 26 or signature[:4] != b"PE\0\0":
            raise OperationError(Issue.ARCHITECTURE)
        machine = struct.unpack_from("<H", signature, 4)[0]
        optional_magic = struct.unpack_from("<H", signature, 24)[0]
        if machine != 0x8664 or optional_magic != 0x20B:
            raise OperationError(Issue.ARCHITECTURE)
        return "amd64"


def fingerprint(path: Path, cancel: threading.Event) -> tuple[str, str]:
    before = path.stat()
    if before.st_size > 256 * 1024 * 1024 or not path.is_file():
        raise OperationError(Issue.PATH)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            digest.update(chunk)
    after = path.stat()
    identity = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    if identity != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise OperationError(Issue.CHANGED)
    return digest.hexdigest(), ":".join(map(str, identity))


def current_search_path() -> str:
    """Read Windows' current user/system PATH without inheriting stale values.

    CreateEnvironmentBlock merges and expands the installed environment for the
    current user. Only PATH is used for discovery; process/config environments
    remain untouched. pywin32 releases the native environment block itself.
    """
    try:
        token = win32security.OpenProcessToken(
            win32api.GetCurrentProcess(),
            win32con.TOKEN_QUERY | win32con.TOKEN_DUPLICATE,
        )
        try:
            environment = win32profile.CreateEnvironmentBlock(int(token), False)
        finally:
            token.Close()
        return next(
            (value for key, value in environment.items() if key.upper() == "PATH"), ""
        )
    except win32api.error as exc:
        raise OperationError(Issue.CHECK_FAILED) from exc


class WindowsDependencies:
    def __init__(self, cancel: threading.Event) -> None:
        self.cancel = cancel

    def candidates(self) -> tuple[str, ...]:
        """Only explicit absolute local PATH directories, never implicit cwd search."""
        if self.cancel.is_set():
            return ()
        found: dict[str, str] = {}
        directories = (
            *current_search_path().split(os.pathsep)[:256],
            *rclone_locations(self.cancel),
        )
        for entry in directories:
            if self.cancel.is_set():
                break
            try:
                directory = local_absolute(entry.strip('"'))
                path = directory / "rclone.exe"
                # Resolve local package-manager aliases, then enforce local storage.
                if path.is_file():
                    resolved = local_absolute(str(path.resolve(strict=True)))
                    found[str(resolved).casefold()] = str(resolved)
            except OperationError, OSError, RuntimeError:
                continue
            if len(found) >= 16:
                break
        return tuple(found.values())

    def rclone(self, path: str) -> Assessment:
        timestamp = datetime.now(UTC).isoformat()
        try:
            executable = local_absolute(path)
            if not executable.exists():
                return Assessment(
                    State.MISSING, Issue.MISSING, path, checked_at=timestamp
                )
            # Keep confirmed launch path; symlinks/aliases are followed only to
            # inspect their local target, never to accept a network executable.
            local_absolute(str(executable.resolve(strict=True)))
            # Deny replacement/writing of the executable through validation and
            # process launch. Only our handle is closed; external installs are
            # never modified. Hashes remain change detectors, not trust proofs.
            held = win32file.CreateFile(
                str(executable),
                win32con.GENERIC_READ,
                win32con.FILE_SHARE_READ,
                None,
                win32con.OPEN_EXISTING,
                win32con.FILE_ATTRIBUTE_NORMAL,
                None,
            )
            try:
                architecture = pe_architecture(executable)
                digest, identity = fingerprint(executable, self.cancel)
                output = run_probe(executable, ("version",), self.cancel).decode(
                    "utf-8"
                )
                if fingerprint(executable, self.cancel) != (digest, identity):
                    raise OperationError(Issue.CHANGED)
            finally:
                held.Close()
            match = re.search(r"^rclone v(\d+\.\d+\.\d+(?:[-\w.]+)?)\r?$", output, re.M)
            if (
                match is None
                or "os/type: windows" not in output
                or "os/arch: amd64" not in output
            ):
                raise OperationError(Issue.VERSION)
            return Assessment(
                State.READY,
                Issue.NONE,
                str(executable),
                match[1],
                architecture,
                digest,
                identity,
                timestamp,
            )
        except OperationError as exc:
            return Assessment(State.INVALID, exc.issue, path, checked_at=timestamp)
        except OSError, ValueError, UnicodeError, win32api.error:
            return Assessment(
                State.INVALID, Issue.CHECK_FAILED, path, checked_at=timestamp
            )

    def winfsp(self) -> Assessment:
        """Registry discovery plus x64 runtime/version inspection, not a mount test.

        WinFsp's legitimate SxS bin link is followed and verified as a local file.
        No DLL is loaded into the manager; no driver is started or installed.
        """
        timestamp = datetime.now(UTC).isoformat()
        locations: list[str] = []
        failed = False
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\WinFsp",
                    0,
                    winreg.KEY_READ | view,
                ) as key:
                    value, kind = winreg.QueryValueEx(key, "InstallDir")
                    if kind != winreg.REG_SZ or not isinstance(value, str):
                        failed = True
                    else:
                        locations.append(value)
            except FileNotFoundError:
                continue
            except OSError:
                failed = True
        for location in dict.fromkeys(locations):
            try:
                runtime = local_absolute(location) / "bin" / "winfsp-x64.dll"
                local_absolute(str(runtime.resolve(strict=True)))
                architecture = pe_architecture(runtime)
                info = win32api.GetFileVersionInfo(str(runtime), "\\")
                high, low = info["FileVersionMS"], info["FileVersionLS"]
                version = ".".join(
                    map(str, (high >> 16, high & 0xFFFF, low >> 16, low & 0xFFFF))
                )
                return Assessment(
                    State.READY,
                    Issue.NONE,
                    str(runtime),
                    version,
                    architecture,
                    checked_at=timestamp,
                )
            except OSError, OperationError, win32api.error, KeyError:
                failed = True
        return Assessment(
            State.FAILED if failed else State.MISSING,
            Issue.CHECK_FAILED if failed else Issue.MISSING,
            checked_at=timestamp,
        )
