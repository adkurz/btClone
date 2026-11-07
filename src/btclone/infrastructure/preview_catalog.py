"""Private disk-backed preview catalog, separate from durable transfer history."""

import atexit
import sqlite3
import threading
import time
from pathlib import Path
from typing import Literal
from uuid import UUID

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import (
    PreviewAction,
    PreviewEntry,
    PreviewPage,
    PreviewQuery,
    PreviewSide,
    PreviewType,
    preview_path,
)
from btclone.domain.transfers import TransferKind, TransferRun
from btclone.infrastructure.config_files import restricted, write_private
from btclone.infrastructure.paths import (
    prepare_private_directory,
    verify_leaf,
)
from btclone.infrastructure.preview_move import MoveReports
from btclone.infrastructure.preview_queries import COUNT, PAGES

PAGE_SIZE = 256
MAX_ENTRIES = 1_000_000


class PreviewCatalog:
    """Only validated operation paths enter this disposable SQLite database.

    Readers drain through a shared lock; GUI queries use the application worker
    only after finalization. Batches, SQLite pages and returned pages are bounded.
    No report, provider message or credential is copied to durable history.
    """

    def __init__(self, directory: Path, run_id: str) -> None:
        if str(UUID(run_id)) != run_id:
            raise ValueError("Invalid preview identity")
        self.run_id = run_id
        self.directory = directory / "transfer-previews"
        prepare_private_directory(self.directory)
        self.path = self.directory / (run_id + ".sqlite3")
        self.lock = threading.Lock()
        self.pending: list[tuple[str, str, str, str, str, str, int | None]] = []
        self.pending_evidence: list[tuple[str, int | None, str]] = []
        self.evidence_count = 0
        self.count = 0
        self.complete = False
        self.finalized = False
        self.closed = False
        self.failed = False
        self.last_query: PreviewQuery | None = None
        self.filtered = 0
        write_private(self.path, b"")
        try:
            self.db = sqlite3.connect(self.path, timeout=2, check_same_thread=False)
        except sqlite3.Error as exc:
            self.path.unlink(missing_ok=True)
            raise OperationError(Issue.STATE_STORAGE) from exc
        try:
            self.db.execute("PRAGMA page_size=4096")
            self.db.execute("PRAGMA journal_mode=MEMORY")
            self.db.execute("PRAGMA temp_store=MEMORY")
            self.db.execute("PRAGMA cache_size=-2048")
            self.db.execute("PRAGMA max_page_count=65536")  # 256 MiB at 4 KiB/pages.
            self.move_reports = MoveReports(self.db)
            self.db.execute(
                "CREATE TABLE changes (path TEXT, side TEXT, action TEXT, kind TEXT, "
                "name TEXT, search TEXT, size INTEGER, PRIMARY KEY(path,side,action,kind)) WITHOUT ROWID"
            )
            self.db.execute(
                "CREATE TABLE evidence (path TEXT PRIMARY KEY) WITHOUT ROWID"
            )
            self.db.execute(
                "CREATE TABLE sizes (path TEXT, purpose TEXT, low INTEGER, high INTEGER, "
                "PRIMARY KEY(path,purpose)) WITHOUT ROWID"
            )
            self.db.execute(
                "CREATE INDEX operation_counts ON changes(kind,side,action)"
            )
            self.db.execute(
                "CREATE INDEX by_name ON changes(name,path,side,action,kind)"
            )
            for column, keys in (
                ("side", "side,path,action,kind"),
                ("action", "action,path,side,kind"),
                ("kind", "kind,path,side,action"),
            ):
                self.db.execute(f"CREATE INDEX by_{column} ON changes({keys})")
            self.db.commit()
        except sqlite3.Error as exc:
            self.close()
            raise OperationError(Issue.STATE_STORAGE) from exc
        atexit.register(self.close)

    @staticmethod
    def cleanup(directory: Path) -> None:
        """Remove only recognized abandoned catalogs, never follow a storage link.

        The application holds its per-state-directory SingleInstance guard before
        constructing this service. Open parsing databases are left to their owner.
        """
        root = directory / "transfer-previews"
        try:
            root.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        prepare_private_directory(root)
        for count, path in enumerate(root.iterdir()):
            if count >= 256:
                raise OperationError(Issue.OUTPUT_LIMIT)
            if path.suffix != ".sqlite3":
                continue
            try:
                if str(UUID(path.stem)) != path.stem:
                    continue
            except ValueError:
                continue
            verify_leaf(path)
            if not restricted(path):
                raise OperationError(Issue.STATE_STORAGE)
            try:
                path.unlink()
            except PermissionError:
                # An open catalog is still owned by a running service.
                continue

    def add(self, entry: PreviewEntry) -> None:
        """Append one operation and its affected ancestor directories."""
        with self.lock:
            if self.finalized or self.closed:
                raise OperationError(Issue.TRANSFER_REVIEW)
            if self.failed:
                return
            parts = entry.path.split("/")
            if len(parts) > 256:
                self.failed = True
                raise OperationError(Issue.OUTPUT_LIMIT)
            self._append(entry)
            for i in range(1, len(parts)):
                self._append(
                    PreviewEntry(
                        "/".join(parts[:i]),
                        entry.side,
                        PreviewAction.CONTAINS,
                        PreviewType.DIRECTORY,
                    )
                )

    def _append(self, entry: PreviewEntry) -> None:
        self.pending.append(
            (
                entry.path,
                entry.side,
                entry.action,
                entry.kind,
                entry.name.casefold(),
                entry.path.casefold(),
                entry.size,
            )
        )
        if len(self.pending) >= PAGE_SIZE:
            self._flush()

    def file_evidence(
        self, path: str, size: int | None = None, purpose: str = ""
    ) -> None:
        """Require structured JSON evidence for paths from the line-based report."""
        preview_path(path)
        with self.lock:
            if self.finalized or self.closed:
                raise OperationError(Issue.TRANSFER_REVIEW)
            if not self.failed:
                self.pending_evidence.append((path, size, purpose))
                if len(self.pending_evidence) >= PAGE_SIZE:
                    self._flush()

    def move_report(
        self, path: str, kind: Literal["matched", "error", "delete"]
    ) -> None:
        """Keep Move report correlation separate from structured file evidence."""
        with self.lock:
            if self.finalized or self.closed:
                raise OperationError(Issue.TRANSFER_REVIEW)
            if not self.failed:
                self.move_reports.record(path, kind)
                if len(self.move_reports.pending) >= PAGE_SIZE:
                    self._flush()

    def explained_move_errors(self, *, preview: bool = True) -> int:
        """Resolve the synthetic dry-run records only after both streams drain."""
        with self.lock:
            if self.failed or self.finalized or self.closed:
                raise OperationError(Issue.TRANSFER_REVIEW)
            self._flush()
            try:
                return self.move_reports.explained_errors(self.db, preview=preview)
            except sqlite3.Error as exc:
                self.failed = True
                raise OperationError(Issue.STATE_STORAGE) from exc

    def _flush(self) -> None:
        before = self.db.total_changes
        previous = self.count
        previous_evidence = self.evidence_count
        previous_move = self.move_reports.count
        try:
            self.db.executemany(
                "INSERT OR IGNORE INTO changes VALUES (?,?,?,?,?,?,?)", self.pending
            )
            self.count += self.db.total_changes - before
            before = self.db.total_changes
            self.db.executemany(
                "INSERT OR IGNORE INTO evidence VALUES (?)",
                ((path,) for path, _, _ in self.pending_evidence),
            )
            self.evidence_count += self.db.total_changes - before
            # Keep content, old destination/backup and property sizes separate.
            # Conflicting observations remain unknown; never choose an arbitrary size.
            # -1 retains a missing observation even beside a known backup size.
            self.db.executemany(
                "INSERT INTO sizes VALUES (?,?,?,?) ON CONFLICT(path,purpose) DO UPDATE "
                "SET low=min(low,excluded.low), high=max(high,excluded.high)",
                (
                    (
                        p,
                        purpose,
                        size if size is not None else -1,
                        size if size is not None else -1,
                    )
                    for p, size, purpose in self.pending_evidence
                    if purpose
                ),
            )
            self.pending.clear()
            self.pending_evidence.clear()
            self.move_reports.flush(self.db)
            if (
                max(self.count, self.evidence_count, self.move_reports.count)
                > MAX_ENTRIES
            ):
                raise OperationError(Issue.OUTPUT_LIMIT)
            self.db.commit()
        except (sqlite3.Error, OperationError) as exc:
            self.pending.clear()
            self.pending_evidence.clear()
            self.db.rollback()
            self.count = previous
            self.evidence_count = previous_evidence
            self.move_reports.count = previous_move
            self.move_reports.pending.clear()
            self.failed = True
            raise OperationError(Issue.OUTPUT_LIMIT) from exc

    def finish(self, complete: bool, run: TransferRun | None = None) -> None:
        with self.lock:
            if self.finalized:
                return
            try:
                if self.failed:
                    self.pending.clear()
                    self.pending_evidence.clear()
                    self.move_reports.pending.clear()
                else:
                    self._flush()
                    self.db.execute(
                        "UPDATE changes SET size=(SELECT CASE WHEN low=high AND low>=0 THEN low END "
                        "FROM sizes WHERE sizes.path=changes.path AND purpose="
                        "CASE WHEN action='metadata' THEN 'metadata' "
                        "WHEN action='delete' THEN 'removal' "
                        "WHEN action='remove_source' AND NOT EXISTS "
                        "(SELECT 1 FROM sizes s WHERE s.path=changes.path AND s.purpose='transfer') "
                        "THEN 'removal' ELSE 'transfer' END) WHERE kind='file'"
                    )
                    self.db.commit()
                if complete and run is not None and not self._consistent(run):
                    self.failed = True
                    raise OperationError(Issue.OUTPUT_LIMIT)
            except sqlite3.Error as exc:
                self.failed = True
                raise OperationError(Issue.STATE_STORAGE) from exc
            finally:
                self.finalized = True
                self.db.close()
            self.complete = complete and not self.failed

    def _consistent(self, run: TransferRun) -> bool:
        missing = self.db.execute(
            "SELECT 1 FROM changes c WHERE kind='file' AND "
            "(NOT EXISTS (SELECT 1 FROM evidence e WHERE e.path=c.path) "
            "OR (action='metadata' AND (side!='destination' OR NOT EXISTS "
            "(SELECT 1 FROM sizes s WHERE s.path=c.path AND s.purpose='metadata')))) LIMIT 1"
        ).fetchone()
        if missing:
            return False
        # Property changes have no added/changed combined-report counter. Check
        # their structured evidence in both directions so omitted rows cannot
        # turn an incomplete property list into an executable review.
        omitted_metadata = self.db.execute(
            "SELECT 1 FROM sizes s WHERE purpose='metadata' AND NOT EXISTS "
            "(SELECT 1 FROM changes c WHERE c.path=s.path AND c.side='destination' "
            "AND c.action='metadata' AND c.kind='file') LIMIT 1"
        ).fetchone()
        if omitted_metadata:
            return False
        counts: dict[tuple[str, str], int] = {
            (side, action): count
            for side, action, count in self.db.execute(
                "SELECT side,action,count(*) FROM changes WHERE kind='file' GROUP BY side,action"
            )
        }
        return (
            counts.get((PreviewSide.DESTINATION, PreviewAction.CREATE), 0) == run.added
            and counts.get((PreviewSide.DESTINATION, PreviewAction.OVERWRITE), 0)
            == run.changed
            and counts.get((PreviewSide.DESTINATION, PreviewAction.DELETE), 0)
            == (run.removed if run.profile.kind == TransferKind.SYNC else 0)
            and counts.get((PreviewSide.SOURCE, PreviewAction.REMOVE_SOURCE), 0)
            == run.source_removals
        )

    def page(self, query: PreviewQuery, offset: int = 0) -> PreviewPage:
        if not self.finalized or self.closed or type(offset) is not int or offset < 0:
            raise OperationError(Issue.TRANSFER_REVIEW)
        values = (
            query.search.casefold(),
            query.side,
            query.side,
            query.action,
            query.action,
            query.kind,
            query.kind,
        )
        db = None
        try:
            verify_leaf(self.path)
            if not restricted(self.path):
                raise OperationError(Issue.STATE_STORAGE)
            db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=2)
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("PRAGMA cache_size=-2048")
            deadline = time.monotonic() + 5
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
            if query != self.last_query:
                self.filtered = db.execute(COUNT, values).fetchone()[0]
                self.last_query = query
            rows = db.execute(
                PAGES[query.sort, query.descending],
                (*values, PAGE_SIZE, offset),
            ).fetchall()
            entries = tuple(
                PreviewEntry(p, PreviewSide(s), PreviewAction(a), PreviewType(k), size)
                for p, s, a, k, size in rows
            )
        except (
            sqlite3.Error,
            ValueError,
            TypeError,
            AttributeError,
            OperationError,
        ) as exc:
            self.complete = False
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if db is not None:
                db.close()
        return PreviewPage(
            offset,
            self.count,
            self.filtered,
            entries,
            self.complete,
        )

    def close(self) -> None:
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.db.close()
            verify_leaf(self.path)
            self.path.unlink(missing_ok=True)
        atexit.unregister(self.close)
