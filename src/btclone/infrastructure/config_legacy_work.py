"""Review exact private work layouts from before provenance receipts existed."""

from datetime import UTC, datetime
from itertools import islice
from pathlib import Path

import win32file

from btclone.domain.config_work import ConfigWorkItem, WorkKind, WorkState
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import restricted
from btclone.infrastructure.config_work import fingerprint, owned_path, receipt_path
from btclone.infrastructure.owned_files import dispose_leaf, held_directory, owned_entry


def _layout(root: Path, entry: Path) -> tuple[Path, WorkKind]:
    if entry.parent == root / "config-runtime":
        kind = WorkKind.AUTH if entry.suffix == ".auth" else WorkKind.SEED
        return owned_path(root, str(entry.relative_to(root)), kind), kind
    layouts = {
        root / "config-transactions": (WorkKind.TRANSACTION, "candidate.conf"),
        root / "config-transactions" / "remote-drafts": (
            WorkKind.DRAFT,
            "candidate.conf",
        ),
        root / "remote-tests": (WorkKind.TEST, "test.conf"),
    }
    kind, filename = layouts[entry.parent]
    return owned_path(root, str((entry / filename).relative_to(root)), kind), kind


def review_legacy(
    root: Path, entry: Path, protected: set[Path], history: set[Path]
) -> ConfigWorkItem:
    """Require the generated layout, private storage and a fresh deletion snapshot."""
    payload, kind = _layout(root, entry)
    modified = datetime.fromtimestamp(entry.lstat().st_mtime, UTC).isoformat()
    if any(ref.is_relative_to(entry) for ref in protected):
        return ConfigWorkItem(str(entry), kind, WorkState.RECOVERY, modified)
    receipt = receipt_path(root, payload)
    owned_entry(receipt.parent)
    try:
        receipt.lstat()
    except FileNotFoundError:
        pass
    else:
        raise OperationError(Issue.CLEANUP)

    directory_id = None
    if payload == entry:
        signature = fingerprint(entry, require_private=True)
    else:
        with held_directory(entry) as handle:
            children = tuple(islice(entry.iterdir(), 2))
            if children not in ((), (payload,)) or not restricted(entry):
                raise OperationError(Issue.CLEANUP)
            info = win32file.GetFileInformationByHandle(handle)
            directory_id = (info[4], info[8], info[9])
            signature = (
                fingerprint(payload, require_private=True) if children else ("", "")
            )
    return ConfigWorkItem(
        str(entry),
        kind,
        WorkState.UNVERIFIED,
        modified,
        fingerprint=signature,
        history=payload in history,
        directory_id=directory_id,
        payload=str(payload) if directory_id is not None and signature[0] else "",
    )


def remove_legacy(
    root: Path, selected: ConfigWorkItem, protected: set[Path], history: set[Path]
) -> None:
    """Revalidate the selected entry while the application's work lease is held."""
    entry = Path(selected.path)
    payload, _ = _layout(root, entry)

    def remove_payload() -> None:
        if review_legacy(root, entry, protected, history) != selected:
            raise OperationError(Issue.CONFIG_CONFLICT)
        sha256, identity = selected.fingerprint
        if sha256:
            dispose_leaf(payload, expected_sha256=sha256, expected_file_info=identity)

    if entry == payload:
        remove_payload()
    else:
        with held_directory(entry):
            remove_payload()
        dispose_leaf(entry, directory=True, expected_directory_id=selected.directory_id)
