"""SQLite history with bounded retention and paged reads."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from btclone.domain.bisync import BisyncOptions
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import (
    Endpoint,
    TransferDiagnostic,
    TransferDiagnosticKind,
    TransferFailureStage,
    TransferKind,
    TransferMetrics,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.infrastructure.paths import (
    create_state_file,
    prepare_directory,
    verify_leaf,
)
from btclone.infrastructure.transfer_migration import (
    PROFILE_INDEX,
    migrate,
    scrub_legacy_diagnostics,
)

# Shared space for all encoded remote paths, including previously allowed
# four-endpoint profiles. History also stores resolved source and destination.
PROFILE_EXTRA_BYTES = 512 * 1024
# Leave enough room to repeat even a near-full profile in resolved arguments.
_RUN_EXTRA_BYTES = 2 * (128 * 1024 + PROFILE_EXTRA_BYTES)

# Each saved profile performs one indexed reverse-rowid seek, independent of
# global pagination and timestamps. Updates to an old run never make it newest.
_LATEST = (
    "SELECT h.id,h.value,p.id FROM profiles p JOIN history h ON h.rowid = "
    "(SELECT rowid FROM history INDEXED BY history_profile "
    "WHERE json_extract(value, '$.profile.profile_id') = p.id "
    "ORDER BY rowid DESC LIMIT 1) ORDER BY h.rowid DESC LIMIT 129"
)
_PRUNE_HISTORY = (
    "DELETE FROM history WHERE rowid NOT IN "
    "(SELECT rowid FROM history ORDER BY rowid DESC LIMIT 200) "
    "AND json_extract(value,'$.state') NOT IN ('running','cancelling') "
    "AND rowid NOT IN (SELECT h.rowid FROM profiles p JOIN history h "
    "ON h.rowid=(SELECT rowid FROM history INDEXED BY history_profile "
    "WHERE json_extract(value, '$.profile.profile_id')=p.id "
    "ORDER BY rowid DESC LIMIT 1))"
)


def fits_payload(data: str, value: TransferProfile | TransferRun, limit: int) -> bool:
    """Keep the original UTF-8 budget for everything except remote paths."""
    extra = _RUN_EXTRA_BYTES if isinstance(value, TransferRun) else PROFILE_EXTRA_BYTES
    size = len(data.encode("utf-8"))
    if size > limit + extra:
        return False
    if size <= limit:
        return True
    profile = value.profile if isinstance(value, TransferRun) else value
    paths = [
        endpoint.path
        for endpoint in (
            profile.source,
            profile.destination,
            profile.backup,
            profile.source_backup,
        )
        if endpoint and endpoint.remote_id
    ]
    if isinstance(value, TransferRun):
        if profile.source.remote_id:
            paths.append(value.source)
        if profile.destination.remote_id:
            paths.append(value.destination)
    path_bytes = sum(
        len(json.dumps(path, ensure_ascii=False).encode("utf-8")) - 2 for path in paths
    )
    return size - path_bytes <= limit


def encode(value: TransferProfile | TransferRun, limit: int) -> str:
    """Reject oversized UTF-8 before persistence, leaving ample run headroom."""
    result = json.dumps(asdict(value), ensure_ascii=False, allow_nan=False)
    if not fits_payload(result, value, limit):
        raise OperationError(Issue.TRANSFER_INPUT)
    return result


def profile_from(raw: dict[str, Any]) -> TransferProfile:
    """Decode through domain validation, including nested endpoints and enums."""
    return TransferProfile(
        **{
            k: v
            for k, v in raw.items()
            if k
            not in {
                "source",
                "destination",
                "backup",
                "kind",
                "includes",
                "excludes",
                "bisync",
                "source_backup",
            }
        },
        source=Endpoint(**raw["source"]),
        destination=Endpoint(**raw["destination"]),
        backup=Endpoint(**raw["backup"]) if raw["backup"] else None,
        kind=TransferKind(raw["kind"]),
        includes=tuple(raw["includes"]),
        excludes=tuple(raw["excludes"]),
        bisync=BisyncOptions(**raw.get("bisync", {})),
        source_backup=Endpoint(**raw["source_backup"])
        if raw.get("source_backup")
        else None,
    )


def decode(value: str, *, run: bool = False) -> TransferProfile | TransferRun:
    try:
        if len(value) > 262144 + (_RUN_EXTRA_BYTES if run else PROFILE_EXTRA_BYTES):
            raise ValueError
        raw = json.loads(value)
        if not run:
            profile = profile_from(raw)
            if not fits_payload(value, profile, 262144):
                raise ValueError
            return profile
        raw["profile"] = profile_from(raw["profile"])
        raw["state"] = TransferState(raw["state"])
        raw["metrics"] = TransferMetrics(**raw["metrics"])
        raw["issue"] = Issue(raw["issue"])
        if raw.get("failure_stage") is not None:
            raw["failure_stage"] = TransferFailureStage(raw["failure_stage"])
        if "diagnostics" in raw:
            if not isinstance(raw["diagnostics"], list):
                raise ValueError("Invalid transfer diagnostics")
            raw["diagnostics"] = tuple(map(_diagnostic_from, raw["diagnostics"]))
        result = TransferRun(**raw)
        if not fits_payload(value, result, 262144):
            raise ValueError
        return result
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def _diagnostic_from(item: object) -> TransferDiagnostic:
    if not isinstance(item, dict) or set(item) != {"kind", "status"}:
        raise ValueError("Invalid transfer diagnostic fields")
    return TransferDiagnostic(TransferDiagnosticKind(item["kind"]), item["status"])


class TransferStore:
    """No raw errors, file names from reports, credentials or process adoption."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "transfers.sqlite3"
        verify_leaf(self.path)
        if not self.path.exists():
            create_state_file(self.path)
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
                db.execute(PROFILE_INDEX)
                db.execute("PRAGMA user_version=3")
                db.execute("PRAGMA application_id=1112818516")
            elif version not in {1, 2, 3} or app_id != 1112818516:
                raise OperationError(Issue.STATE_STORAGE)
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)
            if version in {1, 2}:
                scrub_legacy_diagnostics(db)
                if version == 1:
                    # Retire unsafe strings before the existing index migration
                    # makes its recovery copy. The scrub is safe to retry.
                    db.commit()
                    migrate(db, self.path)
                db.execute("PRAGMA user_version=3")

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

    def record(self, run: TransferRun) -> tuple[str, ...]:
        value = encode(run, 262144)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO history VALUES (?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value",
                (run.run_id, value),
            )
            deleted = db.execute(_PRUNE_HISTORY + " RETURNING id").fetchall()
        return tuple(row[0] for row in deleted)

    def latest(self) -> tuple[TransferRun, ...]:
        """Read at most one validated run per saved profile (at most 128).

        No history-page walk or GUI-thread I/O is needed. Missing indexes and
        mismatched identities fail closed.
        """
        with self.connect() as db:
            rows = db.execute(_LATEST).fetchall()
        result = tuple(decode(row[1], run=True) for row in rows)
        if len(rows) > 128 or any(
            not isinstance(r, TransferRun)
            or r.run_id != row[0]
            or r.profile.profile_id != row[2]
            for r, row in zip(result, rows, strict=True)
        ):
            raise OperationError(Issue.STATE_STORAGE)
        return tuple(r for r in result if isinstance(r, TransferRun))

    def history_run(self, run_id: str) -> TransferRun | None:
        """Recheck the exact selected history row after a menu or confirmation."""
        with self.connect() as db:
            row = db.execute(
                "SELECT value FROM history WHERE id=?", (run_id,)
            ).fetchone()
        if row is None:
            return None
        run = decode(row[0], run=True)
        if not isinstance(run, TransferRun) or run.run_id != run_id:
            raise OperationError(Issue.STATE_STORAGE)
        return run

    def history(self, before: str = "") -> tuple[TransferRun, ...]:
        """Read a page without reviews superseded by a temporary transfer."""
        return self._history(before, include_consumed_previews=False)

    def _history(
        self, before: str, *, include_consumed_previews: bool
    ) -> tuple[TransferRun, ...]:
        with self.connect() as db:
            # A refreshed draft keeps its profile ID. Check for its execution
            # across all retained rows, including those above the page cursor.
            rows = db.execute(
                "SELECT h.id,h.value FROM history h "
                "WHERE (? = '' OR h.rowid < (SELECT rowid FROM history WHERE id = ?)) "
                "AND (? OR NOT EXISTS (SELECT 1 FROM history actual "
                "WHERE json_type(h.value, '$.temporary') IS 'true' "
                "AND json_type(h.value, '$.preview') IS 'true' "
                "AND json_extract(h.value, '$.state') IN ('review', 'interrupted') "
                "AND json_extract(actual.value, '$.profile.profile_id') "
                "= json_extract(h.value, '$.profile.profile_id') "
                "AND actual.rowid > h.rowid "
                "AND json_type(actual.value, '$.temporary') IS 'true' "
                "AND json_type(actual.value, '$.preview') IS 'false'"
                ")) ORDER BY h.rowid DESC LIMIT 200",
                (before, before, include_consumed_previews),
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

        # Include old per-profile reviews retained outside the global page. The
        # union is bounded at 200 + 128, including with a preexisting backlog.
        history = self._history("", include_consumed_previews=True)
        runs = {r.run_id: r for r in (*history, *self.latest())}
        # Long-running temporary jobs can outlive an entire history page.
        with self.connect() as db:
            older = db.execute(
                "SELECT id,value FROM history WHERE rowid NOT IN "
                "(SELECT rowid FROM history ORDER BY rowid DESC LIMIT 200) "
                "AND json_extract(value,'$.state') IN ('running','cancelling') LIMIT 9"
            ).fetchall()
        if len(older) > 8:
            raise OperationError(Issue.STATE_STORAGE)
        for key, payload in older:
            active = decode(payload, run=True)
            if not isinstance(active, TransferRun) or active.run_id != key:
                raise OperationError(Issue.STATE_STORAGE)
            runs[key] = active
        for run in runs.values():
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
        # Apply the same retention to existing histories even without a new run.
        with self.connect() as db:
            db.execute(_PRUNE_HISTORY)
