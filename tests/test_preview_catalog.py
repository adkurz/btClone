"""Bounded private preview storage and operation/side semantics."""

import io
import json
import threading
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import PreviewAction as A
from btclone.domain.transfer_preview import PreviewEntry, PreviewQuery
from btclone.domain.transfer_preview import PreviewSide as S
from btclone.domain.transfer_preview import PreviewType as T
from btclone.domain.transfers import TransferKind, TransferState
from btclone.infrastructure import preview_catalog
from btclone.infrastructure.config_files import restricted, write_private
from btclone.infrastructure.paths import prepare_directory, prepare_private_directory
from btclone.infrastructure.preview_catalog import PAGE_SIZE, PreviewCatalog
from btclone.infrastructure.preview_queries import PAGES
from btclone.infrastructure.preview_report import directory_report, file_report
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import encode


@pytest.fixture
def catalog(workspace):
    prepare_directory(workspace)
    value = PreviewCatalog(workspace, str(uuid4()))
    yield value
    value.close()


@pytest.mark.parametrize(
    "kind", [TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC]
)
def test_report_actions_have_independent_sides_and_no_copy_deletions(catalog, kind):
    for line in (
        b"+ folder/new.txt\n",
        b"* folder/changed.txt\n",
        b"- gone.txt\n",
        b"= identical.txt\n",
    ):
        file_report(catalog, kind, line)
    directory_report(
        catalog, kind, {"skipped": "remove directory", "object": "old-empty"}
    )
    directory_report(
        catalog,
        kind,
        {"skipped": "set directory modification time", "object": "folder"},
    )
    catalog.finish(True)
    rows = catalog.page(PreviewQuery()).entries
    assert PreviewEntry("folder/new.txt", S.DESTINATION, A.CREATE) in rows
    assert PreviewEntry("folder/changed.txt", S.DESTINATION, A.OVERWRITE) in rows
    assert PreviewEntry("folder", S.DESTINATION, A.CONTAINS, T.DIRECTORY) in rows
    assert PreviewEntry("folder", S.DESTINATION, A.METADATA, T.DIRECTORY) in rows
    assert (PreviewEntry("gone.txt", S.DESTINATION, A.DELETE) in rows) == (
        kind == TransferKind.SYNC
    )
    removals = [r.path for r in rows if r.action == A.REMOVE_SOURCE]
    assert set(removals) == (
        {"folder/new.txt", "folder/changed.txt", "identical.txt"}
        if kind == TransferKind.MOVE
        else set()
    )
    directory = next(r for r in rows if r.path == "old-empty")
    assert directory.kind == T.DIRECTORY
    assert directory.side == (S.SOURCE if kind == TransferKind.MOVE else S.DESTINATION)


def test_large_catalog_paging_literal_search_unicode_filters_and_sort(catalog):
    for i in range(10001):
        catalog.add(PreviewEntry(f"folder/file-{i:05}.txt", S.DESTINATION, A.CREATE))
    for path in ("ä/STRAẞE%.txt", "other/strasse_.txt"):
        catalog.add(PreviewEntry(path, S.SOURCE, A.DELETE))
    catalog.finish(True)
    query = PreviewQuery(kind=T.FILE)
    page = catalog.page(query)
    assert page.complete and len(page.entries) == PAGE_SIZE and page.filtered == 10003
    assert page.total == 10006
    last = catalog.page(query, 9984)
    assert len(last.entries) == 19 and last.filtered == 10003
    assert not set(catalog.page(query, 256).entries) & set(page.entries)
    assert (
        catalog.page(PreviewQuery(search="STRASSE%")).entries[0].path == "ä/STRAẞE%.txt"
    )
    assert catalog.page(PreviewQuery(search="_")).filtered == 1
    assert catalog.page(PreviewQuery(search="' OR 1=1 --")).filtered == 0
    assert catalog.page(PreviewQuery(side=S.SOURCE, action=A.DELETE)).filtered == 2
    for column in ("name", "path", "side", "action", "kind"):
        assert catalog.page(replace(query, sort=column)).entries
        assert catalog.page(replace(query, sort=column, descending=True)).entries
    import sqlite3

    with closing(sqlite3.connect(catalog.path)) as db:
        for statement in PAGES.values():
            plan = db.execute(
                "EXPLAIN QUERY PLAN " + statement,
                ("", None, None, None, None, None, None, 256, 0),
            ).fetchall()
            assert not any("TEMP B-TREE" in row[-1] for row in plan), plan
    assert restricted(catalog.path) and restricted(catalog.directory)


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/absolute",
        "a/../b",
        "a//b",
        "a\\b",
        "a\nb",
        "a\tb",
        "a\x00b",
        "a\u202eb",
        "x" * 32769,
    ],
    ids=[
        "empty",
        "absolute",
        "parent",
        "separator",
        "backslash",
        "newline",
        "tab",
        "nul",
        "bidi",
        "oversized",
    ],
)
def test_unrepresentable_paths_are_never_silently_rewritten(path):
    with pytest.raises(ValueError):
        PreviewEntry(path, S.DESTINATION, A.CREATE)


