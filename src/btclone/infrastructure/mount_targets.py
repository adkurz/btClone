"""Native target checks and same-user resource reservations, with no elevation."""

import ctypes
import hashlib
import re
from collections.abc import Generator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from uuid import uuid4

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32security

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.infrastructure.config_files import validate_components
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.owned_files import dispose_leaf, held_directory
from btclone.infrastructure.paths import private_descriptor, user_sid


def folder_mounts_blocked() -> bool:
    """Read RedirectionGuard without changing the process or Windows policy.

    Enforced protection rejects junctions created by unelevated processes,
    including folder mountpoints. Audit mode still permits traversal.
    """
    api = ctypes.WinDLL("kernel32", use_last_error=True).GetProcessMitigationPolicy
    api.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
    api.restype = wintypes.BOOL
    flags = wintypes.DWORD()
    if not api(wintypes.HANDLE(-1), 16, ctypes.byref(flags), ctypes.sizeof(flags)):
        raise OperationError(Issue.MOUNT_START) from ctypes.WinError(
            ctypes.get_last_error()
        )
    return bool(flags.value & 1)  # ProcessRedirectionTrustPolicy / Enforce.


def unelevated() -> None:
    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
    )
    try:
        if win32security.GetTokenInformation(token, 20):  # TokenElevation.
            raise OperationError(Issue.MOUNT_SESSION)
    finally:
        token.Close()


def _drive_free(target: str, logical_drives: int) -> None:
    if logical_drives & (1 << (ord(target[0]) - ord("A"))):
        raise OperationError(Issue.MOUNT_BUSY)
    try:
        win32file.QueryDosDevice(target)
    except pywintypes.error as exc:
        if exc.winerror != 2:
            raise OperationError(Issue.MOUNT_BUSY) from exc
    else:
        raise OperationError(Issue.MOUNT_BUSY)


def free_drive_letters() -> tuple[str, ...]:
    """Snapshot usable D:–Z: targets without reserving or accessing a volume.

    DOS mappings also exclude disconnected network drives and SUBST targets.
    Unknown device-query results are treated as occupied, as at mount preflight.
    """
    try:
        logical_drives = win32api.GetLogicalDrives()
    except pywintypes.error as exc:
        raise OperationError(Issue.MOUNT_BUSY) from exc
    free: list[str] = []
    for letter in range(ord("D"), ord("Z") + 1):
        target = f"{chr(letter)}:"
        try:
            _drive_free(target, logical_drives)
        except OperationError:
            continue
        free.append(target)
    return tuple(free)


def target_free(target: str) -> None:
    if re.fullmatch(r"[D-Z]:", target):
        _drive_free(target, win32api.GetLogicalDrives())
        return
    path = local_absolute(target)
    validate_components(path)
    if path.exists() or path.is_symlink() or not path.parent.is_dir():
        raise OperationError(Issue.MOUNT_BUSY)
    for parent in (path.parent, *path.parent.parents):
        if (
            win32api.GetFileAttributes(str(parent))
            & win32con.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise OperationError(Issue.MOUNT_INPUT)
    if win32api.GetVolumeInformation(path.anchor)[4] != "NTFS":
        raise OperationError(Issue.MOUNT_INPUT)


@contextmanager
def reserve(profile: MountProfile) -> Generator[str]:
    """Semaphores also work when a worker is replaced; never reserve by PID/name."""
    candidates = (
        tuple(f"{chr(i)}:" for i in range(ord("Z"), ord("D") - 1, -1))
        if profile.target == "auto"
        else (profile.target,)
    )
    for target in candidates:
        if len(target) != 2:
            local_absolute(target)
            validate_components(Path(target))
        attributes = win32security.SECURITY_ATTRIBUTES()
        attributes.SECURITY_DESCRIPTOR = private_descriptor()
        canonical = (
            str(Path(target).resolve(strict=False)) if len(target) != 2 else target
        )
        key = hashlib.sha256(canonical.casefold().encode()).hexdigest()
        semaphore = win32event.CreateSemaphore(
            attributes, 1, 1, f"Local\\btClone-mount-{user_sid()}-{key}"
        )
        owned = win32event.WaitForSingleObject(semaphore, 0) == win32event.WAIT_OBJECT_0
        if not owned:
            semaphore.Close()
            continue
        try:
            try:
                target_free(target)
            except OperationError:
                if profile.target == "auto":
                    continue
                raise
            if len(target) == 2:
                yield target
            else:
                if folder_mounts_blocked():
                    raise OperationError(Issue.MOUNT_REDIRECTION)
                with held_directory(Path(target).parent):
                    target_free(target)
                    # Prove directory creation/deletion permission before rclone
                    # tries to create its junction; never touch the chosen leaf.
                    probe = Path(target).parent / (".btClone-preflight-" + str(uuid4()))
                    try:
                        win32file.CreateDirectory(str(probe), attributes)
                    except pywintypes.error as exc:
                        raise OperationError(Issue.MOUNT_INPUT) from exc
                    dispose_leaf(probe, directory=True)
                    yield target
            return
        finally:
            win32event.ReleaseSemaphore(semaphore, 1)
            semaphore.Close()
    raise OperationError(Issue.MOUNT_BUSY)


@contextmanager
def reserve_cache(cache: Path) -> Generator[None]:
    """Copied profiles in another manager must never share a live cache tree."""
    key = hashlib.sha256(
        str(cache.resolve(strict=True)).casefold().encode()
    ).hexdigest()
    attributes = win32security.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = private_descriptor()
    handle = win32event.CreateSemaphore(
        attributes, 1, 1, f"Local\\btClone-cache-{user_sid()}-{key}"
    )
    owned = win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_OBJECT_0
    try:
        if not owned:
            raise OperationError(Issue.MOUNT_BUSY)
        with held_directory(cache):
            yield
    finally:
        if owned:
            win32event.ReleaseSemaphore(handle, 1)
        handle.Close()


def ready(target: str, label: str) -> bool:
    """A unique volume label ties the observed filesystem to the owned launch."""
    try:
        info = win32api.GetVolumeInformation(target.rstrip("\\") + "\\")
        if info[0] == label:
            return True
        # WinFsp network drives have an empty volume label. Their DOS device
        # includes the unique share name supplied through --volname instead.
        return bool(
            len(target) == 2
            and info[4] == "FUSE-rclone"
            and re.fullmatch(
                r"\\Device\\Volume\{[0-9a-fA-F-]{36}\}\\server\\" + re.escape(label),
                win32file.QueryDosDevice(target).rstrip("\0"),
            )
        )
    except pywintypes.error:
        return False
