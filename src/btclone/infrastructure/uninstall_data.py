"""Remove btClone-owned current-user data after explicit uninstall consent."""

import os
import re
import sqlite3
import stat
from collections.abc import Callable
from pathlib import Path

import pywintypes
import win32con

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.owned_files import dispose_leaf, held_directory
from btclone.infrastructure.paths import (
    prepare_private_directory,
    private_config_directory,
    state_directory,
)
from btclone.infrastructure.startup import WindowsLoginStartup
from btclone.infrastructure.uninstall_inventory import (
    configuration_inventory,
    mount_cache_inventory,
)
from btclone.infrastructure.user_data_access import user_data_access

_DATABASES = ("mounts.sqlite3", "configurations.sqlite3")
_STATE_DIRS = {
    "bisync",
    "bisync-previews",
    "config-backups",
    "config-runtime",
    "config-transactions",
    "config-work",
    "mount-cache",
    "mount-runtime",
    "remote-tests",
    "transfer-previews",
}
_STATE_FILES = re.compile(
    r"(?:activity\.jsonl(?:\.[12])?|"
    r"(?:settings|transfers|schedules)\.sqlite3(?:-wal|-shm|-journal)?|"
    r"settings-v[1-9][0-9]*-[0-9a-f]{32}\.sqlite3|"
    r"(?:configurations|transfers)-v1-[0-9a-f-]{36}\.sqlite3\.backup)",
    re.IGNORECASE,
)
_PRIVATE_FILE = re.compile(
    r"(?:rclone|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.conf", re.IGNORECASE
)


def _entry(path: Path) -> os.stat_result | None:
    try:
        result = path.lstat()
    except FileNotFoundError:
        return None
    if result.st_file_attributes & win32con.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OperationError(Issue.CLEANUP)
    return result


def _remove_tree(path: Path, protected: set[Path], *, directory: bool) -> bool:
    if path in protected:
        return False
    entry = _entry(path)
    if entry is None:
        return True
    if directory:
        with held_directory(path):
            empty = True
            for child in path.iterdir():
                entry = child.lstat()
                if not _remove_tree(
                    child, protected, directory=stat.S_ISDIR(entry.st_mode)
                ):
                    empty = False
        if not empty:
            return False
    dispose_leaf(path, directory=directory)
    return True


def _remove_selected(
    root: Path, select: Callable[[Path], bool], protected: set[Path]
) -> None:
    if _entry(root) is None:
        return
    with held_directory(root):
        for path in root.iterdir():
            if select(path):
                _remove_tree(
                    path, protected, directory=path.name.casefold() in _STATE_DIRS
                )


def _remove_empty_directory(path: Path) -> None:
    if _entry(path) is not None:
        with held_directory(path):
            if next(path.iterdir(), None) is not None:
                return
        dispose_leaf(path, directory=True)


def _remove_login(state: Path) -> None:
    registration = WindowsLoginStartup(state)
    if registration.enabled():
        registration.set_enabled(False)


def remove_user_data(state: Path, private: Path, *, namespace: str = "btClone") -> None:
    """Purge owned trees and vault references, retaining inventories until success."""
    with user_data_access(removing=True):
        _remove(state, private, namespace)


def _remove(state: Path, private: Path, namespace: str) -> None:
    protected: set[Path] = set()
    if _entry(state) is not None:
        protected, references = configuration_inventory(state, namespace)
        for cache in sorted(mount_cache_inventory(state)):
            if cache.is_relative_to(state / "mount-cache") or _entry(cache) is None:
                continue
            # A custom parent belongs to the user. Verify only the recorded
            # private profile leaf and leave its parent and siblings intact.
            with held_directory(cache):
                prepare_private_directory(cache)
            _remove_tree(cache, protected, directory=True)
        _remove_selected(
            state,
            lambda path: (
                path.name.casefold() in _STATE_DIRS
                or _STATE_FILES.fullmatch(path.name) is not None
            ),
            protected,
        )
    else:
        references = set()
    _remove_selected(
        private, lambda path: _PRIVATE_FILE.fullmatch(path.name) is not None, protected
    )
    _remove_login(state)
    for reference in sorted(references, key=lambda item: item.service):
        WindowsCredentialStore().delete(reference)
    if private != state:
        _remove_empty_directory(private)
    # If anything above failed, the uninstaller can retry with both inventories.
    if _entry(state) is not None:
        with held_directory(state):
            for database in _DATABASES:
                for suffix in ("-wal", "-shm", "-journal", ""):
                    _remove_tree(
                        state / (database + suffix), protected, directory=False
                    )
    if not any(path.is_relative_to(state) for path in protected):
        _remove_empty_directory(state)


def run() -> int:
    """Return a status for the native uninstaller without opening the GUI."""
    try:
        remove_user_data(state_directory(), private_config_directory())
    except (
        OperationError,
        OSError,
        pywintypes.error,
        sqlite3.Error,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
    ):
        return 1
    return 0