def test_catalog_deduplicates_and_rejects_late_writes(catalog, monkeypatch):
    monkeypatch.setattr(preview_catalog, "MAX_ENTRIES", 2)
    entry = PreviewEntry("same.txt", S.DESTINATION, A.CREATE)
    for _ in range(600):
        catalog.add(entry)
    catalog.add(PreviewEntry("second.txt", S.DESTINATION, A.CREATE))
    catalog.finish(True)
    assert catalog.page(PreviewQuery()).total == 2
    with pytest.raises(OperationError):
        catalog.add(entry)
    with pytest.raises(OperationError):
        catalog.page(PreviewQuery(), -1)


def test_storage_limit_rolls_back_and_blocks_completion(catalog, monkeypatch):
    monkeypatch.setattr(preview_catalog, "MAX_ENTRIES", 1)
    catalog.add(PreviewEntry("first.txt", S.DESTINATION, A.CREATE))
    catalog.add(PreviewEntry("second.txt", S.DESTINATION, A.CREATE))
    with pytest.raises(OperationError, match=Issue.OUTPUT_LIMIT):
        catalog.finish(True)
    assert catalog.failed and catalog.finalized and not catalog.complete
    assert catalog.page(PreviewQuery()).total == 0
    assert not catalog.page(PreviewQuery()).entries


def test_capture_failure_cannot_become_success_or_enter_history(catalog):
    process = TransferProcess(SimpleNamespace(), run())
    process.catalog = catalog
    process._read(io.BytesIO(b"+ private-canary.txt\n+ invalid/../path\n"), True)
    process._read(
        io.BytesIO(
            json.dumps(
                {
                    "skipped": "remove directory",
                    "object": "empty",
                    "password": "secret-canary",
                }
            ).encode()
            + b"\n"
        ),
        False,
    )
    process.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    process.process.poll.return_value = 0
    result = process.inspect()
    assert result.state == TransferState.FAILED and result.issue == Issue.OUTPUT_LIMIT
    assert not catalog.complete
    encoded = encode(result, 262144)
    assert "private-canary" not in encoded and "secret-canary" not in encoded
    assert not catalog.page(PreviewQuery()).complete


def test_close_removes_only_the_owned_catalog(workspace):
    prepare_directory(workspace)
    catalog = PreviewCatalog(workspace, str(uuid4()))
    path = catalog.path
    untouched = catalog.directory / "unrelated.txt"
    untouched.write_text("preserve")
    catalog.close()
    catalog.close()
    assert not path.exists() and untouched.read_text() == "preserve"
    PreviewCatalog.cleanup(workspace)
    assert untouched.exists()


@pytest.mark.parametrize(
    "values",
    [
        {"sort": "path; DROP TABLE changes"},
        {"search": "x" * 1025},
        {"side": "source"},
        {"descending": 1},
    ],
)
def test_query_validation(values):
    with pytest.raises(ValueError):
        PreviewQuery(**values)


