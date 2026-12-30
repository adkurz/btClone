"""Initialize scheduling storage and preserve the original before upgrades."""

import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.paths import create_state_file

_SCHEMA_VERSION = 3
_APPLICATION_ID = 1112818515
_TIME_CLAIMS = (
    "CREATE TABLE time_claims ("
    "schedule TEXT NOT NULL REFERENCES schedules(id) ON DELETE CASCADE, "
    "key TEXT NOT NULL, PRIMARY KEY(schedule,key)) WITHOUT ROWID"
)


def _identity(db: sqlite3.Connection) -> tuple[int, int]:
    return (
        int(db.execute("PRAGMA user_version").fetchone()[0]),
        int(db.execute("PRAGMA application_id").fetchone()[0]),
    )


def prepare_schema(db: sqlite3.Connection, path: Path) -> None:
    """Create a fresh database or add durable keys without modifying v1 rows."""
    version, application = _identity(db)
    if (version, application) == (0, 0):
        db.execute("BEGIN IMMEDIATE")
        version, application = _identity(db)
        if (version, application) == (0, 0):
            _create_schema(db)
            version, application = _SCHEMA_VERSION, _APPLICATION_ID
        else:
            db.rollback()
    if application != _APPLICATION_ID or version not in {1, 2, _SCHEMA_VERSION}:
        raise OperationError(Issue.STATE_STORAGE)
    if version < _SCHEMA_VERSION:
        _migrate(db, path, version)
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise OperationError(Issue.STATE_STORAGE)
    db.execute("SELECT schedule,key FROM time_claims LIMIT 0")


def _create_schema(db: sqlite3.Connection) -> None:
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
        raise OperationError(Issue.STATE_STORAGE)
    db.execute("CREATE TABLE schedules (id TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute(
        "CREATE TABLE occurrences (schedule TEXT NOT NULL, key TEXT NOT NULL, "
        "value TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)), "
        "PRIMARY KEY(schedule,key))"
    )
    db.execute(
        "CREATE UNIQUE INDEX active_schedule ON occurrences(schedule) WHERE active=1"
    )
    db.execute(_TIME_CLAIMS)
    db.execute(f"PRAGMA application_id={_APPLICATION_ID}")
    db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")


def _migrate(db: sqlite3.Connection, path: Path, version: int) -> None:
    # Back up before taking a write transaction. Recheck the identity under
    # the write lock in case another opener completed the additive migration.
    # Keep the new receipt distinct from unrelated legacy schedules-v2-* files.
    prefix = "schedules-v1" if version == 1 else "schedules-v2-to-v3"
    backup = path.with_name(f"{prefix}-{uuid4().hex}.sqlite3.backup")
    create_state_file(backup)
    deadline = time.monotonic() + 10

    def progress(status: int, remaining: int, total: int) -> None:
        if time.monotonic() >= deadline:
            raise OperationError(Issue.STATE_STORAGE)

    with closing(sqlite3.connect(backup, timeout=2)) as destination:
        db.backup(destination, pages=128, progress=progress, sleep=0.01)
        if (
            _identity(destination)
            not in {
                (version, _APPLICATION_ID),
                (_SCHEMA_VERSION, _APPLICATION_ID),
            }
            or destination.execute("PRAGMA quick_check").fetchone()[0] != "ok"
        ):
            raise OperationError(Issue.STATE_STORAGE)
    db.execute("BEGIN IMMEDIATE")
    identity = _identity(db)
    if identity == (_SCHEMA_VERSION, _APPLICATION_ID):
        return
    if identity != (version, _APPLICATION_ID):
        raise OperationError(Issue.STATE_STORAGE)
    if version == 1:
        db.execute(_TIME_CLAIMS)
        db.execute(
            "INSERT INTO time_claims (schedule,key) "
            "SELECT o.schedule,o.key FROM occurrences o JOIN schedules s ON s.id=o.schedule "
            "WHERE substr(o.key,1,5)='time:'"
        )
    db.execute("DROP INDEX single_active")
    db.execute(
        "CREATE UNIQUE INDEX active_schedule ON occurrences(schedule) WHERE active=1"
    )
    db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
