"""Remove btClone-owned current-user data after explicit uninstall consent."""

import re
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pywintypes

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import target_path
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.owned_files import (
    dispose_leaf,
    held_directory,
    owned_entry,
    remove_owned_tree,
)
from btclone.infrastructure.paths import (
    private_config_directory,
    state_directory,
)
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


def _remove_selected(
    root: Path, select: Callable[[Path], bool], protected: set[Path]
) -> None:
    if owned_entry(root) is None:
        return
    with held_directory(root):
        for path in root.iterdir():
            if select(path):
                remove_owned_tree(
                    path, protected, directory=path.name.casefold() in _STATE_DIRS
                )


def _remove_empty_directory(path: Path) -> None:
    if owned_entry(path) is not None:
        with held_directory(path):
            if next(path.iterdir(), None) is not None:
                return
        dispose_leaf(path, directory=True)


def remove_user_data(state: Path, private: Path, *, namespace: str = "btClone") -> None:
    """Purge owned trees and vault references, retaining inventories until success."""
    with user_data_access(removing=True):
        _remove(state, private, namespace)


def _configuration_purge_paths(
    configured: set[tuple[Path, Path]], state: Path, private: Path
) -> tuple[set[Path], set[Path]]:
    """Delete registered files inside AppData and protect paths outside it."""

    def in_appdata(path: Path) -> bool:
        return path.is_relative_to(state) or path.is_relative_to(private)

    protected = {path for pair in configured for path in pair}
    removable = set()
    for path, observed in configured:
        if not (in_appdata(path) or in_appdata(observed)):
            continue
        try:
            target = target_path(path)
        except OperationError as exc:
            if exc.issue != Issue.CONFIG_MISSING:
                raise
            continue
        protected.add(target)
        if in_appdata(target):
            removable.add(target)
    return removable, protected - removable


def _remove(state: Path, private: Path, namespace: str) -> None:
    protected: set[Path] = set()
    if owned_entry(state) is not None:
        configured, references = configuration_inventory(state, namespace)
        removable, protected = _configuration_purge_paths(configured, state, private)
        for path in sorted(removable):
            remove_owned_tree(path, protected, directory=False)
        for cache in sorted(mount_cache_inventory(state)):
            if cache.is_relative_to(state / "mount-cache"):
                continue
            # A custom parent belongs to the user. Verify only the recorded
            # private profile leaf and leave its parent and siblings intact.
            remove_owned_tree(cache, protected, directory=True, private=True)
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
    for reference in sorted(references, key=lambda item: item.service):
        WindowsCredentialStore().delete(reference)
    if private != state:
        _remove_empty_directory(private)
    # If anything above failed, the uninstaller can retry with both inventories.
    if owned_entry(state) is not None:
        with held_directory(state):
            for database in _DATABASES:
                for suffix in ("-wal", "-shm", "-journal", ""):
                    remove_owned_tree(
                        state / (database + suffix), protected, directory=False
                    )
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
