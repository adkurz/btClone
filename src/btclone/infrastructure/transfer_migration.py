"""Backed-up additive transfer-history indexing; never rewrite run payloads."""

import sqlite3
import time
from itertools import islice
from pathlib import Path
from uuid import uuid4

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import write_private

PROFILE_INDEX = "CREATE INDEX history_profile ON history(json_extract(value, '$.profile.profile_id'))"


def migrate(db: sqlite3.Connection, path: Path) -> None:
    """Preserve the complete v1 database before adding the profile lookup index.

    Backup and index construction have separate ten-second budgets. A failure
    leaves the original schema/data intact and retains the private backup.
    """
    if len(tuple(islice(path.parent.glob("transfers-v1-*.sqlite3.backup"), 5))) >= 5:
        raise OperationError(Issue.STATE_STORAGE)
    backup = path.with_name(f"transfers-v1-{uuid4()}.sqlite3.backup")
    write_private(backup, b"")
    destination = sqlite3.connect(backup, timeout=2)
    try:
        deadline = time.monotonic() + 10

        def progress(status: int, remaining: int, total: int) -> None:
            if time.monotonic() >= deadline:
                raise OperationError(Issue.STATE_STORAGE)

        db.backup(destination, pages=128, progress=progress, sleep=0.01)
        if (
            destination.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            or destination.execute("PRAGMA user_version").fetchone()[0] != 1
            or destination.execute("PRAGMA application_id").fetchone()[0] != 1112818516
        ):
            raise OperationError(Issue.STATE_STORAGE)
    finally:
        destination.close()
    deadline = time.monotonic() + 10
    db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10000)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute(PROFILE_INDEX)
        db.execute("PRAGMA user_version=2")
    finally:
        db.set_progress_handler(None, 0)
