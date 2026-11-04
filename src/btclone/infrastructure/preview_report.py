"""Translate comparison evidence and structured dry-run operations into rows."""

from typing import Any

from btclone.domain.transfer_preview import (
    PreviewAction as Action,
)
from btclone.domain.transfer_preview import (
    PreviewEntry,
    PreviewType,
)
from btclone.domain.transfer_preview import (
    PreviewSide as Side,
)
from btclone.domain.transfers import TransferKind
from btclone.infrastructure.preview_catalog import PreviewCatalog


def file_report(
    catalog: PreviewCatalog, kind: TransferKind, line: bytes, *, preview: bool = True
) -> None:
    """A comparison is not a deletion unless the operation actually deletes."""
    code = line[:2]
    if kind == TransferKind.MOVE and code in (b"= ", b"! "):
        path = line[2:].removesuffix(b"\n").decode("utf-8", "strict")
        catalog.move_report(path, "matched" if code == b"= " else "error")
    if not preview or code not in (b"+ ", b"* ", b"- ", b"= "):
        return  # Error records retain only their counter/redacted diagnostics.
    path = line[2:].removesuffix(b"\n").decode("utf-8", "strict")
    if code in (b"+ ", b"* "):
        catalog.add(
            PreviewEntry(
                path,
                Side.DESTINATION,
                Action.CREATE if code == b"+ " else Action.OVERWRITE,
            )
        )
    if code == b"- " and kind == TransferKind.SYNC:
        catalog.add(PreviewEntry(path, Side.DESTINATION, Action.DELETE))
    if code != b"- " and kind == TransferKind.MOVE:
        catalog.add(PreviewEntry(path, Side.SOURCE, Action.REMOVE_SOURCE))


def directory_report(
    catalog: PreviewCatalog, kind: TransferKind, raw: dict[str, Any]
) -> None:
    """Use typed rclone fields, never parse translated/free-form log messages.

    Ancestors inferred from files are only grouping rows. Explicit directory
    changes come from rclone's structured skipped-operation evidence.
    """
    operation = raw.get("skipped")
    if operation in (
        "copy",
        "move",
        "delete",
        "move into backup dir",
        "update modification time",
        "set metadata",
    ):
        path = raw.get("object")
        if not isinstance(path, str):
            raise ValueError("Missing file operation path")
        size = raw.get("size")
        # rclone's structured size is a byte count; missing/hostile values stay unknown.
        size = size if type(size) is int and 0 <= size <= 2**63 - 1 else None
        # Property evidence describes the destination file, not copied content.
        metadata = operation in {"update modification time", "set metadata"}
        # In copy/sync, "move" describes a backup of old destination content.
        purpose = (
            "metadata"
            if metadata
            else "transfer"
            if operation == "copy"
            or (operation == "move" and kind == TransferKind.MOVE)
            else "removal"
            if operation in ("delete", "move into backup dir")
            else ""
        )
        catalog.file_evidence(path, size, purpose)
        if kind == TransferKind.MOVE and operation == "delete":
            catalog.move_report(path, "delete")
        if metadata:
            catalog.add(PreviewEntry(path, Side.DESTINATION, Action.METADATA))
        return
    actions = {
        "make directory": Action.CREATE,
        "remove directory": Action.DELETE,
        "set directory modification time": Action.METADATA,
        "set directory metadata": Action.METADATA,
    }
    if "skipped" not in raw:
        return
    if not isinstance(operation, str) or operation not in actions:
        raise ValueError("Unsupported dry-run operation")
    path = raw.get("object")
    if not isinstance(path, str):
        raise ValueError("Missing directory path")
    object_type = raw.get("objectType")
    root_metadata = (
        operation in {"set directory modification time", "set directory metadata"}
        and isinstance(object_type, str)
        and object_type.endswith(".Fs")
    )
    if not path or root_metadata:  # Filesystem-root metadata has no relative item path.
        return
    side = (
        Side.SOURCE
        if operation == "remove directory" and kind == TransferKind.MOVE
        else Side.DESTINATION
    )
    catalog.add(PreviewEntry(path, side, actions[operation], PreviewType.DIRECTORY))
