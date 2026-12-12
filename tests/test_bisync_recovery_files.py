"""Cancellable Bisync preview preparation preserves retained evidence."""

import os
import threading
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_bisync import bisync
from test_transfer_failures import service_for
from test_transfers import run

from btclone.application.transfer_safety import PreparedTransfer
from btclone.domain.bisync import BisyncOptions
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState
from btclone.infrastructure import transfer_process
from btclone.infrastructure.bisync_runtime import (
    baseline,
    recovery_copies,
    work_directory,
)
from btclone.infrastructure.config_files import restricted
from btclone.infrastructure.paths import prepare_directory


def state(workspace):
    prepare_directory(workspace)
    preview = run(profile=bisync(bisync=BisyncOptions(recover=True)))
    directory = work_directory(workspace, preview, "one", "two")
    return preview, directory


@pytest.mark.parametrize(
    ("options", "hash_open"),
    [
        (BisyncOptions(), 1),
        (BisyncOptions(recover=True), 3),
        (BisyncOptions(check_sync="only"), 3),
    ],
    ids=["initial", "recovery-recheck", "check-only-recheck"],
)
def test_cancel_hash_between_reads_before_launch(
    workspace, monkeypatch, options, hash_open
):
    service = service_for(workspace, monkeypatch)
    profile = bisync(bisync=options)
    source, destination = profile.source.path, profile.destination.path
    prepared = PreparedTransfer(
        SimpleNamespace(
            state_directory=str(workspace),
            binding=SimpleNamespace(path=str(workspace / "rclone.conf")),
            rclone_version="",
        ),
        source,
        destination,
        "",
    )
    directory = work_directory(workspace, run(profile=profile), source, destination)
    listing = directory / "pair.path1.lst-old"
    content = b"listing evidence" * 20000
    listing.write_bytes(content)
    original_open = Path.open
    listing_opens = 0

    @contextmanager
    def executable(*args):
        yield workspace / "rclone.exe"

    def open_listing(path, *args, **kwargs):
        nonlocal listing_opens
        stream = original_open(path, *args, **kwargs)
        if path == listing:
            listing_opens += 1
            # The rechecks read the retained file after an initial hash and copy.
            if listing_opens == hash_open:
                read = stream.read

                def cancel_after_read(size):
                    assert not service.cancel.is_set(), (
                        "Read another chunk after cancellation"
                    )
                    chunk = read(size)
                    assert 0 < len(chunk) < len(content)
                    service.cancel.set()
                    return chunk

                stream.read = cancel_after_read
        return stream

    monkeypatch.setattr("btclone.application.transfers.prepare", lambda *a: prepared)
    monkeypatch.setattr(transfer_process, "verified_executable", executable)
    launch = MagicMock(side_effect=AssertionError("Cancelled preview started rclone"))
    monkeypatch.setattr(transfer_process.subprocess, "Popen", launch)
    with monkeypatch.context() as reads:
        reads.setattr(Path, "open", open_listing)
        with pytest.raises(OperationError, match=Issue.CANCELLED):
            service.preview(profile)
    launch.assert_not_called()
    (cancelled,) = service.history()
    assert (
        cancelled.state == TransferState.CANCELLED
        and cancelled.issue == Issue.CANCELLED
    )
    assert not service.active() and service.review is None
    assert listing.read_bytes() == content
    assert not list((workspace / "bisync-previews").glob("*"))


def test_only_backup_pair_is_mirrored_without_changing_retained_state(workspace):
    _, directory = state(workspace)
    content = b"listing data" * 20000
    for name in (
        "pair.path1.lst-old",
        "pair.path2.lst-old",
        "pair.path1.lst",
        "pair.path2.lst-err",
    ):
        (directory / name).write_bytes(content)
    before = baseline(directory)
    recovery_copies(directory, None)
    assert baseline(directory) == before
    assert {p.name for p in directory.glob("*.lst-dry*")} == {
        "pair.path1.lst-dry-old",
        "pair.path2.lst-dry-old",
    }
    for copied in directory.glob("*.lst-dry-old"):
        assert copied.read_bytes() == content and restricted(copied)
    with pytest.raises(OperationError):
        recovery_copies(directory, None)
    assert baseline(directory) == before


@pytest.mark.parametrize("before_first_chunk", [True, False])
def test_cancelled_copy_cannot_change_backups_or_survive_next_preview(
    workspace, monkeypatch, before_first_chunk
):
    preview, directory = state(workspace)
    source = directory / "pair.path1.lst-old"
    content = b"x" * 200000
    source.write_bytes(content)
    retained = baseline(directory)
    cancel = threading.Event()
    decisions = iter([True] if before_first_chunk else [False, True])
    monkeypatch.setattr(cancel, "is_set", lambda: next(decisions))
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        recovery_copies(directory, cancel)
    assert baseline(directory) == retained
    assert (directory / "pair.path1.lst-dry-old").stat().st_size == (
        0 if before_first_chunk else 65536
    )
    assert work_directory(workspace, preview, "one", "two") == directory
    assert not list(directory.glob("*.lst-dry*"))
    recovery_copies(directory, None)
    assert (directory / "pair.path1.lst-dry-old").read_bytes() == content


def test_locked_state_is_neither_retired_nor_mirrored(workspace):
    preview, directory = state(workspace)
    for name in ("pair.lck", "pair.path1.lst-old", "pair.path1.lst-dry-old"):
        (directory / name).write_bytes(b"retained")
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    work_directory(workspace, preview, "one", "two")
    recovery_copies(directory, None)
    assert {p.name: p.read_bytes() for p in directory.iterdir()} == before


def test_hardlinked_backup_cannot_be_copied(workspace):
    _, directory = state(workspace)
    source = directory / "pair.path1.lst-old"
    source.write_bytes(b"must remain untouched")
    os.link(source, directory / "other-link")
    with pytest.raises(OperationError):
        recovery_copies(directory, None)
    assert source.read_bytes() == b"must remain untouched"
    assert not list(directory.glob("*.lst-dry*"))
