"""Review and explicit nonrecursive cleanup of configuration work files."""

import json
import os
import stat
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from btclone.application.configurations import ConfigBindingService
from btclone.domain.config_work import (
    ConfigWorkItem,
    WorkFilePage,
    WorkKind,
    WorkRemoval,
    WorkState,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import digest, opened, read_handle, restricted
from btclone.infrastructure.config_legacy_work import remove_legacy, review_legacy
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.config_work import (
    WorkFileScan,
    fingerprint,
    idle_receipt,
    lease_id,
    owned_path,
    receipt_path,
    work_references,
)
from btclone.infrastructure.owned_files import dispose_leaf, held_directory

PAGE_SIZE = 200
RECEIPT_SIZE = 4096


class ConfigurationWorkFiles:
    """Keep recovery data and entries outside recognized work layouts protected."""

    def __init__(self, service: ConfigBindingService) -> None:
        self.service = service
        self.repository = service.repository
        self.root = self.repository.directory

    def _receipt(
        self, receipt: Path, raw: bytes | None = None
    ) -> tuple[Path, WorkKind, tuple[str, str]]:
        if (
            receipt.parent != self.root / "config-work"
            or receipt.suffix != ".json"
            or str(UUID(receipt.stem)) != receipt.stem
        ):
            raise OperationError(Issue.CLEANUP)
        if raw is None:
            with opened(receipt) as handle:
                raw = read_handle(handle, limit=RECEIPT_SIZE)
        data = json.loads(raw)
        if (
            not isinstance(data, dict)
            or set(data) != {"path", "kind", "fingerprint"}
            or not isinstance(data["path"], str)
        ):
            raise OperationError(Issue.CLEANUP)
        kind = WorkKind(data["kind"])
        path = owned_path(self.root, data["path"], kind)
        if receipt != receipt_path(self.root, path):
            raise OperationError(Issue.CLEANUP)
        signature = data["fingerprint"]
        if (
            not isinstance(signature, list)
            or len(signature) != 2
            or not all(isinstance(value, str) for value in signature)
        ):
            raise OperationError(Issue.CLEANUP)
        return (
            path,
            kind,
            (signature[0], signature[1]),
        )

    def start_scan(self) -> WorkFileScan:
        return WorkFileScan(self.root)

    def page(self, scan: WorkFileScan, *, removable_only: bool = False) -> WorkFilePage:
        """Review one batch of directory entries under a fresh work lease."""
        self._check_cancelled()
        with config_lease(lease_id(self.root)):
            protected, history = work_references(self.repository)
            paths, has_more = scan.take(PAGE_SIZE)
            items: list[ConfigWorkItem] = []
            item: ConfigWorkItem | None
            for entry in paths:
                self._check_cancelled()
                try:
                    if entry.parent == self.root / "config-work":
                        path, kind, expected = self._receipt(entry)
                        item = self._item(
                            path, kind, entry, protected, history, expected=expected
                        )
                    else:
                        item = review_legacy(self.root, entry, protected, history)
                except OperationError, ValueError, TypeError, KeyError, OSError:
                    item = None if removable_only else self._unknown(entry)
                if item is not None and (not removable_only or item.can_remove):
                    items.append(item)
            return WorkFilePage(tuple(items), has_more)

    def _check_cancelled(self) -> None:
        if self.service.cancel.is_set():
            raise OperationError(Issue.CANCELLED)

    def _item(
        self,
        path: Path,
        kind: WorkKind,
        receipt: Path,
        protected: set[Path],
        history: set[Path],
        *,
        expected: tuple[str, str],
        check_active: bool = True,
    ) -> ConfigWorkItem:
        state = WorkState.UNUSED
        if path in protected:
            state = WorkState.RECOVERY
        elif check_active:
            try:
                with idle_receipt(receipt):
                    pass
            except OperationError:
                state = WorkState.ACTIVE
        try:
            stamp = path.lstat()
            modified = datetime.fromtimestamp(stamp.st_mtime, UTC).isoformat()
            signature = fingerprint(path) if state == WorkState.UNUSED else ("", "")
        except FileNotFoundError:
            modified, signature = "", ("", "")
        if (
            state == WorkState.UNUSED
            and signature != ("", "")
            and signature != expected
        ):
            state = WorkState.UNVERIFIED if restricted(path) else WorkState.UNKNOWN
        if (
            state in {WorkState.UNUSED, WorkState.UNVERIFIED}
            and kind in {WorkKind.DRAFT, WorkKind.TEST, WorkKind.TRANSACTION}
            and self._unexpected_children(path)
        ):
            state = WorkState.UNKNOWN
        return ConfigWorkItem(
            str(path), kind, state, modified, str(receipt), signature, path in history
        )

    @staticmethod
    def _unexpected_children(path: Path) -> bool:
        try:
            path.parent.lstat()
        except FileNotFoundError:
            return False
        with held_directory(path.parent), os.scandir(path.parent) as entries:
            return any(path.with_name(entry.name) != path for entry in entries)

    @staticmethod
    def _unknown(path: Path) -> ConfigWorkItem | None:
        try:
            stamp = path.lstat()
        except FileNotFoundError:
            return None
        return ConfigWorkItem(
            str(path),
            WorkKind.UNKNOWN,
            WorkState.UNKNOWN,
            datetime.fromtimestamp(stamp.st_mtime, UTC).isoformat(),
        )

    def remove(
        self, selected: ConfigWorkItem, *, allow_unverified: bool = False
    ) -> None:
        """Recheck liveness, recovery references, layout, identity and exact bytes."""
        self._check_cancelled()
        if not selected.removable and not (allow_unverified and selected.can_remove):
            raise OperationError(Issue.CLEANUP)
        with config_lease(lease_id(self.root)):
            self.service.require_quiescent()
            protected, history = work_references(self.repository)
            if not selected.receipt:
                remove_legacy(self.root, selected, protected, history)
                return
            receipt = Path(selected.receipt)
            with idle_receipt(receipt) as handle:
                raw = read_handle(handle, limit=RECEIPT_SIZE)
                path, kind, expected = self._receipt(receipt, raw)
                if str(path) != selected.path or kind != selected.kind:
                    raise OperationError(Issue.CONFIG_CONFLICT)
                fresh = self._item(
                    path,
                    kind,
                    receipt,
                    protected,
                    history,
                    expected=expected,
                    check_active=False,
                )
                if (
                    not fresh.can_remove
                    or fresh.state != selected.state
                    or path in protected
                    or fresh.fingerprint != selected.fingerprint
                ):
                    raise OperationError(Issue.CONFIG_CONFLICT)
                receipt_hash = digest(raw)
                self._check_cancelled()
                if fresh.fingerprint != ("", ""):
                    dispose_leaf(
                        path,
                        expected_sha256=fresh.fingerprint[0],
                        expected_file_info=fresh.fingerprint[1],
                    )
                if kind in {WorkKind.DRAFT, WorkKind.TEST, WorkKind.TRANSACTION}:
                    # Refuse unknown children; never recursively remove a directory.
                    try:
                        stamp = path.parent.lstat()
                    except FileNotFoundError:
                        pass
                    else:
                        if not stat.S_ISDIR(stamp.st_mode):
                            raise OperationError(Issue.CLEANUP)
                        dispose_leaf(path.parent, directory=True)
            dispose_leaf(receipt, expected_sha256=receipt_hash)

    def remove_many(
        self, selected: tuple[ConfigWorkItem, ...], *, allow_unverified: bool = False
    ) -> tuple[WorkRemoval, ...]:
        """Keep partial results and apply the same fresh checks to each entry."""
        results: list[WorkRemoval] = []
        for item in selected:
            try:
                self.remove(item, allow_unverified=allow_unverified)
            except OperationError as exc:
                issue = exc.issue
            except ValueError, TypeError, KeyError, OSError:
                # A malformed receipt or disappearing file cannot authorize removal.
                issue = Issue.CLEANUP
            else:
                issue = Issue.NONE
            results.append(WorkRemoval(item.path, issue))
        return tuple(results)
