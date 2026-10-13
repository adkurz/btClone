import os
import shutil
import threading
from pathlib import Path

import pytest
import win32con
import win32file
import win32security

from rclone_manager.domain.models import Issue, OperationError, State
from rclone_manager.infrastructure.dependencies import WindowsDependencies, fingerprint
from rclone_manager.infrastructure.paths import prepare_directory, verify_leaf
from rclone_manager.infrastructure.settings import SqliteSettings


def test_unsafe_existing_directory_is_not_repermissioned(tmp_path):
    before = win32security.GetFileSecurity(
        str(tmp_path), win32security.DACL_SECURITY_INFORMATION
    ).GetSecurityDescriptorDacl()
    with pytest.raises(OperationError):
        prepare_directory(tmp_path)
    after = win32security.GetFileSecurity(
        str(tmp_path), win32security.DACL_SECURITY_INFORMATION
    ).GetSecurityDescriptorDacl()
    assert [before.GetAce(i) for i in range(before.GetAceCount())] == [
        after.GetAce(i) for i in range(after.GetAceCount())
    ]


def test_hardlinked_state_is_rejected(workspace, tmp_path):
    prepare_directory(workspace)
    source = tmp_path / "other.sqlite3"
    source.write_bytes(b"untouched")
    os.link(source, workspace / "settings.sqlite3")
    with pytest.raises(OperationError):
        SqliteSettings(workspace)
    assert source.read_bytes() == b"untouched"


def test_state_paths_and_sidecars_fail_closed(workspace):
    with pytest.raises(OperationError):
        prepare_directory(Path("relative"))
    with pytest.raises(OperationError):
        prepare_directory(Path(r"\\host\share"))
    store = SqliteSettings(workspace)
    (workspace / "settings.sqlite3-journal").mkdir()
    with pytest.raises(OperationError):
        verify_leaf(store.path)


def test_locked_binary_is_not_started(external_rclone, tmp_path):
    # A file busy for writing cannot pass the held read-only launch boundary.
    copy = tmp_path / "rclone.exe"
    shutil.copy2(external_rclone, copy)
    held = win32file.CreateFile(
        str(copy), win32con.GENERIC_READ, 0, None, win32con.OPEN_EXISTING, 0, None
    )
    try:
        assessment = WindowsDependencies(threading.Event()).rclone(str(copy))
        assert assessment.state == State.INVALID
    finally:
        held.Close()


def test_fingerprint_change_is_rejected(tmp_path, monkeypatch):
    path = tmp_path / "program.exe"
    path.write_bytes(b"first")
    original = Path.stat
    observations = 0

    def stat(self, *args, **kwargs):
        nonlocal observations
        observations += 1
        if observations == 2:
            path.write_bytes(b"changed")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)
    with pytest.raises(OperationError) as error:
        fingerprint(path, threading.Event())
    assert error.value.issue == Issue.CHANGED
