"""Only corroborated Move report artifacts may bypass the ordinary error guard."""

import io
import json
import sqlite3
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_preview_catalog import catalog as catalog
from test_transfers import run

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import PreviewAction, PreviewQuery, PreviewSide
from btclone.domain.transfers import TransferKind, TransferState
from btclone.infrastructure import preview_catalog
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import encode


def process(catalog, *, preview=True, kind=TransferKind.MOVE):
    current = run(preview=preview)
    owner = TransferProcess(
        SimpleNamespace(), replace(current, profile=replace(current.profile, kind=kind))
    )
    owner.catalog = catalog
    owner.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    owner.process.poll.return_value = 0
    return owner


def logs(*, deletion="same.txt", errors=0, deletes=1):
    entries = []
    if deletion is not None:
        entries.append({"skipped": "delete", "object": deletion, "size": 12})
    entries.append({"stats": {"errors": errors, "deletes": deletes}})
    return b"".join(json.dumps(entry).encode() + b"\n" for entry in entries)


@pytest.mark.parametrize("log_first", [False, True])
def test_exact_move_dry_run_pair_keeps_source_removal_and_private_paths(
    catalog, log_first
):
    owner = process(catalog)
    streams = [
        (io.BytesIO(b"= same.txt\n! same.txt\n"), True),
        (io.BytesIO(logs()), False),
    ]
    for stream, report in reversed(streams) if log_first else streams:
        owner._read(stream, report)
    assert owner.run.report_errors == 1  # No early decision while either pipe may run.
    result = owner.inspect()
    assert result.state == TransferState.REVIEW and result.report_errors == 0
    assert result.source_removals == 1 and catalog.complete
    (row,) = catalog.page(PreviewQuery()).entries
    assert (row.path, row.side, row.action, row.size) == (
        "same.txt",
        PreviewSide.SOURCE,
        PreviewAction.REMOVE_SOURCE,
        12,
    )
    assert "same.txt" not in encode(result, 262144)
    repeated = owner.inspect()
    assert repeated.report_errors == 0 and repeated.state == TransferState.REVIEW


@pytest.mark.parametrize(
    "fault",
    [
        "missing_match",
        "missing_delete",
        "other_delete",
        "duplicate_error",
        "duplicate_match",
        "duplicate_delete",
        "added",
        "changed",
        "other_error",
        "exit",
        "errors",
        "unknown_errors",
        "diagnostic",
        "truncated",
        "framing",
        "catalog",
        "cancel",
    ],
)
def test_unmatched_ambiguous_and_real_errors_remain_blocking(catalog, fault):
    owner = process(catalog)
    report = b"= same.txt\n! same.txt\n"
    diagnostic = logs()
    if fault == "missing_match":
        report = b"! same.txt\n"
    elif fault == "missing_delete":
        diagnostic = logs(deletion=None)
    elif fault == "other_delete":
        diagnostic = logs(deletion="other.txt")
    elif fault == "duplicate_error":
        report += b"! same.txt\n"
    elif fault == "duplicate_match":
        report += b"= same.txt\n"
    elif fault == "duplicate_delete":
        diagnostic += b'{"skipped":"delete","object":"same.txt"}\n'
    elif fault in {"added", "changed"}:
        report = (b"+ " if fault == "added" else b"* ") + b"same.txt\n! same.txt\n"
    elif fault == "other_error":
        report += b"! other.txt\n"
    elif fault == "exit":
        owner.process.poll.return_value = 3
    elif fault == "errors":
        diagnostic = logs(errors=1)
    elif fault == "unknown_errors":
        diagnostic = logs(errors=None)
    elif fault == "diagnostic":
        diagnostic += b'{"level":"error","msg":"Could not remove source"}\n'
    elif fault == "truncated":
        owner.run = replace(owner.run, diagnostics_truncated=True)
    elif fault == "framing":
        report += b"unrecognized report record\n"
    elif fault == "catalog":
        catalog.failed = True
    elif fault == "cancel":
        owner.cancelled = True
    owner._read(io.BytesIO(report), True)
    owner._read(io.BytesIO(diagnostic), False)
    result = owner.inspect()
    assert result.state == (
        TransferState.CANCELLED if fault == "cancel" else TransferState.FAILED
    )
    assert result.report_errors > 0 and not catalog.complete
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        result.require_review()


@pytest.mark.parametrize("kind", [TransferKind.COPY, TransferKind.SYNC])
def test_other_transfer_kinds_never_normalize_matched_errors(catalog, kind):
    owner = process(catalog, kind=kind)
    owner._read(io.BytesIO(b"= same.txt\n! same.txt\n"), True)
    owner._read(io.BytesIO(logs()), False)
    assert owner.inspect().state == TransferState.FAILED
    assert owner.run.report_errors == 1


