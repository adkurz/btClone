"""Corroborate rclone's identical-file Move dry-run error records on disk."""

import sqlite3
from typing import Literal

from btclone.domain.transfer_preview import preview_path

MoveReportKind = Literal["matched", "error", "delete"]


class MoveReports:
    """Match both drained streams without retaining an unbounded path dictionary.

    Rclone 1.75.2 emits `= path`, `! path` and a structured skipped delete for
    identical Move sources. Only one of each explains that synthetic error.
    Actual moves have no skipped delete; their pairs additionally require clean
    exit/error/deletion counters in TransferProcess. Duplicates and unmatched
    errors remain failures. The owning catalog lock,
    transaction, entry cap and SQLite page cap apply to these temporary records.
    """

    def __init__(self, db: sqlite3.Connection) -> None:
        self.pending: list[tuple[str, int, int, int]] = []
        self.count = 0
        db.execute(
            "CREATE TABLE move_reports (path TEXT PRIMARY KEY, matched INTEGER, "
            "errors INTEGER, deletes INTEGER) WITHOUT ROWID"
        )

    def record(self, path: str, kind: MoveReportKind) -> None:
        preview_path(path)
        self.pending.append(
            (path, int(kind == "matched"), int(kind == "error"), int(kind == "delete"))
        )

    def flush(self, db: sqlite3.Connection) -> None:
        """Flush bounded batches inside the catalog's recoverable transaction."""
        before = db.total_changes
        db.executemany(
            "INSERT OR IGNORE INTO move_reports VALUES (?,0,0,0)",
            ((path,) for path, _, _, _ in self.pending),
        )
        self.count += db.total_changes - before
        # Two means ambiguous: further repetitions must never overflow to one.
        db.executemany(
            "UPDATE move_reports SET matched=min(matched+?,2), "
            "errors=min(errors+?,2), deletes=min(deletes+?,2) WHERE path=?",
            (
                (matched, errors, deletes, path)
                for path, matched, errors, deletes in self.pending
            ),
        )
        self.pending.clear()

    def explained_errors(self, db: sqlite3.Connection, *, preview: bool) -> int:
        """Count only exact per-path matches after both readers have completed."""
        row = db.execute(
            "SELECT count(*) FROM move_reports WHERE matched=1 AND errors=1 AND deletes=?",
            (1 if preview else 0,),
        ).fetchone()
        return int(row[0])
