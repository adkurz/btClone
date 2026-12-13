"""File-operation paths are preview data, while free-form diagnostics stay redacted."""

import io
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_bisync import bisync
from test_transfers import run

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.bisync_runtime import BisyncPreview
from btclone.infrastructure.config_files import restricted
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.transfer_process import TransferProcess


@pytest.fixture
def report(workspace):
    workspace.mkdir()
    value = BisyncPreview(workspace, str(uuid4()))
    try:
        yield value
    finally:
        value.close()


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
def test_structured_operation_preserves_the_complete_relative_path(
    report, operation, path
):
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
def test_unstructured_objects_remain_redacted(report, operation):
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


@pytest.mark.parametrize(
    "message",
    [
        "Failed near +123.https://example.invalid/canary",
        "Failed near ..custom-credential=canary",
        "Failed near ..login canary",
        "Failed near ..custom=canary",
        "Failed near canary@example.invalid",
        r"""Failed near "unclosed \" and 'escaped \' canary' """,
    ],
)
def test_free_form_report_still_hides_sensitive_values(report, message):
    report.add({"msg": message})
    report.finish(False)
    assert "canary" not in report.text


def test_full_length_log_lines_do_not_stall_bisync_preview(workspace):
    # Bound the test itself when a regression takes many seconds per log line.
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path\n"
            "from sys import argv\n"
            "from test_bisync_preview_report import _read_full_length_log_lines\n"
            "_read_full_length_log_lines(Path(argv[1]))",
            str(workspace),
        ],
        cwd=Path(__file__).resolve().parent,
        timeout=10,
        check=True,
    )


def _read_full_length_log_lines(workspace):
    process = TransferProcess(SimpleNamespace(), run(profile=bisync()))
    report = process.catalog = BisyncPreview(workspace, process.run.run_id)
    messages = ("a." * 32000, "x" * 64000, "password" * 7999 + "/", '"' + r"\"" * 15000)
    lines = [
        json.dumps({"level": "error", "msg": msg}).encode() + b"\n" for msg in messages
    ]
    assert all(len(line) <= 65536 for line in lines)
    process._read(io.BytesIO(b"".join(lines)), False)
    assert process.issue == Issue.NONE
    assert len(report.lines) == len(messages) and report.truncated


@pytest.mark.parametrize("deletions_first", [True, False])
def test_report_groups_only_structured_deletions_with_copy_evidence(
    report, deletions_first
):
    copies = [
        ("copy", "folder/nested/file.txt"),
        ("copy", "similar-extra/file.txt"),
        ("copy", "conflict.txt"),
        ("copy", "case.txt"),
        ("copy", "exact-name-only"),
        ("copy", "foo1/other.txt"),
        (None, "unstructured.txt"),
    ]
    deletions = [
        ("remove directory", "folder"),
        ("remove directory", "folder/nested"),
        ("remove directory", "similar"),
        ("delete", "conflict.txt"),
        ("delete", "unstructured.txt"),
        ("delete", "Case.txt"),
        ("remove directory", "exact-name-only"),
        ("remove directory", "foo_"),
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
    report, monkeypatch, operation, deleted, copied, deletion_first
):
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
    assert report.deletions_with_copies == visible
    assert not report.text


@pytest.mark.parametrize(
    "operation,deleted,copied",
    [
        ("delete", "file.txt", "file.txt"),
        ("remove directory", "folder", "folder/file.txt"),
    ],
)
def test_large_copy_index_spills_to_disk_and_matches_late_copies(
    report, workspace, monkeypatch, operation, deleted, copied
):
    deletion = {"skipped": operation, "object": deleted, "msg": "Skipped deletion"}
    visible = f"{deleted}: Skipped deletion"
    monkeypatch.setattr(
        "btclone.infrastructure.bisync_runtime.MAX_REPORT", len(visible.encode()) + 1
    )
    report.add(deletion)
    # Distinct copies exceed both the former entry and UTF-8 byte budgets.
    prefix = "x" * 128
    for index in range(65_536):
        report.add(
            {
                "skipped": "copy",
                "object": f"{prefix}/{index}.txt",
                "msg": "Skipped copy",
            }
        )
    report.add({"skipped": "copy", "object": copied, "msg": "Skipped copy"})
    index = workspace / "transfer-previews" / (report.run_id + ".sqlite3")
    assert restricted(index)
    assert index.stat().st_size > 2 * 1024 * 1024
    report.finish(True)

    assert not list(index.parent.iterdir())
    assert report.truncated and report.complete
    assert report.deletions_with_copies == visible
    assert not report.text


