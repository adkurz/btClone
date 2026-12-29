"""Recoverable preferences upgrades; retain the original database backup."""

import sqlite3
import time
from pathlib import Path
from uuid import uuid4

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.paths import create_state_file

SCHEMA_VERSION = 9


def add_transfer_settings(connection: sqlite3.Connection) -> None:
    connection.execute(
        "ALTER TABLE settings ADD COLUMN transfer_jobs INTEGER NOT NULL DEFAULT 1 CHECK(transfer_jobs BETWEEN 1 AND 8)"
    )
    connection.execute(
        "ALTER TABLE settings ADD COLUMN transfer_bandwidth INTEGER NOT NULL DEFAULT 0 CHECK(transfer_bandwidth>=0)"
    )
    connection.execute(
        "ALTER TABLE settings ADD COLUMN queue_pause_on_error INTEGER NOT NULL DEFAULT 0 CHECK(queue_pause_on_error IN (0,1))"
    )
    connection.execute(
        "ALTER TABLE settings ADD COLUMN queue_auto_resume INTEGER NOT NULL DEFAULT 0 CHECK(queue_auto_resume IN (0,1))"
    )


def migrate(connection: sqlite3.Connection, path: Path) -> None:
    """Back up the verified original before changing its schema transactionally."""
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if not 1 <= version < SCHEMA_VERSION:
        raise OperationError(Issue.STATE_STORAGE)
    backup = path.with_name(f"settings-v{version}-{uuid4().hex}.sqlite3")
    create_state_file(backup)
    destination = sqlite3.connect(backup)
    try:
        deadline = time.monotonic() + 3

        def progress(status: int, remaining: int, total: int) -> None:
            if time.monotonic() >= deadline:
                raise OperationError(Issue.STATE_STORAGE)

        connection.backup(destination, pages=128, progress=progress, sleep=0.01)
    finally:
        destination.close()
    connection.execute("BEGIN IMMEDIATE")
    if version == 1:
        connection.execute(
            "ALTER TABLE settings ADD COLUMN close_to_tray INTEGER NOT NULL DEFAULT 0 CHECK(close_to_tray IN (0,1))"
        )
    if version <= 2:
        connection.execute(
            "ALTER TABLE settings ADD COLUMN toggle_window_hotkey TEXT NOT NULL DEFAULT 'CTRL+SHIFT+ALT+C'"
        )
    if version <= 3:
        connection.execute(
            "ALTER TABLE settings ADD COLUMN size_unit TEXT NOT NULL DEFAULT 'automatic' "
            "CHECK(size_unit IN ('automatic','bytes','kb','mb','gb'))"
        )
    if version <= 4:
        connection.execute(
            "ALTER TABLE settings ADD COLUMN notifications TEXT NOT NULL DEFAULT 'errors' CHECK(notifications IN ('errors','all','quiet'))"
        )
    if version <= 5:
        connection.execute(
            "ALTER TABLE settings ADD COLUMN appearance TEXT NOT NULL DEFAULT 'system' CHECK(appearance IN ('system','light','dark'))"
        )
    if 2 <= version <= 6:
        connection.execute("ALTER TABLE settings DROP COLUMN login_startup")
    if version <= 7:
        connection.execute(
            "ALTER TABLE settings ADD COLUMN default_mount_parent TEXT NOT NULL DEFAULT ''"
        )
    add_transfer_settings(connection)
    connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
