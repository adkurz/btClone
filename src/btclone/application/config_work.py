"""Review and explicit nonrecursive cleanup of configuration work files."""

import json
import stat
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from uuid import UUID

from btclone.application.configurations import ConfigBindingService
from btclone.domain.config_work import ConfigWorkItem, WorkKind, WorkRemoval, WorkState
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import digest, read, read_handle, restricted
from btclone.infrastructure.config_legacy_work import remove_legacy, review_legacy
from btclone.infrastructure.config_lock import config_lease
from btclone.infrastructure.config_work import (
    fingerprint,
    idle_receipt,
    lease_id,
    owned_path,
    receipt_path,
    work_references,
)
from btclone.infrastructure.owned_files import dispose_leaf, held_directory

LIMIT = 1000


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
        raw = read(receipt) if raw is None else raw
        if len(raw) > 4096:
            raise OperationError(Issue.CLEANUP)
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

    def inventory(self) -> tuple[ConfigWorkItem, ...]:
        """Bound traversal and distinguish recognized older work from unknown entries."""
        self._check_cancelled()
        with config_lease(lease_id(self.root)):
            protected, history = work_references(self.repository)
            items: list[ConfigWorkItem] = []
            known: set[Path] = set()
            for receipt in self._children(self.root / "config-work"):
                self._check_cancelled()
                try:
                    path, kind, expected = self._receipt(receipt)
                    item = self._item(
                        path, kind, receipt, protected, history, expected=expected
                    )
                except OperationError, ValueError, TypeError, KeyError, OSError:
                    item = self._unknown(receipt)
                    path = receipt
                items.append(item)
                known.add(path)
                if len(items) >= LIMIT:
                    return tuple(items)
            # Older generated artifacts do not necessarily have a receipt.
            for parent in (
                self.root / "config-runtime",
                self.root / "config-transactions",
                self.root / "config-transactions" / "remote-drafts",
                self.root / "remote-tests",
            ):
                for path in self._children(parent):
                    self._check_cancelled()
                    if (
                        path.name == "remote-drafts"
                        and path.parent.name == "config-transactions"
                    ):
                        continue
                    if path in known or any(path == item.parent for item in known):
                        continue
                    try:
                        item = review_legacy(self.root, path, protected, history)
                    except OperationError, ValueError, KeyError, OSError:
                        item = self._unknown(path)
                    items.append(item)
                    if len(items) >= LIMIT:
                        return tuple(items)
            return tuple(items)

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
            and any(child != path for child in self._children(path.parent))
        ):
            state = WorkState.UNKNOWN
        return ConfigWorkItem(
            str(path), kind, state, modified, str(receipt), signature, path in history
        )

    @staticmethod
    def _children(path: Path) -> tuple[Path, ...]:
        try:
            path.lstat()
        except FileNotFoundError:
            return ()
        with held_directory(path):
            return tuple(islice(path.iterdir(), LIMIT))

    @staticmethod
    def _unknown(path: Path) -> ConfigWorkItem:
        stamp = path.lstat()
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
                raw = read_handle(handle)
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
        if len(selected) > LIMIT:
            raise OperationError(Issue.CLEANUP)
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
