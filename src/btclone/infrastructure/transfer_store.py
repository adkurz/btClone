"""Restricted SQLite history with paged reads and retained sanitized failures."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferMetrics,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.paths import prepare_directory, verify_leaf


def encode(value: TransferProfile | TransferRun, limit: int) -> str:
    """Reject oversized UTF-8 before persistence, leaving ample run headroom."""
    result = json.dumps(asdict(value), ensure_ascii=False, allow_nan=False)
    if len(result.encode("utf-8")) > limit:
        raise OperationError(Issue.TRANSFER_INPUT)
    return result


def profile_from(raw: dict[str, Any]) -> TransferProfile:
    """Decode through domain validation, including nested endpoints and enums."""
    return TransferProfile(
        **{
            k: v
            for k, v in raw.items()
            if k
            not in {"source", "destination", "backup", "kind", "includes", "excludes"}
        },
        source=Endpoint(**raw["source"]),
        destination=Endpoint(**raw["destination"]),
        backup=Endpoint(**raw["backup"]) if raw["backup"] else None,
        kind=TransferKind(raw["kind"]),
        includes=tuple(raw["includes"]),
        excludes=tuple(raw["excludes"]),
    )


def decode(value: str, *, run: bool = False) -> TransferProfile | TransferRun:
    try:
        if len(value) > 262144:
            raise ValueError
        raw = json.loads(value)
        if not run:
            return profile_from(raw)
        raw["profile"] = profile_from(raw["profile"])
        raw["state"] = TransferState(raw["state"])
        raw["metrics"] = TransferMetrics(**raw["metrics"])
        raw["issue"] = Issue(raw["issue"])
        if "diagnostics" in raw:
            if not isinstance(raw["diagnostics"], list):
                raise ValueError("Invalid transfer diagnostics")
            raw["diagnostics"] = tuple(raw["diagnostics"])
        return TransferRun(**raw)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


class TransferStore:
    """No raw errors, file names from reports, credentials or process adoption."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "transfers.sqlite3"
        verify_leaf(self.path)
        if not self.path.exists():
            write_private(self.path, b"")
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            app_id = db.execute("PRAGMA application_id").fetchone()[0]
            tables = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if (version, app_id, tables) == (0, 0, []):
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "CREATE TABLE profiles (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                db.execute(
                    "CREATE TABLE history (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                db.execute("PRAGMA user_version=1")
                db.execute("PRAGMA application_id=1112818516")
            elif (version, app_id) != (1, 1112818516):
                raise OperationError(Issue.STATE_STORAGE)
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        verify_leaf(self.path)
        db = None
        try:
            db = sqlite3.connect(self.path, timeout=2)
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        except sqlite3.Error as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if db is not None:
                db.close()

    def profiles(self) -> tuple[TransferProfile, ...]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id,value FROM profiles ORDER BY id LIMIT 129"
            ).fetchall()
        result = tuple(decode(row[1]) for row in rows)
        if len(rows) > 128 or any(
            not isinstance(p, TransferProfile) or p.profile_id != row[0]
            for p, row in zip(result, rows, strict=True)
        ):
            raise OperationError(Issue.STATE_STORAGE)
        return tuple(p for p in result if isinstance(p, TransferProfile))

    def save(self, profile: TransferProfile) -> None:
        value = encode(profile, 131072)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                db.execute(
                    "SELECT COUNT(*) FROM profiles WHERE id!=?", (profile.profile_id,)
                ).fetchone()[0]
                >= 128
            ):
                raise OperationError(Issue.TRANSFER_BUSY)
            db.execute(
                "INSERT INTO profiles VALUES (?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value",
                (profile.profile_id, value),
            )

    def delete(self, identity: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM profiles WHERE id=?", (identity,))

    def record(self, run: TransferRun) -> None:
        value = encode(run, 262144)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO history VALUES (?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value",
                (run.run_id, value),
            )
            db.execute(
                "DELETE FROM history WHERE rowid NOT IN "
                "(SELECT rowid FROM history ORDER BY rowid DESC LIMIT 200) "
                "AND json_extract(value, '$.state') IN ('review', 'succeeded') "
                "AND json_extract(value, '$.issue') = 'none' "
                "AND COALESCE(json_array_length(value, '$.diagnostics'), 0) = 0 "
                "AND COALESCE(json_extract(value, '$.diagnostics_truncated'), 0) = 0"
            )

    def history(self, before: str = "") -> tuple[TransferRun, ...]:
        """Read at most 200 rows; older failures are never automatically purged."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT id,value FROM history "
                "WHERE ? = '' OR rowid < (SELECT rowid FROM history WHERE id = ?) "
                "ORDER BY rowid DESC LIMIT 200",
                (before, before),
            ).fetchall()
        result = tuple(decode(row[1], run=True) for row in rows)
        if any(
            not isinstance(r, TransferRun) or r.run_id != row[0]
            for r, row in zip(result, rows, strict=True)
        ):
            raise OperationError(Issue.STATE_STORAGE)
        return tuple(r for r in result if isinstance(r, TransferRun))

    def recover(self) -> None:
        """Startup only: keep partial counters; never replay an interrupted write."""
        from dataclasses import replace

        # Serialized launch intent is always in the newest page. Do not scan an
        # ever-growing failure archive on startup or replay any archived work.
        for run in self.history():
            if (
                run.state.active
                or run.state == TransferState.REVIEW
                or (
                    run.preview
                    and run.state == TransferState.INTERRUPTED
                    and run.issue == Issue.OUTCOME_UNKNOWN
                )
            ):
                self.record(
                    replace(
                        run,
                        state=TransferState.INTERRUPTED,
                        finished_at=run.finished_at or datetime.now(UTC).isoformat(),
                        issue=Issue.TRANSFER_REVIEW
                        if run.preview
                        else Issue.OUTCOME_UNKNOWN,
                    )
                )
