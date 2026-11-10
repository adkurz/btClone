"""File-operation paths are preview data, while free-form diagnostics stay redacted."""

import io
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_bisync import bisync
from test_transfers import run

from btclone.domain.models import Issue
from btclone.infrastructure.bisync_runtime import BisyncPreview
from btclone.infrastructure.transfer_process import TransferProcess


@pytest.mark.parametrize(
    "operation",
    [
        "copy",
        "move",
        "delete",
        "move into backup dir",
        "update modification time",
        "set metadata",
        "make directory",
        "remove directory",
        "set directory modification time",
        "set directory metadata",
    ],
)
@pytest.mark.parametrize(
    "path",
    [
        "Unterordner/Müller's ausführlicher Dateiname_2026-11-01.txt",
        "another_very_long_file_name_from_Path2.txt",
        "folder/'quoted name'.txt",
    ],
)
def test_structured_operation_preserves_the_complete_relative_path(operation, path):
    report = BisyncPreview(str(uuid4()))
    report.add(
        {
            "skipped": operation,
            "object": path,
            "msg": "Skipped operation password=do-not-display",
            "unrelated": "do-not-display",
        }
    )
    report.finish(True)
    assert path + ": Skipped operation" in report.text
    assert "do-not-display" not in report.text
    assert "[redacted credential]" in report.text
    report.close()
    assert not report.text


@pytest.mark.parametrize("operation", [None, "unknown operation"])
def test_unstructured_objects_remain_redacted(operation):
    report = BisyncPreview(str(uuid4()))
    report.add(
        {
            "skipped": operation,
            "object": "https://user:do-not-display@example.com/private",
            "msg": "Failed password=do-not-display",
        }
    )
    report.finish(False)
    assert "do-not-display" not in report.text
    assert "[redacted URL]" in report.text
    assert not report.complete


@pytest.mark.parametrize("deletions_first", [True, False])
def test_report_groups_only_structured_deletions_with_copy_evidence(deletions_first):
    report = BisyncPreview(str(uuid4()))
    copies = [
        ("copy", "folder/nested/file.txt"),
        ("copy", "similar-extra/file.txt"),
        ("copy", "conflict.txt"),
        ("copy", "case.txt"),
        (None, "unstructured.txt"),
    ]
    deletions = [
        ("remove directory", "folder"),
        ("remove directory", "folder/nested"),
        ("remove directory", "similar"),
        ("delete", "conflict.txt"),
        ("delete", "unstructured.txt"),
        ("delete", "Case.txt"),
    ]
    operations = deletions + copies if deletions_first else copies + deletions
    for operation, path in operations:
        report.add({"skipped": operation, "object": path, "msg": "password=private"})
    report.finish(True)
    assert [
        line.partition(": ")[0] for line in report.deletions_with_copies.splitlines()
    ] == ["folder", "folder/nested", "conflict.txt"]
    assert len(report.text.splitlines()) + len(
        report.deletions_with_copies.splitlines()
    ) == len(operations)
    assert "private" not in report.deletions_with_copies
    report.close()
    assert not report.deletions_with_copies


@pytest.mark.parametrize(
    "operation,deleted,copied",
    [
        ("delete", "file.txt", "file.txt"),
        ("remove directory", "folder", "folder/nested/file.txt"),
    ],
)
@pytest.mark.parametrize("deletion_first", [True, False])
def test_report_groups_a_deletion_with_a_copy_outside_the_display_budget(
    monkeypatch, operation, deleted, copied, deletion_first
):
    report = BisyncPreview(str(uuid4()))
    deletion = {"skipped": operation, "object": deleted, "msg": "Skipped deletion"}
    copy = {
        "skipped": "copy",
        "object": copied,
        "msg": "Skipped copy as --dry-run is set",
    }
    visible = f"{deleted}: Skipped deletion"
    monkeypatch.setattr(
        "btclone.infrastructure.bisync_runtime.MAX_REPORT", len(visible.encode()) + 1
    )
    for event in (deletion, copy) if deletion_first else (copy, deletion):
        report.add(event)
    report.finish(True)
    assert report.truncated and report.complete
    assert not report.deletion_check_incomplete
    assert report.deletions_with_copies == visible
    assert not report.text


@pytest.mark.parametrize("budget", ["MAX_MATCH_PATHS", "MAX_MATCH_PATH_BYTES"])
def test_match_budget_preserves_known_matches_and_marks_check_incomplete(
    monkeypatch, budget
):
    report = BisyncPreview(str(uuid4()))
    matched, unmatched = "groß.txt", "other.txt"
    count = 3
    byte_count = len((matched * 2 + unmatched).encode())
    monkeypatch.setattr(
        f"btclone.infrastructure.bisync_runtime.{budget}",
        count if budget == "MAX_MATCH_PATHS" else byte_count,
    )
    for operation, path in (
        ("delete", matched),
        ("copy", matched),
        ("delete", matched),
        ("copy", matched),
        ("delete", unmatched),
    ):
        report.add(
            {"skipped": operation, "object": path, "msg": f"Skipped {operation}"}
        )
    assert not report.deletion_check_incomplete

    report.add({"skipped": "copy", "object": unmatched, "msg": "Skipped copy"})
    report.finish(True)

    assert report.deletion_check_incomplete and report.complete
    assert not report.truncated
    assert report.deletions_with_copies.count(matched) == 2
    assert unmatched not in report.deletions_with_copies
    assert f"{unmatched}: Skipped delete" in report.text


def test_deletions_outside_the_display_budget_also_count_toward_match_budget(
    monkeypatch,
):
    report = BisyncPreview(str(uuid4()))
    monkeypatch.setattr("btclone.infrastructure.bisync_runtime.MAX_REPORT", 0)
    monkeypatch.setattr("btclone.infrastructure.bisync_runtime.MAX_MATCH_PATHS", 1)
    report.add({"skipped": "delete", "object": "file.txt", "msg": "Skipped delete"})
    assert not report.deletion_check_incomplete
    report.add({"skipped": "copy", "object": "file.txt", "msg": "Skipped copy"})
    report.finish(True)

    assert report.truncated and report.deletion_check_incomplete
    assert not report.text and not report.deletions_with_copies


@pytest.mark.parametrize(
    "path", ["../outside", "a\nforged", "a\u202eforged", "a\\b", "https://host/file"]
)
def test_structured_paths_reject_unsafe_preview_framing(path):
    report = BisyncPreview(str(uuid4()))
    with pytest.raises(ValueError, match="Unrepresentable preview path"):
        report.add({"skipped": "copy", "object": path, "msg": "Skipped copy"})
    assert not report.complete and not report.lines


def test_unsafe_structured_path_cannot_authorize_a_transfer():
    process = TransferProcess(SimpleNamespace(), run(profile=bisync()))
    report = process.catalog = BisyncPreview(process.run.run_id)
    raw = {"skipped": "copy", "object": "../outside", "msg": "Skipped copy"}
    process._read(io.BytesIO(json.dumps(raw).encode() + b"\n"), False)
    assert process.issue == Issue.TRANSFER_FAILED
    report.finish(False)
    assert not report.complete and "../outside" not in report.text
