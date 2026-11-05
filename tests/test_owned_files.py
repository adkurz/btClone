"""Held filesystem identities reject unsafe replacement and deletion."""

import ctypes
import os
import threading
from itertools import count
from types import SimpleNamespace

import pytest
import win32con
import win32file

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import owned_files
from btclone.infrastructure.owned_files import dispose_leaf, held_directory, held_file
from btclone.infrastructure.paths import prepare_directory


def test_held_handles_reject_replacement_hardlinks_and_nonempty_delete(
    workspace, monkeypatch
):
    prepare_directory(workspace)
    directory = workspace / "held-artifacts"
    directory.mkdir()
    target = directory / "artifact.bin"
    target.write_bytes(b"original")
    with held_file(target):
        with pytest.raises(OSError):
            target.write_bytes(b"replacement")
        with pytest.raises(OSError):
            target.rename(directory / "moved")
    alias = directory / "alias"
    os.link(target, alias)
    with pytest.raises(OperationError):
        dispose_leaf(target)
    with pytest.raises(OperationError), held_file(target):
        pass
    with held_directory(directory), pytest.raises(OSError):
        directory.rename(directory.with_name("replaced"))
    # Native deletion still sees a directory with a real foreign child.
    # Only the waiting clock is controlled, so no one-second sleep is needed.
    clock = count()
    monkeypatch.setattr(
        owned_files,
        "time",
        SimpleNamespace(monotonic=clock.__next__, sleep=lambda _: None),
    )
    with pytest.raises(OperationError):
        dispose_leaf(directory, directory=True)
    assert target.read_bytes() == alias.read_bytes() == b"original"


def test_empty_directory_cleanup_waits_for_delete_pending_owned_child(
    workspace, monkeypatch
):
    prepare_directory(workspace)
    directory = workspace / "snapshot"
    directory.mkdir()
    candidate = directory / "test.conf"
    candidate.write_bytes(b"disposable snapshot")
    reader = win32file.CreateFile(
        str(candidate), win32con.GENERIC_READ, 7, None, win32con.OPEN_EXISTING, 0, None
    )
    attempted = threading.Event()
    errors = []
    real_library = ctypes.WinDLL("kernel32", use_last_error=True)
    real_api = real_library.SetFileInformationByHandle
    real_api.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.wintypes.DWORD,
    ]
    real_api.restype = ctypes.wintypes.BOOL

    def mark_deleted(*args):
        result = real_api(*args)
        error = ctypes.get_last_error()
        if not result:
            errors.append(error)
            attempted.set()
        ctypes.set_last_error(error)
        return result

    def release_reader():
        try:
            attempted.wait(3)
        finally:
            reader.Close()

    # A reader sharing DELETE lets the file be marked for deletion while its
    # directory entry remains until the last reader releases the native handle.
    dispose_leaf(candidate)
    worker = threading.Thread(target=release_reader)
    worker.start()
    monkeypatch.setattr(
        owned_files.ctypes,
        "WinDLL",
        lambda *args, **kwargs: SimpleNamespace(
            SetFileInformationByHandle=mark_deleted
        ),
    )
    try:
        dispose_leaf(directory, directory=True)
        assert errors and errors[0] == 145  # ERROR_DIR_NOT_EMPTY.
        assert not directory.exists()
    finally:
        attempted.set()
        worker.join(3)
        assert not worker.is_alive()


@pytest.mark.parametrize("directory,error", [(False, 145), (True, 5), (True, 32)])
def test_cleanup_does_not_retry_other_native_failures(
    workspace, monkeypatch, directory, error
):
    prepare_directory(workspace)
    target = workspace / "owned"
    if directory:
        target.mkdir()
    else:
        target.write_bytes(b"preserve this file")

    def failed(*args):
        ctypes.set_last_error(error)
        return False

    monkeypatch.setattr(
        owned_files.ctypes,
        "WinDLL",
        lambda *args, **kwargs: SimpleNamespace(SetFileInformationByHandle=failed),
    )
    monkeypatch.setattr(
        owned_files.time,
        "sleep",
        lambda _: pytest.fail("This failure must not be retried"),
    )
    with pytest.raises(OperationError) as failure:
        dispose_leaf(target, directory=directory)
    assert failure.value.issue == Issue.CLEANUP
    assert failure.value.__cause__.winerror == error
    assert target.exists()
    if not directory:
        assert target.read_bytes() == b"preserve this file"
