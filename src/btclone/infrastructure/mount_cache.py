"""Non-mutating cache-handle checks on the mount worker."""

import json
import os
import stat
import time
from pathlib import Path
from threading import Event

import pywintypes
import win32api
import win32con
import win32file

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.owned_files import held_directory, held_file, owned_entry


def stopped_cache_is_clean(paths: tuple[str, str], *, deadline: float) -> bool:
    """Verify rclone cache entries after the owned process has exited.

    Every payload needs metadata, and every metadata entry must explicitly mark
    the item clean. Rclone uses Dirty in vfsMeta to resume writes and discards
    orphaned metadata on reload. The scan is read-only and uses the stop deadline.
    """
    data, metadata = map(Path, paths)
    try:
        with held_directory(data), held_directory(metadata):
            return _scan_cache_tree(data, metadata, deadline, metadata=False) and (
                _scan_cache_tree(metadata, data, deadline, metadata=True)
            )
    except OSError, OperationError, ValueError, RecursionError:
        return False


def _scan_cache_tree(
    root: Path, counterpart: Path, deadline: float, *, metadata: bool
) -> bool:
    def raise_error(error: OSError) -> None:
        raise error

    for directory, subdirs, files in root.walk(on_error=raise_error):
        if time.monotonic() >= deadline:
            return False
        for name in subdirs:
            child = owned_entry(directory / name)
            if child is None or not stat.S_ISDIR(child.st_mode):
                return False
        for name in files:
            if time.monotonic() >= deadline:
                return False
            path = directory / name
            entry = owned_entry(path)
            peer = owned_entry(counterpart / path.relative_to(root))
            if entry is None or not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
                return False
            if peer is None:
                if not metadata:
                    return False
            elif not stat.S_ISREG(peer.st_mode) or peer.st_nlink != 1:
                return False
            if metadata:
                with held_file(path), path.open("rb") as stream:
                    value: object = json.load(stream)
                if not isinstance(value, dict) or value.get("Dirty") is not False:
                    return False
    return time.monotonic() < deadline


def cache_open_files(
    root: Path,
    *,
    cancel: Event | None = None,
    entry_budget: int | None = None,
    metadata: Path | None = None,
) -> bool | None:
    """Return True for an open handle, False for a clear scan or None if uncertain.

    Windows can defer VFS close after an application's close; an empty upload
    queue does not detect such a cache handle. The probe does not read cache
    content or change ACLs.
    The scan streams one directory at a time per tree level and checks for
    cancellation between entries, raising CANCELLED on request. Only periodic
    observations supply an entry budget. Live checks skip the verified rclone
    metadata directory to avoid denying rclone's own metadata writes. Periodic
    checks of a live mount detect writers and permit concurrent reads/deletion.
    Retained-run resume checks the cache with exclusive probes.
    """
    directories = []
    try:
        attributes = win32api.GetFileAttributes(str(root))
        if (
            attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT
            or not attributes & win32con.FILE_ATTRIBUTE_DIRECTORY
        ):
            return None
        directories.append(os.scandir(root))
        while directories:
            if cancel is not None and cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            entry = next(directories[-1], None)
            if entry is None:
                directories.pop().close()
                continue
            if entry_budget is not None:
                if entry_budget <= 0:
                    return None
                entry_budget -= 1
            attributes = win32api.GetFileAttributes(entry.path)
            if attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT:
                return None
            if attributes & win32con.FILE_ATTRIBUTE_DIRECTORY:
                if metadata is not None and Path(entry.path) == metadata:
                    continue
                directories.append(os.scandir(entry.path))
            else:
                result = _file_open(
                    entry.path,
                    allow_readers=metadata is not None and entry_budget is not None,
                )
                if result is not False:
                    return result
        return False
    except OSError, pywintypes.error:
        return None
    finally:
        for directory in reversed(directories):
            directory.close()


def _file_open(path: str, *, allow_readers: bool) -> bool | None:
    try:
        handle = win32file.CreateFile(
            path,
            win32con.GENERIC_READ,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_DELETE
            if allow_readers
            else 0,
            None,
            win32con.OPEN_EXISTING,
            0x00200000,
            None,
        )
    except pywintypes.error as exc:
        if exc.winerror in {32, 33}:
            return True
        # A cache file may have been evicted since enumeration.
        return False if exc.winerror == 2 else None
    try:
        if win32file.GetFileInformationByHandle(handle)[0] & (
            win32con.FILE_ATTRIBUTE_REPARSE_POINT | win32con.FILE_ATTRIBUTE_DIRECTORY
        ):
            return None
        return False
    finally:
        handle.Close()
