"""Nonsecret UUIDs stored in the binding database and committed with its journal."""

import re
import sqlite3
from uuid import UUID, uuid4

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import Remote
from rclone_manager.infrastructure.config_repository import ConfigRepository


def safe_backend(value: str) -> str:
    """Backend identifiers are public; malformed raw config values are not."""
    return value if re.fullmatch(r"[a-z][a-z0-9_ ]{0,127}", value) else ""


def write_identities(
    connection: sqlite3.Connection,
    config_id: str,
    updates: tuple[tuple[str, str, str], ...],
) -> None:
    if (
        len(updates) > 4096
        or len({r[0] for r in updates}) != len(updates)
        or len({r[1] for r in updates}) != len(updates)
    ):
        raise OperationError(Issue.STATE_STORAGE)
    for identity, name, backend in updates:
        if (
            str(UUID(identity)) != identity
            or not name
            or len(name) > 256
            or len(backend) > 128
        ):
            raise OperationError(Issue.STATE_STORAGE)
    connection.execute("DELETE FROM remotes WHERE config_id=?", (config_id,))
    connection.executemany(
        "INSERT INTO remotes VALUES(?,?,?,?)", [(config_id, *row) for row in updates]
    )


class RemoteRepository:
    def __init__(self, configurations: ConfigRepository) -> None:
        self.configurations = configurations

    def refresh(
        self, config_id: str, revision: str, definitions: dict[str, dict[str, str]]
    ) -> tuple[Remote, ...]:
        with self.configurations.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT remote_id,name,backend FROM remotes WHERE config_id=?",
                (config_id,),
            ).fetchall()
            prior = {row[1]: (row[0], row[2]) for row in rows}
            result = tuple(
                Remote(
                    config_id,
                    prior[name][0]
                    if name in prior
                    and prior[name][1] == safe_backend(fields.get("type", ""))
                    else str(uuid4()),
                    revision,
                    name,
                    safe_backend(fields.get("type", "")),
                )
                for name, fields in sorted(definitions.items())
            )
            write_identities(
                connection,
                config_id,
                tuple((r.remote_id, r.name, r.backend) for r in result),
            )
            return result

    def contains(self, remote: Remote) -> bool:
        with self.configurations.connect() as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM remotes WHERE config_id=? AND remote_id=? AND name=? AND backend=?",
                    (remote.config_id, remote.remote_id, remote.name, remote.backend),
                ).fetchone()
                is not None
            )