@pytest.mark.parametrize(
    "path", ["../outside", "a\nforged", "a\u202eforged", "a\\b", "https://host/file"]
)
def test_structured_paths_reject_unsafe_preview_framing(report, path):
    with pytest.raises(ValueError, match="Unrepresentable preview path"):
        report.add({"skipped": "copy", "object": path, "msg": "Skipped copy"})
    assert not report.complete and not report.lines


def test_unsafe_structured_path_cannot_authorize_a_transfer(workspace):
    process = TransferProcess(SimpleNamespace(), run(profile=bisync()))
    report = process.catalog = BisyncPreview(workspace, process.run.run_id)
    raw = {"skipped": "copy", "object": "../outside", "msg": "Skipped copy"}
    process._read(io.BytesIO(json.dumps(raw).encode() + b"\n"), False)
    assert process.issue == Issue.TRANSFER_FAILED
    report.finish(False)
    assert not report.complete and "../outside" not in report.text


@pytest.mark.parametrize("release", ["finish", "close", "startup"])
def test_private_copy_index_is_retired(report, workspace, release):
    index = workspace / "transfer-previews" / (report.run_id + ".sqlite3")
    raw = {"skipped": "copy", "object": "file.txt", "msg": "Skipped copy"}
    if release == "startup":
        # Exit while the drainer owns the connection, skipping Python cleanup.
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import os, sys\n"
                "from pathlib import Path\n"
                "from btclone.infrastructure.bisync_runtime import BisyncPreview\n"
                "report = BisyncPreview(Path(sys.argv[1]), sys.argv[2])\n"
                f"report.add({raw!r})\n"
                "os._exit(0)",
                str(workspace),
                report.run_id,
            ],
            timeout=10,
            check=True,
        )
        assert restricted(index)
        PreviewCatalog.cleanup(workspace)
    else:
        report.add(raw)
        assert restricted(index)
        if release == "finish":
            report.finish(False)
            assert report.finalized and not report.complete
        else:
            report.close()
            assert report.closed
    assert not list(index.parent.iterdir())


def test_copy_index_write_error_prevents_review(report, monkeypatch):
    process = TransferProcess(SimpleNamespace(), run(profile=bisync()))
    process.catalog = report

    def fail(_path, _data):
        raise OperationError(Issue.STATE_STORAGE)

    monkeypatch.setattr(
        "btclone.infrastructure.bisync_preview_files.write_private", fail
    )
    raw = {"skipped": "copy", "object": "file.txt", "msg": "Skipped copy"}
    process._read(io.BytesIO(json.dumps(raw).encode() + b"\n"), False)
    assert process.issue == Issue.STATE_STORAGE
    report.finish(True)
    assert report.finalized and not report.complete


def test_copy_index_open_failure_retires_partial_file(report, workspace, monkeypatch):
    index = workspace / "transfer-previews" / (report.run_id + ".sqlite3")

    def fail(*args, **kwargs):
        assert index.is_file()
        raise sqlite3.OperationalError("index unavailable")

    monkeypatch.setattr(
        "btclone.infrastructure.bisync_preview_files.sqlite3.connect", fail
    )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        report.add({"skipped": "copy", "object": "file.txt", "msg": "Skipped copy"})
    report.finish(True)
    assert not report.complete and not index.exists()
