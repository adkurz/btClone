"""Check-only isolation preserves source evidence and bounds disposable ownership."""

import os
import threading
from uuid import uuid4

import pytest

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import bisync_runtime
from btclone.infrastructure.bisync_preview_files import (
    cleanup_previews,
    dispose_preview,
)
from btclone.infrastructure.bisync_runtime import BisyncPreview, baseline
from btclone.infrastructure.config_files import restricted
from btclone.infrastructure.paths import prepare_directory, prepare_private_directory


def state(workspace):
    prepare_directory(workspace)
    retained = workspace / "retained"
    prepare_directory(retained)
    for name in ("pair.path1.lst", "pair.path2.lst-old", "pair.lck"):
        (retained / name).write_bytes(b"listing evidence" * 10000)
    report = BisyncPreview(workspace, str(uuid4()))
    report.directory = retained
    report.baseline = baseline(retained)
    return retained, report


@pytest.mark.parametrize("finish", [True, False])
def test_private_copies_keep_real_names_and_are_disposed_on_finish_or_close(
    workspace, finish
):
    retained, report = state(workspace)
    dry = retained / "pair.path1.lst-dry-old"
    dry.write_bytes(b"not a retained listing")
    before = {p.name: p.read_bytes() for p in retained.iterdir()}
    copied = report.isolate_check_only(workspace, threading.Event())
    assert restricted(copied)
    assert set(p.name for p in copied.iterdir()) == set(dict(report.baseline))
    for path in copied.iterdir():
        assert restricted(path)
        assert path.read_bytes() == (retained / path.name).read_bytes()
        assert path.stat().st_ino != (retained / path.name).stat().st_ino
    (copied / "pair.path1.lst").rename(copied / "pair.path1.lst-err")
    if finish:
        report.finish(False)
        assert report.finalized and not report.complete
    else:
        report.close()
    assert not copied.exists() and report.disposable is None
    assert {p.name: p.read_bytes() for p in retained.iterdir()} == before


@pytest.mark.parametrize("before_first_chunk", [True, False])
def test_cancelled_copy_disposes_partial_state_without_changing_sources(
    workspace, monkeypatch, before_first_chunk
):
    retained, report = state(workspace)
    destination = workspace / "bisync-previews" / report.run_id
    cancel = threading.Event()
    decisions = iter([True] if before_first_chunk else [False, True])
    monkeypatch.setattr(cancel, "is_set", lambda: next(decisions))
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        report.isolate_check_only(workspace, cancel)
    assert baseline(retained) == report.baseline
    assert not destination.exists() and report.disposable is None


def test_replaced_source_cannot_become_reviewed_state(workspace):
    retained, report = state(workspace)
    (retained / "pair.path1.lst").write_bytes(b"new revision")
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        report.isolate_check_only(workspace, threading.Event())
    assert not (workspace / "bisync-previews" / report.run_id).exists()
    assert (retained / "pair.path1.lst").read_bytes() == b"new revision"


def test_new_retained_file_during_copy_revokes_review(workspace, monkeypatch):
    retained, report = state(workspace)
    real_copy = bisync_runtime.check_only_copies

    def changed(*args):
        real_copy(*args)
        (retained / "new.lst-old").write_bytes(b"new evidence")

    monkeypatch.setattr(bisync_runtime, "check_only_copies", changed)
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        report.isolate_check_only(workspace, threading.Event())
    copied = report.disposable
    report.close()
    assert not copied.exists()
    assert (retained / "new.lst-old").read_bytes() == b"new evidence"


def test_existing_destination_is_never_adopted_or_disposed(workspace):
    retained, report = state(workspace)
    root = workspace / "bisync-previews"
    prepare_private_directory(root)
    existing = root / report.run_id
    prepare_private_directory(existing)
    marker = existing / "keep.lst"
    marker.write_bytes(b"preexisting")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        report.isolate_check_only(workspace, threading.Event())
    report.close()
    assert marker.read_bytes() == b"preexisting"
    assert baseline(retained) == report.baseline


def test_hardlinked_source_is_rejected_without_touching_retained_state(workspace):
    retained, report = state(workspace)
    source = retained / "pair.path1.lst"
    os.link(source, retained / "other-link")
    with pytest.raises(OperationError):
        report.isolate_check_only(workspace, threading.Event())
    assert source.read_bytes() == b"listing evidence" * 10000
    assert not (workspace / "bisync-previews" / report.run_id).exists()


def test_startup_cleanup_only_retires_abandoned_private_previews(workspace):
    retained, report = state(workspace)
    cleanup_previews(workspace)
    copied = report.isolate_check_only(workspace, threading.Event())
    cleanup_previews(workspace)
    assert not copied.exists()
    assert baseline(retained) == report.baseline
    report.close()


def test_unknown_preview_names_and_nested_directories_are_preserved(workspace):
    _, report = state(workspace)
    root = workspace / "bisync-previews"
    prepare_private_directory(root)
    unknown = root / "unknown"
    prepare_directory(unknown)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        cleanup_previews(workspace)
    assert unknown.is_dir()
    copied = root / report.run_id
    prepare_private_directory(copied)
    nested = copied / "unexpected"
    prepare_directory(nested)
    with pytest.raises(OperationError):
        dispose_preview(copied)
    assert nested.is_dir()


def test_missing_original_directory_cannot_be_isolated(workspace):
    prepare_directory(workspace)
    report = BisyncPreview(workspace, str(uuid4()))
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        report.isolate_check_only(workspace, threading.Event())