def test_live_reader_prevents_normalizing_or_finalizing(catalog):
    owner = process(catalog)
    owner._read(io.BytesIO(b"= same.txt\n! same.txt\n"), True)
    owner._read(io.BytesIO(logs()), False)
    owner.readers = [SimpleNamespace(is_alive=lambda: True)]
    assert owner.inspect().state == TransferState.PREVIEWING
    assert owner.run.report_errors == 1 and not catalog.finalized
    owner.readers.clear()
    assert owner.inspect().state == TransferState.REVIEW


@pytest.mark.parametrize(
    "fault",
    ["none", "missing_match", "missing_deletes", "zero_deletes", "errors", "exit"],
)
def test_actual_move_pairs_need_successful_deletion_counters_and_are_disposed(
    catalog, fault
):
    owner = process(catalog, preview=False)
    report = (
        b"= same.txt\n! same.txt\n" if fault != "missing_match" else b"! same.txt\n"
    )
    deletion_count = (
        None if fault == "missing_deletes" else 0 if fault == "zero_deletes" else 1
    )
    owner._read(io.BytesIO(report), True)
    owner._read(
        io.BytesIO(
            logs(
                deletion=None,
                errors=1 if fault == "errors" else 0,
                deletes=deletion_count,
            )
        ),
        False,
    )
    if fault == "exit":
        owner.process.poll.return_value = 1
    result = owner.inspect()
    assert result.state == (
        TransferState.SUCCEEDED if fault == "none" else TransferState.FAILED
    )
    assert result.report_errors == (0 if fault == "none" else 1)
    assert owner.catalog is None and catalog.closed and not catalog.path.exists()


@pytest.mark.parametrize("path", [b"../escape", b"bad\r", b"a\\b", b"\xff"])
def test_invalid_error_paths_refuse_the_catalog(catalog, path):
    owner = process(catalog)
    owner._read(io.BytesIO(b"! " + path + b"\n"), True)
    assert owner.issue == Issue.OUTPUT_LIMIT and catalog.failed
    assert owner.inspect().state == TransferState.FAILED


def test_move_correlation_does_not_supply_structured_file_evidence(catalog):
    owner = process(catalog)
    owner._read(io.BytesIO(b"= same.txt\n! same.txt\n"), True)
    with pytest.raises(OperationError, match=Issue.OUTPUT_LIMIT):
        catalog.finish(True, owner.run)
    assert not catalog.complete


def test_correlation_entry_limit_rolls_back_and_blocks_review(catalog, monkeypatch):
    monkeypatch.setattr(preview_catalog, "MAX_ENTRIES", 3)
    for index in range(4):
        catalog.move_report(f"file-{index}.txt", "error")
    with pytest.raises(OperationError, match=Issue.OUTPUT_LIMIT):
        catalog.explained_move_errors()
    assert catalog.failed and not catalog.complete
    assert catalog.move_reports.count == 0 and not catalog.move_reports.pending


def test_sqlite_correlation_failure_is_a_safe_terminal_error(catalog, monkeypatch):
    owner = process(catalog)
    owner._read(io.BytesIO(b"= same.txt\n! same.txt\n"), True)
    owner._read(io.BytesIO(logs()), False)

    def fail(*args, **kwargs):
        raise sqlite3.DatabaseError("untrusted storage detail")

    monkeypatch.setattr(catalog.move_reports, "explained_errors", fail)
    result = owner.inspect()
    assert result.state == TransferState.FAILED and result.issue == Issue.STATE_STORAGE
    assert not catalog.complete and "untrusted" not in encode(result, 262144)


def test_move_pairs_cross_bounded_batches_without_losing_evidence(catalog):
    owner = process(catalog)
    for index in range(257):
        path = f"folder/file-{index}.txt"
        owner._read(io.BytesIO(f"= {path}\n! {path}\n".encode()), True)
        owner._read(io.BytesIO(logs(deletion=path, deletes=257)), False)
        assert len(catalog.move_reports.pending) < preview_catalog.PAGE_SIZE
    result = owner.inspect()
    assert result.state == TransferState.REVIEW and result.source_removals == 257
    assert result.report_errors == 0 and catalog.move_reports.count == 257
    page = catalog.page(PreviewQuery(action=PreviewAction.REMOVE_SOURCE))
    assert page.complete and page.filtered == 257
    assert len(page.entries) == preview_catalog.PAGE_SIZE
    assert (
        len(catalog.page(PreviewQuery(action=PreviewAction.REMOVE_SOURCE), 256).entries)
        == 1
    )
