"""Private, cancellable dry recovery copies never replace retained evidence."""

import os
import threading

import pytest
from test_bisync import bisync
from test_transfers import run

from btclone.domain.bisync import BisyncOptions
from btclone.domain.models import Issue, OperationError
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
