"""Recoverable additive v1 preference migration; the original backup is retained."""

import sqlite3
import time
from pathlib import Path
from uuid import uuid4

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import write_private


def migrate(connection: sqlite3.Connection, path: Path) -> None:
    """Back up the verified original before changing its schema transactionally."""
    backup = path.with_name(f"settings-v1-{uuid4().hex}.sqlite3")
    write_private(backup, b"")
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
    connection.execute(
        "ALTER TABLE settings ADD COLUMN login_startup INTEGER NOT NULL DEFAULT 0 CHECK(login_startup IN (0,1))"
    )
    connection.execute(
        "ALTER TABLE settings ADD COLUMN close_to_tray INTEGER NOT NULL DEFAULT 0 CHECK(close_to_tray IN (0,1))"
    )
    connection.execute("PRAGMA user_version=2")
