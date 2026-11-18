"""Bounded, read-only inspection of local transfer trees; never follow links."""

import os
import sqlite3
import stat
import threading
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pywintypes
import win32file

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_paths import overlap
from btclone.infrastructure.config_files import validate_components
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.uninstall_inventory import iter_mount_cache_paths

MAX_ENTRIES = 250_000
MAX_PENDING = 4096
MAX_DEPTH = 256
SCAN_SECONDS = 30


def local_root(value: str, *, allow_drive_root: bool = False) -> Path:
    """Require the ordinary local namespace for direct and wrapped endpoints.

    Extended/device/UNC paths must not reach filesystem inspection or lexical
    containment checks: an extended path can name protected ordinary storage
    while comparing as disjoint. Reuse the existing local-drive/component policy
    without stripping prefixes or rewriting an externally owned configuration.
    A configured backing drive root may be joined to a subdirectory; effective
    transfer roots must always remain below that drive root.
    """
    try:
        path = local_absolute(value)
        validate_components(path)
        if (not allow_drive_root and path == Path(path.anchor)) or ".." in path.parts:
            raise OperationError(Issue.TRANSFER_INPUT)
        return path
    except (OperationError, ValueError, OSError, pywintypes.error) as exc:
        raise OperationError(Issue.TRANSFER_INPUT) from exc


def require_local_options(fields: dict[str, str]) -> None:
    """Refuse following/materializing links without rewriting backend settings."""
    for key in ("copy_links", "links"):
        # Go's false spellings, including the unset/default value. Unknown
        # spellings are not proof that link traversal is disabled.
        if fields.get(key, "") not in {"", "0", "f", "F", "FALSE", "false", "False"}:
            raise OperationError(Issue.TRANSFER_INPUT)


def protect_mount_caches(
    state: Path, roots: tuple[str, ...], cancel: threading.Event
) -> None:
    """Reject local endpoints that intersect a recorded VFS cache directory."""
    if not roots:
        return
    try:
        with closing(iter_mount_cache_paths(state)) as caches:
            for cache in caches:
                if cancel.is_set():
                    raise OperationError(Issue.CANCELLED)
                if any(overlap(root, str(cache)) for root in roots):
                    raise OperationError(Issue.TRANSFER_INPUT)
                # Resolve local aliases such as short names. An offline drive
                # cannot alias an accessible local endpoint in this check.
                if len(cache.drive) == 2 and win32file.GetDriveType(cache.anchor) in (
                    2,
                    3,
                ):
                    physical = str(cache.resolve())
                    if any(overlap(root, physical) for root in roots):
                        raise OperationError(Issue.TRANSFER_INPUT)
    except OperationError as exc:
        if exc.issue in {Issue.CANCELLED, Issue.TRANSFER_INPUT}:
            raise
        raise OperationError(Issue.STATE_STORAGE) from exc
    except (OSError, pywintypes.error, sqlite3.Error, ValueError) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def validate_trees(
    roots: tuple[str, ...],
    cancel: threading.Event | None = None,
    *,
    protected_config_dirs: tuple[Path, ...] = (),
) -> None:
    """Check all local roots under one work/time budget before a transfer launch.

    This rejects existing reparse points, including dangling links and excluded
    subtrees, and hardlinks to owned configuration storage without reading file
    data. Repeat under the executable lease before the final configuration check
    and Popen. Independent writers must remain stopped throughout the operation.
    """
    deadline, remaining = time.monotonic() + SCAN_SECONDS, MAX_ENTRIES

    def check() -> None:
        if cancel is not None and cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if time.monotonic() >= deadline:
            raise OperationError(Issue.TRANSFER_INPUT)

    hardlinks = _ConfigHardlinks(protected_config_dirs, check)
    try:
        for value in dict.fromkeys(roots):
            check()
            root = local_root(value)
            _validate_ancestors(root, check)
            try:
                info = root.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(info.st_mode):
                raise OperationError(Issue.TRANSFER_INPUT)
            pending = [(root, 0)]
            while pending:
                check()
                directory, depth = pending.pop()
                if directory.lstat().st_file_attributes & 0x400:
                    raise OperationError(Issue.TRANSFER_INPUT)
                with os.scandir(directory) as entries:
                    for entry in entries:
                        check()
                        remaining -= 1
                        if remaining < 0:
                            raise OperationError(Issue.TRANSFER_INPUT)
                        info = entry.stat(follow_symlinks=False)
                        if info.st_file_attributes & 0x400:
                            raise OperationError(Issue.TRANSFER_INPUT)
                        if stat.S_ISDIR(info.st_mode):
                            if depth >= MAX_DEPTH or len(pending) >= MAX_PENDING:
                                raise OperationError(Issue.TRANSFER_INPUT)
                            pending.append((Path(entry.path), depth + 1))
                        else:
                            hardlinks.check_file(entry.path)
        check()
    except (OSError, pywintypes.error, ValueError) as exc:
        # No child paths or OS exception strings cross the safe-error boundary.
        raise OperationError(Issue.TRANSFER_INPUT) from exc


def _config_paths_by_volume(
    directories: tuple[Path, ...], check: Callable[[], None]
) -> dict[int, list[Path]]:
    """Use physical, volume-relative paths to match Windows' hardlink names."""
    paths: dict[int, list[Path]] = {}
    for directory in directories:
        check()
        try:
            resolved = directory.resolve(strict=True)
            info = resolved.stat()
        except FileNotFoundError:
            continue
        mount = Path(win32file.GetVolumePathName(str(resolved)))
        paths.setdefault(info.st_dev, []).append(resolved.relative_to(mount))
    return paths


class _ConfigHardlinks:
    """Resolve owned configuration locations only if a hardlink is encountered."""

    def __init__(
        self, directories: tuple[Path, ...], check: Callable[[], None]
    ) -> None:
        self.directories = directories
        self.check = check
        self.by_volume: dict[int, list[Path]] | None = None

    def check_file(self, path: str) -> None:
        if not self.directories:
            return
        # Windows DirEntry.stat leaves the link count and volume ID at zero.
        info = os.lstat(path)
        if info.st_file_attributes & 0x400:
            raise OperationError(Issue.TRANSFER_INPUT)
        if info.st_nlink <= 1:
            return
        if self.by_volume is None:
            self.by_volume = _config_paths_by_volume(self.directories, self.check)
        directories = self.by_volume.get(info.st_dev)
        if not directories:
            return
        self.check()
        for name in win32file.FindFileNames(path):
            self.check()
            relative = Path(name).relative_to("\\")
            if any(relative.is_relative_to(directory) for directory in directories):
                raise OperationError(Issue.TRANSFER_INPUT)


def _validate_ancestors(root: Path, check: Callable[[], None]) -> None:
    """Missing destinations remain allowed; dangling reparse ancestors never do."""
    # Missing destinations/backups are allowed, but not beneath a
    # dangling or newly introduced reparse ancestor.
    for ancestor in (*reversed(root.parents), root):
        check()
        try:
            info = ancestor.lstat()
        except FileNotFoundError:
            continue
        if info.st_file_attributes & 0x400:
            raise OperationError(Issue.TRANSFER_INPUT)
