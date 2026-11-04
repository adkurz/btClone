"""Storage prechecks reject links without inspecting or changing their targets."""

import os
import sqlite3
import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import win32con
from legacy_installation_helpers import create_legacy_journal
from transfer_link_helpers import junction

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.activity import activity_logger, history
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.installation_store import InstallationStore
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.paths import prepare_directory, verify_leaf
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.transfer_store import TransferStore

SUFFIXES = ("", "-wal", "-shm", "-journal")
STORES = (
    SqliteSettings,
    ConfigRepository,
    InstallationStore,
    MountStore,
    TransferStore,
)


def assert_rejected(operation):
    with pytest.raises(OperationError) as failure:
        operation()
    assert failure.value.issue == Issue.STATE_STORAGE


def test_regular_and_absent_leaves_preserve_bytes_and_identity(workspace):
    prepare_directory(workspace)
    path = workspace / "state.sqlite3"
    verify_leaf(path)
    for suffix in SUFFIXES:
        leaf = Path(str(path) + suffix)
        leaf.write_bytes(b"disposable storage payload")
    before = {
        leaf: (leaf.read_bytes(), leaf.stat().st_ino) for leaf in workspace.iterdir()
    }
    verify_leaf(path)
    assert before == {
        leaf: (leaf.read_bytes(), leaf.stat().st_ino) for leaf in workspace.iterdir()
    }


@pytest.mark.parametrize("suffix", SUFFIXES)
def test_hardlinked_leaves_preserve_both_names(workspace, suffix):
    prepare_directory(workspace)
    original = workspace / "original"
    original.write_bytes(b"untouched hardlink target")
    path = workspace / "state.sqlite3"
    leaf = Path(str(path) + suffix)
    os.link(original, leaf)
    assert_rejected(lambda: verify_leaf(path))
    assert original.read_bytes() == leaf.read_bytes() == b"untouched hardlink target"
    assert original.stat().st_nlink == 2


@pytest.mark.parametrize("suffix", SUFFIXES)
def test_reparse_file_metadata_never_uses_following_queries(
    workspace, monkeypatch, suffix
):
    path = workspace / "state.sqlite3"
    leaf = Path(str(path) + suffix)

    def inspect(candidate):
        if candidate != leaf:
            raise FileNotFoundError
        # Reparse files need not have symlink mode (for example placeholders).
        return SimpleNamespace(
            st_mode=stat.S_IFREG,
            st_file_attributes=win32con.FILE_ATTRIBUTE_REPARSE_POINT,
            st_nlink=1,
        )

    monkeypatch.setattr(Path, "lstat", inspect)
    following = MagicMock(side_effect=AssertionError("Link target must not be queried"))
    for method in ("exists", "is_file", "stat"):
        monkeypatch.setattr(Path, method, following)
    assert_rejected(lambda: verify_leaf(path))
    following.assert_not_called()


@pytest.mark.parametrize("suffix", SUFFIXES)
@pytest.mark.parametrize("error", [PermissionError, NotADirectoryError, OSError])
def test_metadata_failure_is_not_absence(workspace, monkeypatch, suffix, error):
    prepare_directory(workspace)
    path = workspace / "state.sqlite3"
    path.write_bytes(b"preserved storage")
    leaf = Path(str(path) + suffix)
    original = Path.lstat
    cause = error("private-metadata-error-canary")

    def inspect(candidate):
        if candidate == leaf:
            raise cause
        return original(candidate)

    monkeypatch.setattr(Path, "lstat", inspect)
    with pytest.raises(OperationError) as failure:
        verify_leaf(path)
    assert failure.value.issue == Issue.STATE_STORAGE
    assert failure.value.__cause__ is cause
    assert "canary" not in str(failure.value)
    assert path.read_bytes() == b"preserved storage"


@pytest.mark.parametrize("store_type", STORES, ids=lambda cls: cls.__name__)
@pytest.mark.parametrize("suffix", SUFFIXES)
@pytest.mark.parametrize("dangling", [False, True])
def test_all_stores_refuse_junction_leaves_before_sqlite_open(
    workspace, monkeypatch, store_type, suffix, dangling
):
    if store_type is InstallationStore:
        create_legacy_journal(workspace)
    store = store_type(workspace)
    before = store.path.read_bytes()
    leaf = Path(str(store.path) + suffix)
    if not suffix:
        leaf.unlink()  # This test owns the disposable database.
    target = workspace / "outside"
    target.mkdir()
    marker = target / "preserved"
    if not dangling:
        marker.write_bytes(before)
    connect = MagicMock(
        side_effect=AssertionError("SQLite must not open unsafe storage")
    )
    with junction(leaf, target):
        if dangling:
            target.rmdir()
        monkeypatch.setattr(sqlite3, "connect", connect)
        assert_rejected(lambda: store_type(workspace))
        connect.assert_not_called()
        if dangling:
            assert not target.exists()
        else:
            assert marker.read_bytes() == before
            assert tuple(target.iterdir()) == (marker,)
        if suffix:
            assert store.path.read_bytes() == before


@pytest.mark.parametrize(
    "name", ["activity.jsonl", "activity.jsonl.1", "activity.jsonl.2"]
)
@pytest.mark.parametrize("dangling", [False, True])
def test_activity_rejects_linked_current_and_rotated_logs(workspace, name, dangling):
    prepare_directory(workspace)
    target = workspace / "outside"
    target.mkdir()
    with junction(workspace / name, target):
        if dangling:
            target.rmdir()
        assert_rejected(lambda: activity_logger(workspace))
        assert_rejected(lambda: history(workspace))
        if dangling:
            assert not target.exists()
        else:
            assert not tuple(target.iterdir())


@pytest.mark.integration
@pytest.mark.parametrize("suffix", SUFFIXES)
@pytest.mark.parametrize("dangling", [False, True])
def test_real_file_symlinks_are_rejected_even_when_dangling(
    workspace, suffix, dangling
):
    prepare_directory(workspace)
    path = workspace / "state.sqlite3"
    leaf = Path(str(path) + suffix)
    target = workspace / "outside"
    if not dangling:
        target.write_bytes(b"untouched symlink target")
    try:
        leaf.symlink_to(target)
    except OSError as exc:
        if exc.winerror != 1314:
            raise
        pytest.skip("Native file symlink creation unavailable: Windows error 1314")
    try:
        assert leaf.is_symlink()
        assert_rejected(lambda: verify_leaf(path))
        assert leaf.is_symlink()
        if dangling:
            assert not target.exists()
        else:
            assert target.read_bytes() == b"untouched symlink target"
    finally:
        leaf.unlink()
