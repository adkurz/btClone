"""Held Windows directory/file identities for private installation artifacts."""

import ctypes
import hashlib
import os
import stat
import time
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from ctypes import wintypes
from pathlib import Path

import pywintypes
import win32con
import win32file

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.paths import prepare_private_directory


@contextmanager
def held_directory(directory: Path) -> Generator[pywintypes.HANDLE]:
    """Deny ancestor replacement/deletion for the entire filesystem operation."""
    local_absolute(str(directory))
    with ExitStack() as handles:
        try:
            for path in (*reversed(directory.parents), directory):
                handle = win32file.CreateFile(
                    str(path),
                    # FILE_LIST_DIRECTORY makes share denial apply to rename;
                    # attribute-only directory handles do not protect identity.
                    0x81,  # FILE_LIST_DIRECTORY | FILE_READ_ATTRIBUTES
                    win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,
                    None,
                    win32con.OPEN_EXISTING,
                    win32con.FILE_FLAG_BACKUP_SEMANTICS
                    | 0x00200000,  # FILE_FLAG_OPEN_REPARSE_POINT
                    None,
                )
                handles.callback(handle.Close)
                attributes = win32file.GetFileInformationByHandle(handle)[0]
                if (
                    attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT
                    or not attributes & win32con.FILE_ATTRIBUTE_DIRECTORY
                ):
                    raise OperationError(Issue.DESTINATION)
            yield handle
        except (OSError, pywintypes.error) as exc:
            raise OperationError(Issue.DESTINATION) from exc


@contextmanager
def held_file(path: Path) -> Generator[None]:
    """Prevent mutation/replacement between hash/trust checks and launch."""
    with held_directory(path.parent):
        try:
            handle = win32file.CreateFile(
                str(path),
                win32con.GENERIC_READ,
                win32con.FILE_SHARE_READ,
                None,
                win32con.OPEN_EXISTING,
                0x00200000,
                None,
            )
            try:
                attributes = win32file.GetFileInformationByHandle(handle)[0]
                if (
                    attributes
                    & (
                        win32con.FILE_ATTRIBUTE_REPARSE_POINT
                        | win32con.FILE_ATTRIBUTE_DIRECTORY
                    )
                    or path.stat().st_nlink != 1
                ):
                    raise OperationError(Issue.DESTINATION)
                yield
            finally:
                handle.Close()
        except pywintypes.error as exc:
            raise OperationError(Issue.DESTINATION) from exc


def dispose_leaf(
    path: Path,
    *,
    directory: bool = False,
    expected_sha256: str | None = None,
    expected_file_info: str | None = None,
    expected_directory_id: tuple[int, int, int] | None = None,
) -> None:
    """Delete only the opened leaf, retaining ancestor/target handles throughout.

    No recursive deletion and no path-based deletion after validation. Directory
    deletion succeeds only when empty; unknown children are preserved.
    """
    with held_directory(path.parent):
        try:
            handle = win32file.CreateFile(
                str(path),
                win32con.DELETE
                | 0x80
                | (win32con.GENERIC_READ if expected_sha256 else 0),
                win32con.FILE_SHARE_READ
                | (0 if expected_sha256 else win32con.FILE_SHARE_WRITE),
                None,
                win32con.OPEN_EXISTING,
                win32con.FILE_FLAG_BACKUP_SEMANTICS | 0x00200000,
                None,
            )
            try:
                info = win32file.GetFileInformationByHandle(handle)
                attributes = info[0]
                is_directory = bool(attributes & win32con.FILE_ATTRIBUTE_DIRECTORY)
                if (
                    attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT
                    or is_directory != directory
                ):
                    raise OperationError(Issue.CLEANUP)
                if not directory and os.stat(path).st_nlink != 1:
                    raise OperationError(Issue.CLEANUP)
                if (
                    expected_directory_id is not None
                    and (info[4], info[8], info[9]) != expected_directory_id
                ):
                    raise OperationError(Issue.CLEANUP)
                if (
                    expected_file_info is not None
                    and repr(tuple(info[i] for i in (0, 1, 3, 4, 5, 6, 7, 8, 9)))
                    != expected_file_info
                ):
                    raise OperationError(Issue.CONFIG_CONFLICT)
                if expected_sha256:
                    size = win32file.GetFileSize(handle)
                    if directory or size > CONFIG_SIZE_LIMIT:
                        raise OperationError(Issue.CLEANUP)
                    data = win32file.ReadFile(handle, size)[1] if size else b""
                    if hashlib.sha256(data).hexdigest() != expected_sha256:
                        raise OperationError(Issue.CONFIG_CONFLICT)
                _mark_deleted(int(handle), directory=directory)
            finally:
                handle.Close()
        except pywintypes.error as exc:
            raise OperationError(Issue.CLEANUP) from exc


def owned_entry(path: Path) -> os.stat_result | None:
    """Inspect a tree entry without following a reparse point."""
    try:
        result = path.lstat()
    except FileNotFoundError:
        return None
    if result.st_file_attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OperationError(Issue.CLEANUP)
    return result


def remove_owned_tree(
    path: Path, protected: set[Path], *, directory: bool, private: bool = False
) -> bool:
    """Remove an owned tree by handle, preserving protected paths and links."""
    if path in protected:
        return False
    if owned_entry(path) is None:
        return True
    if not directory:
        dispose_leaf(path)
        return True
    with held_directory(path) as handle:
        if private:
            # Validate existing permissions while the tree root is pinned.
            prepare_private_directory(path)
        empty = True
        for child in path.iterdir():
            if not remove_owned_tree(
                child, protected, directory=stat.S_ISDIR(child.lstat().st_mode)
            ):
                empty = False
        info = win32file.GetFileInformationByHandle(handle)
    if empty:
        dispose_leaf(
            path, directory=True, expected_directory_id=(info[4], info[8], info[9])
        )
    return empty


def _mark_deleted(handle: int, *, directory: bool) -> None:
    """Unlink a verified file without waiting for delete-sharing readers.

    Legacy disposition retains the name until *all* readers close, even after
    our delete handle closes. POSIX disposition removes it on our handle close;
    existing readers keep their streams, so a slow scanner cannot strand the
    parent directory. Unsupported filesystems retain the bounded legacy path.
    Neither path bypasses sharing, identity checks or nonempty-directory guards.
    """
    api = ctypes.WinDLL("kernel32", use_last_error=True).SetFileInformationByHandle
    api.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    api.restype = wintypes.BOOL
    if not directory:
        # DELETE | POSIX_SEMANTICS; preserve read-only policy.
        flags = wintypes.DWORD(3)
        if api(handle, 21, ctypes.byref(flags), ctypes.sizeof(flags)):
            return
        error = ctypes.get_last_error()
        # INVALID_FUNCTION, NOT_SUPPORTED, INVALID_PARAMETER only.
        if error not in {1, 50, 87}:
            raise OperationError(Issue.CLEANUP) from pywintypes.error(
                error, "SetFileInformationByHandle", "Native deletion failed"
            )
    disposition = wintypes.BOOL(True)
    deadline: float | None = None
    while not api(handle, 4, ctypes.byref(disposition), ctypes.sizeof(disposition)):
        error = ctypes.get_last_error()
        if directory and error == 145:
            now = time.monotonic()
            if deadline is None:
                deadline = now + 1
            if now < deadline:
                time.sleep(0.02)
                continue
        raise OperationError(Issue.CLEANUP) from pywintypes.error(
            error, "SetFileInformationByHandle", "Native deletion failed"
        )