def test_queries_wait_for_finalization_and_writers_are_serialized(catalog):
    with pytest.raises(OperationError):
        catalog.page(PreviewQuery())
    entry = PreviewEntry("secret-name.txt", S.SOURCE, A.REMOVE_SOURCE)
    threads = [threading.Thread(target=catalog.add, args=(entry,)) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    catalog.finish(True)
    assert catalog.page(PreviewQuery()).entries == (entry,)
    with pytest.raises(OperationError):
        catalog.page(PreviewQuery(), True)


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "missing_evidence",
        "duplicate_report",
        "newline_name",
        "carriage_return",
    ],
)
def test_line_report_requires_matching_structured_operations(catalog, case):
    process = TransferProcess(SimpleNamespace(), run())
    process.catalog = catalog
    process._read(
        io.BytesIO(b"+ file.txt\n" if case != "carriage_return" else b"+ file.txt\r\n"),
        True,
    )
    if case == "duplicate_report":
        process._read(io.BytesIO(b"+ file.txt\n"), True)
    if case != "missing_evidence":
        path = "file.txt\n+ injected.txt" if case == "newline_name" else "file.txt"
        process._read(
            io.BytesIO(
                json.dumps({"skipped": "copy", "object": path}).encode() + b"\n"
            ),
            False,
        )
    process.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    process.process.poll.return_value = 0
    terminal = process.inspect()
    assert terminal.state == (
        TransferState.REVIEW if case == "valid" else TransferState.FAILED
    )
    assert catalog.complete == (case == "valid")


def test_unknown_structured_operation_fails_closed(catalog):
    process = TransferProcess(SimpleNamespace(), run())
    process.catalog = catalog
    process._read(
        io.BytesIO(b'{"skipped":"unknown-new-operation","object":"folder"}\n'), False
    )
    assert process.issue == Issue.OUTPUT_LIMIT and catalog.failed


def test_backup_move_is_structured_evidence_for_destination_removal(catalog):
    process = TransferProcess(
        SimpleNamespace(), run(profile=replace(run().profile, kind=TransferKind.SYNC))
    )
    process.catalog = catalog
    process._read(io.BytesIO(b"- obsolete.txt\n"), True)
    process._read(
        io.BytesIO(b'{"skipped":"move into backup dir","object":"obsolete.txt"}\n'),
        False,
    )
    process.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    process.process.poll.return_value = 0
    assert process.inspect().state == TransferState.REVIEW
    assert catalog.page(PreviewQuery()).entries == (
        PreviewEntry("obsolete.txt", S.DESTINATION, A.DELETE),
    )


def test_unreadable_catalog_revokes_completeness(catalog):
    catalog.add(PreviewEntry("file.txt", S.DESTINATION, A.CREATE))
    catalog.finish(True)
    catalog.path.unlink()
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        catalog.page(PreviewQuery())
    assert not catalog.complete


@pytest.mark.parametrize("evidence_first", [False, True])
def test_sizes_follow_transfer_content_and_removals_without_backup_confusion(
    catalog, evidence_first
):
    def evidence():
        for path, operation, size in (
            ("changed.txt", "copy", 1234567),
            ("changed.txt", "move", 7),
            ("changed.txt", "move into backup dir", 7),
            ("gone.txt", "delete", 0),
            ("identical.txt", "delete", 45),
        ):
            directory_report(
                catalog,
                TransferKind.COPY,
                {
                    "object": path,
                    "skipped": operation,
                    "size": size,
                },
            )

    if evidence_first:
        evidence()
    for entry in (
        PreviewEntry("changed.txt", S.DESTINATION, A.OVERWRITE),
        PreviewEntry("changed.txt", S.SOURCE, A.REMOVE_SOURCE),
        PreviewEntry("gone.txt", S.DESTINATION, A.DELETE),
        PreviewEntry("identical.txt", S.SOURCE, A.REMOVE_SOURCE),
    ):
        catalog.add(entry)
    if not evidence_first:
        evidence()
    catalog.finish(True)
    rows = catalog.page(PreviewQuery()).entries
    assert {(r.path, r.action): r.size for r in rows} == {
        ("changed.txt", A.OVERWRITE): 1234567,
        ("changed.txt", A.REMOVE_SOURCE): 1234567,
        ("gone.txt", A.DELETE): 0,
        ("identical.txt", A.REMOVE_SOURCE): 45,
    }


