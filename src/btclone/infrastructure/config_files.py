"""Bounded config observations and protected sensitive artifact storage."""

import hashlib
import re
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pywintypes
import win32con
import win32file
import win32security

from btclone.domain.configuration import ConfigBackup, ConfigProtectionMode, Observation
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.owned_files import held_directory
from btclone.infrastructure.paths import (
    private_descriptor,
    require_private_filesystem,
    user_sid,
)

LIMIT = CONFIG_SIZE_LIMIT
ENCRYPTED_HEADER = b"RCLONE_ENCRYPT_V0:"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def target_path(path: Path) -> Path:
    """Resolve existing local links for inspection; never replace a link itself."""
    local_absolute(str(path))
    validate_components(path)
    try:
        target = local_absolute(str(path.resolve(strict=True)))
        if not target.is_file() or target.stat().st_nlink != 1:
            raise OperationError(Issue.CONFIG_ACCESS)
        return target
    except FileNotFoundError as exc:
        raise OperationError(Issue.CONFIG_MISSING) from exc
    except (OSError, RuntimeError) as exc:
        raise OperationError(Issue.CONFIG_ACCESS) from exc


def validate_components(path: Path) -> None:
    """Refuse Win32 devices, aliases and traversal before any create/open."""
    for part in path.parts[1:]:
        if (
            part in {".", ".."}
            or part.endswith((".", " "))
            or any(char in part for char in '<>"|?*')
            or re.fullmatch(
                r"(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", part
            )
        ):
            raise OperationError(Issue.CONFIG_SPECIAL)


def restricted(path: Path) -> bool:
    """Inspect permissions without altering an external file's owner or ACL."""
    try:
        sd = win32security.GetFileSecurity(
            str(path),
            win32security.OWNER_SECURITY_INFORMATION
            | win32security.DACL_SECURITY_INFORMATION,
        )
        if (
            win32security.ConvertSidToStringSid(sd.GetSecurityDescriptorOwner())
            != user_sid()
        ):
            return False
        acl = sd.GetSecurityDescriptorDacl()
        if acl is None or acl.GetAceCount() == 0:
            return False
        return all(
            acl.GetAce(i)[0][0] == win32security.ACCESS_ALLOWED_ACE_TYPE
            and win32security.ConvertSidToStringSid(acl.GetAce(i)[2])
            in {user_sid(), "S-1-5-18"}
            for i in range(acl.GetAceCount())
        )
    except pywintypes.error as exc:
        raise OperationError(Issue.CONFIG_ACCESS) from exc


@contextmanager
def opened(path: Path, *, write: bool = False) -> Generator[pywintypes.HANDLE]:
    """Hold ancestors and deny other writes/deletes throughout compare and I/O."""
    with held_directory(path.parent):
        try:
            handle = win32file.CreateFile(
                str(path),
                win32con.GENERIC_READ | (win32con.GENERIC_WRITE if write else 0),
                win32con.FILE_SHARE_READ,
                None,
                win32con.OPEN_EXISTING,
                0x00200000,
                None,
            )
            try:
                info = win32file.GetFileInformationByHandle(handle)
                if (
                    info[0]
                    & (
                        win32con.FILE_ATTRIBUTE_REPARSE_POINT
                        | win32con.FILE_ATTRIBUTE_DIRECTORY
                    )
                    or info[7] != 1
                ):
                    raise OperationError(Issue.CONFIG_ACCESS)
                yield handle
            finally:
                handle.Close()
        except pywintypes.error as exc:
            raise OperationError(Issue.CONFIG_ACCESS) from exc


def read_handle(handle: pywintypes.HANDLE, *, limit: int = LIMIT) -> bytes:
    size = win32file.GetFileSize(handle)
    if size > limit:
        raise OperationError(Issue.CONFIG_INVALID)
    win32file.SetFilePointer(handle, 0, win32con.FILE_BEGIN)
    return win32file.ReadFile(handle, size)[1] if size else b""


def read(path: Path) -> bytes:
    with opened(target_path(path)) as handle:
        return read_handle(handle)


def protection(data: bytes) -> ConfigProtectionMode:
    stripped = data.lstrip()
    if ENCRYPTED_HEADER in stripped[:160].splitlines():
        return ConfigProtectionMode.ENCRYPTED
    if b"RCLONE_ENCRYPT" in stripped[:256] or b"\x00" in data:
        raise OperationError(Issue.CONFIG_INVALID)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise OperationError(Issue.CONFIG_INVALID) from exc
    first = next(
        (
            line.strip()
            for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith(("#", ";"))
        ),
        "",
    )
    if first and not (first.startswith("[") and first.endswith("]")):
        raise OperationError(Issue.CONFIG_INVALID)
    return ConfigProtectionMode.PLAINTEXT


def observe(path: Path) -> Observation:
    target = target_path(path)
    with opened(target) as handle:
        data = read_handle(handle)
        info = win32file.GetFileInformationByHandle(handle)
        identity = ":".join(str(info[i]) for i in (4, 5, 6, 8, 9))
    writable = False
    try:
        with opened(target, write=True):
            writable = not bool(
                target.stat().st_file_attributes & win32con.FILE_ATTRIBUTE_READONLY
            )
    except OperationError:
        pass
    return Observation(
        str(path),
        str(target),
        digest(data),
        identity,
        protection(data),
        writable,
        restricted(target),
    )


def observe_backup(backup: ConfigBackup) -> Observation:
    """Verify the exact file, bytes, privacy and protection of a registered backup."""
    path = Path(backup.path)
    observation = observe(path)
    if (
        Path(observation.target) != path
        or observation.sha256 != backup.sha256
        or not observation.private
        or observation.protection != backup.binding.observation.protection
    ):
        raise OperationError(Issue.CONFIG_CONFLICT)
    return observation


def write_private(path: Path, data: bytes) -> None:
    """Exclusive creation with a restrictive ACL from the first byte."""
    if len(data) > LIMIT:
        raise OperationError(Issue.CONFIG_INVALID)
    local_absolute(str(path))
    validate_components(path)
    require_private_filesystem(path)
    with held_directory(path.parent):
        try:
            attributes = win32security.SECURITY_ATTRIBUTES()
            attributes.SECURITY_DESCRIPTOR = private_descriptor()
            handle = win32file.CreateFile(
                str(path),
                win32con.GENERIC_WRITE,
                0,
                attributes,
                win32con.CREATE_NEW,
                win32con.FILE_ATTRIBUTE_NORMAL,
                None,
            )
            try:
                win32file.WriteFile(handle, data)
                win32file.FlushFileBuffers(handle)
            finally:
                handle.Close()
            if not restricted(path):
                raise OperationError(Issue.CONFIG_ACCESS)
        except pywintypes.error as exc:
            raise OperationError(Issue.CONFIG_ACCESS) from exc


def commit_bytes(path: Path, expected: str, data: bytes) -> None:
    """Write the held original identity under exclusion, preserving ACL and links.

    This is deliberately not advertised as atomic to readers or across crashes.
    The caller persists recovery intent and a verified backup before entering.
    Share denial fails closed while another writer has the file open. Independent
    writers must remain stopped until validation/metadata commit finishes.
    """
    with opened(target_path(path), write=True) as handle:
        if digest(read_handle(handle)) != expected:
            raise OperationError(Issue.CONFIG_CONFLICT)
        win32file.SetFilePointer(handle, 0, win32con.FILE_BEGIN)
        win32file.WriteFile(handle, data)
        win32file.SetEndOfFile(handle)
        win32file.FlushFileBuffers(handle)
