"""Oldest-first retention of owned configuration copies and closed journals.

Call with the repository's write transaction held. Delete verified files before
their metadata; a crash/rollback can leave a missing old file, which is safe to
retry. Never forget metadata after an uncertain deletion or touch live/pending
paths, external files, links or unexpected directory children.
"""

import json
import sqlite3
from pathlib import Path
from uuid import UUID

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.owned_files import dispose_leaf

BACKUP_LIMIT = 100
HISTORY_LIMIT = 1000
# Leave space for live identities, backups and a complete in-flight journal.
HISTORY_BYTES = 8 * 1024 * 1024


def protected_paths(connection: sqlite3.Connection) -> set[Path]:
    """Collect configuration sources, resolved targets and recovery paths."""
    paths: set[Path] = set()
    for (value,) in connection.execute(
        "SELECT value FROM active UNION ALL SELECT value FROM identities"
    ):
        binding = json.loads(value)
        paths.update((Path(binding["path"]), Path(binding["observation"]["target"])))
    for (value,) in connection.execute("SELECT value FROM pending"):
        pending = json.loads(value)
        if pending["candidate"] != "":
            paths.add(Path(pending["candidate"]))
        for binding in (pending["before"], pending["after"]):
            if binding:
                paths.update(
                    (Path(binding["path"]), Path(binding["observation"]["target"]))
                )
    return paths


def _remove(path: Path, sha256: str) -> None:
    if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
        raise OperationError(Issue.CONFIG_INVALID)
    try:
        path.lstat()
    except FileNotFoundError:
        return  # A previous deletion may have preceded a crash/SQL rollback.
    except OSError as exc:
        raise OperationError(Issue.CLEANUP) from exc
    dispose_leaf(path, expected_sha256=sha256)


def prune_backups(
    connection: sqlite3.Connection, directory: Path, preserve: Path | None = None
) -> None:
    """Keep the newest 100 backups across bindings, including the new copy."""
    rows = connection.execute(
        "SELECT id,value FROM backups ORDER BY rowid ASC"
    ).fetchall()
    excess = len(rows) - BACKUP_LIMIT
    if excess <= 0:
        return
    if connection.execute("SELECT 1 FROM pending").fetchone():
        raise OperationError(Issue.CONFIG_RECOVERY)
    protected = protected_paths(connection)
    if preserve is not None:
        protected.add(preserve)
    for identity, value in rows[:-1]:
        if excess <= 0:
            break
        data = json.loads(value)
        config_id = str(UUID(data["binding"]["config_id"]))
        expected = directory / "config-backups" / config_id / f"{UUID(identity)}.conf"
        path = Path(data["path"])
        if path != expected:
            raise OperationError(Issue.CONFIG_INVALID)
        if path in protected:
            continue
        _remove(path, data["sha256"])
        connection.execute("DELETE FROM backups WHERE id=?", (identity,))
        excess -= 1
    if excess:
        raise OperationError(Issue.CONFIG_RECOVERY)


def prune_history(
    connection: sqlite3.Connection, directory: Path, incoming: str
) -> None:
    """Reserve room for one journal without pruning the pending transaction.

    Large identity snapshots can hit the database's byte bound before the count
    limit. Retain fewer closed journals then, always making room for the newest.
    The caller archives/inserts the incoming journal in this same transaction.
    """
    rows = connection.execute(
        "SELECT id,value FROM history ORDER BY rowid ASC"
    ).fetchall()
    count = len(rows) + 1
    size = sum(len(value.encode("utf-8")) for _, value in rows) + len(
        incoming.encode("utf-8")
    )
    protected = protected_paths(connection)
    candidate = json.loads(incoming)["candidate"]
    if candidate != "":
        protected.add(Path(candidate))
    for identity, value in rows:
        if count <= HISTORY_LIMIT and size <= HISTORY_BYTES:
            break
        data = json.loads(value)
        path = Path(data["candidate"])
        operation = str(UUID(data["operation_id"]))
        root = directory / "config-transactions"
        owned = (
            root / operation / "candidate.conf",
            root / "remote-drafts" / operation / "candidate.conf",
        )
        if path in owned and path not in protected:
            _remove(path, data["candidate_hash"])
            # Empty operation directories carry no further recovery material.
            # Preserve unrecognized children instead of recursively removing them.
            try:
                if path.parent.is_dir() and not any(path.parent.iterdir()):
                    dispose_leaf(path.parent, directory=True)
            except OSError as exc:
                raise OperationError(Issue.CLEANUP) from exc
        connection.execute("DELETE FROM history WHERE id=?", (identity,))
        count -= 1
        size -= len(value.encode("utf-8"))
