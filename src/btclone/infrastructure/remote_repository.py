"""Nonsecret UUIDs stored in the binding database and committed with its journal."""

import sqlite3
from uuid import UUID, uuid4

from btclone.domain.configuration import RemoteMetadata
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Remote, safe_backend
from btclone.infrastructure.config_repository import ConfigRepository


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
    connection.execute(
        "DELETE FROM webdav_command_trust WHERE config_id=? AND NOT EXISTS "
        "(SELECT 1 FROM remotes WHERE remotes.config_id=webdav_command_trust.config_id "
        "AND remotes.remote_id=webdav_command_trust.remote_id AND backend='webdav')",
        (config_id,),
    )


class RemoteRepository:
    def __init__(self, configurations: ConfigRepository) -> None:
        self.configurations = configurations

    def refresh(
        self, config_id: str, revision: str, definitions: dict[str, dict[str, str]]
    ) -> tuple[Remote, ...]:
        return self.refresh_metadata(
            config_id,
            revision,
            tuple(
                RemoteMetadata(name, safe_backend(fields.get("type", "")))
                for name, fields in definitions.items()
            ),
        )

    def refresh_metadata(
        self, config_id: str, revision: str, metadata: tuple[RemoteMetadata, ...]
    ) -> tuple[Remote, ...]:
        """Reconcile identities from one fresh public view, without a second dump."""
        with self.configurations.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT remote_id,name,backend FROM remotes WHERE config_id=?",
                (config_id,),
            ).fetchall()
            prior = {row[1]: (row[0], row[2]) for row in rows}
            definitions = {
                remote.name: safe_backend(remote.backend) for remote in metadata
            }
            result = tuple(
                Remote(
                    config_id,
                    prior[name][0]
                    if name in prior and prior[name][1] == backend
                    else str(uuid4()),
                    revision,
                    name,
                    backend,
                )
                for name, backend in sorted(definitions.items())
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

    def command_trusted(self, remote: Remote, digest: str) -> bool:
        with self.configurations.connect() as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM webdav_command_trust WHERE config_id=? AND remote_id=? AND digest=?",
                    (remote.config_id, remote.remote_id, digest),
                ).fetchone()
                is not None
            )

    def set_command_trust(self, remote: Remote, digest: str, *, allow: bool) -> None:
        with self.configurations.connect() as connection:
            if allow:
                connection.execute(
                    "INSERT INTO webdav_command_trust VALUES(?,?,?) "
                    "ON CONFLICT(config_id,remote_id) DO UPDATE SET digest=excluded.digest",
                    (remote.config_id, remote.remote_id, digest),
                )
            else:
                connection.execute(
                    "DELETE FROM webdav_command_trust WHERE config_id=? AND remote_id=? AND digest=?",
                    (remote.config_id, remote.remote_id, digest),
                )