@pytest.mark.parametrize("size", [None, -1, True, 1.5, "123", 2**63, {}, []])
def test_unavailable_or_hostile_structured_sizes_stay_unknown(catalog, size):
    file_report(catalog, TransferKind.COPY, b"+ folder/file.txt\n")
    directory_report(
        catalog,
        TransferKind.COPY,
        {
            "object": "folder/file.txt",
            "skipped": "copy",
            "size": size,
        },
    )
    catalog.finish(True)
    assert set(catalog.page(PreviewQuery()).entries) == {
        PreviewEntry("folder", S.DESTINATION, A.CONTAINS, T.DIRECTORY),
        PreviewEntry("folder/file.txt", S.DESTINATION, A.CREATE, size=None),
    }


def test_conflicting_sizes_remain_unknown_across_batches(catalog):
    file_report(catalog, TransferKind.COPY, b"+ file.txt\n")
    for size in [10] * 256 + [11, 10]:
        directory_report(
            catalog,
            TransferKind.COPY,
            {
                "object": "file.txt",
                "skipped": "copy",
                "size": size,
            },
        )
    catalog.finish(True)
    assert catalog.page(PreviewQuery()).entries[0].size is None


@pytest.mark.parametrize("source_size", [18, None])
def test_move_backup_and_source_sizes_cannot_be_disambiguated(catalog, source_size):
    file_report(catalog, TransferKind.MOVE, b"* changed.txt\n")
    for size in (3, source_size):
        directory_report(
            catalog,
            TransferKind.MOVE,
            {
                "object": "changed.txt",
                "skipped": "move",
                "size": size,
            },
        )
    catalog.finish(True)
    assert set(catalog.page(PreviewQuery()).entries) == {
        PreviewEntry("changed.txt", S.DESTINATION, A.OVERWRITE, size=None),
        PreviewEntry("changed.txt", S.SOURCE, A.REMOVE_SOURCE, size=None),
    }


@pytest.mark.parametrize("size", [-1, True, 1.5, "123", 2**63])
def test_preview_entry_refuses_invalid_sizes(size):
    with pytest.raises(ValueError):
        PreviewEntry("file.txt", S.DESTINATION, A.CREATE, size=size)


def test_cleanup_rejects_hardlinks_without_touching_the_target(workspace):
    prepare_directory(workspace)
    prepare_private_directory(workspace / "transfer-previews")
    target = workspace / "external.txt"
    write_private(target, b"preserve exact bytes")
    link = workspace / "transfer-previews" / (str(uuid4()) + ".sqlite3")
    link.hardlink_to(target)
    try:
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            PreviewCatalog.cleanup(workspace)
        assert target.read_bytes() == b"preserve exact bytes" and link.exists()
    finally:
        link.unlink()


def test_catalog_directory_rejects_a_real_junction(workspace):
    from transfer_link_helpers import junction

    prepare_directory(workspace)
    target = workspace / "outside"
    prepare_directory(target)
    with junction(workspace / "transfer-previews", target):
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            PreviewCatalog(workspace, str(uuid4()))
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            PreviewCatalog.cleanup(workspace)
        assert not list(target.iterdir())


@pytest.mark.parametrize("case", ["missing", "closed", "wrong_run", "incomplete"])
def test_start_requires_its_complete_live_catalog(workspace, monkeypatch, case):
    import time

    config = SimpleNamespace(
        repository=SimpleNamespace(directory=workspace),
        guards=(guards := WorkloadGuards()),
        workloads=guards.active,
        running_mounts=lambda: False,
        remote_referenced=guards.remote_referenced,
    )
    monkeypatch.setattr("btclone.application.transfers.RemoteService", lambda _: None)
    service = TransferService(config)
    review = run(state=TransferState.REVIEW)
    service.review = review, SimpleNamespace(), time.monotonic()
    if case != "missing":
        catalog = PreviewCatalog(
            workspace, str(uuid4()) if case == "wrong_run" else review.run_id
        )
        service.preview_catalog = catalog
        catalog.finish(case != "incomplete")
        if case == "closed":
            catalog.close()
    try:
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.execute(review.run_id, confirmed=True)
        assert service.review is None and not service.active() and not service.history()
    finally:
        service.discard_preview()
