"""Close recorded release coverage gaps without changing preview safety policy."""

import sqlite3
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_preview_catalog import catalog as catalog

from btclone.domain.models import OperationError
from btclone.domain.transfer_preview import (
    PreviewAction,
    PreviewEntry,
    PreviewQuery,
    PreviewSide,
)
from btclone.domain.transfers import TransferKind
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.paths import prepare_directory, prepare_private_directory
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.preview_report import directory_report, file_report


def test_bad_identity_never_creates_preview_directory(workspace):
    prepare_directory(workspace)
    with pytest.raises(ValueError):
        PreviewCatalog(workspace, str(uuid4()).upper())
    assert not (workspace / "transfer-previews").exists()


@pytest.mark.parametrize("fault", ["connect", "schema"])
def test_sqlite_creation_failure_closes_handles_and_removes_exact_file(
    workspace, monkeypatch, fault
):
    prepare_directory(workspace)
    real_connect = sqlite3.connect
    handle = None

    def connect(*args, **kwargs):
        nonlocal handle
        if fault == "connect":
            raise sqlite3.OperationalError("injected")
        handle = MagicMock(wraps=real_connect(*args, **kwargs))
        handle.execute.side_effect = sqlite3.OperationalError("injected schema failure")
        return handle

    with monkeypatch.context() as scoped:
        scoped.setattr(
            "btclone.infrastructure.preview_catalog.sqlite3.connect", connect
        )
        with pytest.raises(OperationError, match="state_storage"):
            PreviewCatalog(workspace, str(uuid4()))
    assert not list((workspace / "transfer-previews").iterdir())
    if handle is not None:
        handle.close.assert_called_once()


def test_cleanup_preserves_unknown_names_and_locked_catalog(workspace, monkeypatch):
    prepare_directory(workspace)
    directory = workspace / "transfer-previews"
    prepare_private_directory(directory)
    ignored = (
        directory / "notes.txt",
        directory / "not-a-uuid.sqlite3",
        directory / (str(uuid4()).upper() + ".sqlite3"),
    )
    for path in ignored:
        write_private(path, b"unrelated retained bytes")
    locked = directory / (str(uuid4()) + ".sqlite3")
    write_private(locked, b"owned live catalog")
    unlink = Path.unlink

    def deny(path, *args, **kwargs):
        if path == locked:
            raise PermissionError("owned elsewhere")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "unlink", deny)
        PreviewCatalog.cleanup(workspace)
    assert locked.read_bytes() == b"owned live catalog"
    assert all(p.read_bytes() == b"unrelated retained bytes" for p in ignored)
    with monkeypatch.context() as scoped:
        scoped.setattr(
            "btclone.infrastructure.preview_catalog.restricted", lambda _: False
        )
        with pytest.raises(OperationError, match="state_storage"):
            PreviewCatalog.cleanup(workspace)
    assert locked.exists()


def test_cleanup_is_bounded_even_with_only_unknown_entries(workspace):
    prepare_directory(workspace)
    root = workspace / "transfer-previews"
    prepare_private_directory(root)
    for index in range(257):
        write_private(root / f"unknown-{index}.txt", b"preserve")
    with pytest.raises(OperationError, match="output_limit"):
        PreviewCatalog.cleanup(workspace)
    assert len(list(root.iterdir())) == 257


def test_failed_catalog_cannot_accept_more_evidence_or_be_read_as_complete(
    catalog, monkeypatch
):
    catalog.failed = True
    catalog.add(PreviewEntry("new.txt", PreviewSide.DESTINATION, PreviewAction.CREATE))
    catalog.file_evidence("new.txt", 1, "transfer")
    assert not catalog.pending and not catalog.pending_evidence
    catalog.finish(False)
    assert not catalog.complete
    with pytest.raises(OperationError, match="transfer_review"):
        catalog.file_evidence("late.txt")
    with monkeypatch.context() as scoped:
        scoped.setattr(
            "btclone.infrastructure.preview_catalog.restricted", lambda _: False
        )
        with pytest.raises(OperationError, match="state_storage"):
            catalog.page(PreviewQuery())
    assert not catalog.complete


def test_untrusted_report_paths_never_create_ambiguous_directory_rows(catalog):
    file_report(catalog, TransferKind.COPY, b"! untrusted error message\n")
    with pytest.raises(ValueError, match="Missing directory path"):
        directory_report(catalog, TransferKind.COPY, {"skipped": "make directory"})
    directory_report(
        catalog, TransferKind.COPY, {"skipped": "set directory metadata", "object": ""}
    )
    catalog.finish(True)
    assert catalog.page(PreviewQuery()).entries == ()
