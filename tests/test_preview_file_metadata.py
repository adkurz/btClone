"""File property changes remain visible and require their own dry-run evidence."""

from dataclasses import replace

import pytest
from test_preview_catalog import catalog as catalog
from test_transfers import run

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import PreviewAction as A
from btclone.domain.transfer_preview import PreviewEntry, PreviewQuery
from btclone.domain.transfer_preview import PreviewSide as S
from btclone.domain.transfer_preview import PreviewType as T
from btclone.domain.transfers import TransferKind
from btclone.infrastructure.preview_report import directory_report, file_report


@pytest.mark.parametrize(
    "kind", [TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC]
)
@pytest.mark.parametrize("operation", ["update modification time", "set metadata"])
@pytest.mark.parametrize("evidence_first", [False, True])
def test_matched_file_property_changes_are_visible(
    catalog, kind, operation, evidence_first
):
    profile = replace(run().profile, kind=kind)
    measured = run(profile=profile, matched=1)
    entry = {"skipped": operation, "object": "folder/same.txt", "size": 12}
    if evidence_first:
        directory_report(catalog, kind, entry)
    file_report(catalog, kind, b"= folder/same.txt\n")
    directory_report(catalog, kind, entry)  # Repeated evidence is one property row.
    catalog.finish(True, measured)
    page = catalog.page(PreviewQuery(action=A.METADATA, kind=T.FILE))
    assert page.complete and page.filtered == 1
    assert page.entries == (
        PreviewEntry("folder/same.txt", S.DESTINATION, A.METADATA, size=12),
    )
    rows = catalog.page(PreviewQuery()).entries
    assert PreviewEntry("folder", S.DESTINATION, A.CONTAINS, T.DIRECTORY) in rows
    assert any(r.action == A.REMOVE_SOURCE for r in rows) == (kind == TransferKind.MOVE)


@pytest.mark.parametrize("size", [None, -1, True, 1.5, "123", 2**63, {}, []])
def test_file_property_sizes_remain_unknown_without_valid_evidence(catalog, size):
    directory_report(
        catalog,
        TransferKind.COPY,
        {"skipped": "set metadata", "object": "same.txt", "size": size},
    )
    catalog.finish(True, run())
    assert catalog.page(PreviewQuery()).entries == (
        PreviewEntry("same.txt", S.DESTINATION, A.METADATA),
    )


def test_property_sizes_do_not_replace_content_sizes_or_backup_sizes(catalog):
    file_report(catalog, TransferKind.COPY, b"* changed.txt\n")
    for operation, size in (
        ("copy", 123),
        ("move", 7),
        ("set metadata", 23),
        ("update modification time", 24),
    ):
        directory_report(
            catalog,
            TransferKind.COPY,
            {"skipped": operation, "object": "changed.txt", "size": size},
        )
    catalog.finish(True, run(changed=1))
    assert set(catalog.page(PreviewQuery()).entries) == {
        PreviewEntry("changed.txt", S.DESTINATION, A.OVERWRITE, size=123),
        PreviewEntry("changed.txt", S.DESTINATION, A.METADATA),
    }


@pytest.mark.parametrize(
    "case", ["missing_row", "missing_evidence", "wrong_side", "wrong_type"]
)
def test_incomplete_property_evidence_cannot_authorize_a_start(catalog, case):
    if case != "missing_evidence":
        catalog.file_evidence("same.txt", 12, "metadata")
    if case != "missing_row":
        catalog.add(
            PreviewEntry(
                "same.txt",
                S.SOURCE if case == "wrong_side" else S.DESTINATION,
                A.METADATA,
                T.DIRECTORY if case == "wrong_type" else T.FILE,
            )
        )
    if case == "missing_evidence":
        catalog.file_evidence("same.txt", 12, "transfer")
    with pytest.raises(OperationError, match=Issue.OUTPUT_LIMIT):
        catalog.finish(True, run())
    assert catalog.finalized and not catalog.complete


@pytest.mark.parametrize("path", [None, "", "a/../b", "a\n+ injected.txt", "a\\b"])
def test_invalid_file_property_paths_are_refused(catalog, path):
    with pytest.raises(ValueError):
        directory_report(
            catalog, TransferKind.COPY, {"skipped": "set metadata", "object": path}
        )


@pytest.mark.parametrize(
    "kind", [TransferKind.COPY, TransferKind.MOVE, TransferKind.SYNC]
)
@pytest.mark.parametrize(
    "operation", ["set directory modification time", "set directory metadata"]
)
@pytest.mark.parametrize("object_type", ["*local.Fs", "*crypt.Fs"])
def test_filesystem_root_metadata_does_not_become_a_relative_file(
    catalog, kind, operation, object_type
):
    directory_report(
        catalog,
        kind,
        {
            "skipped": operation,
            "object": "Local file system at //?/C:/disposable/root",
            "objectType": object_type,
        },
    )
    catalog.finish(True, run(profile=replace(run().profile, kind=kind)))
    page = catalog.page(PreviewQuery())
    assert page.complete and not page.entries


@pytest.mark.parametrize(
    "operation,object_type",
    [
        ("set directory metadata", "*local.Directory"),
        ("set directory modification time", "*local.Directory"),
        ("make directory", "*local.Fs"),
        ("remove directory", "*local.Fs"),
    ],
)
def test_filesystem_type_never_bypasses_directory_action_path_validation(
    catalog, operation, object_type
):
    with pytest.raises(ValueError):
        directory_report(
            catalog,
            TransferKind.MOVE,
            {
                "skipped": operation,
                "object": "../unrepresentable",
                "objectType": object_type,
            },
        )
