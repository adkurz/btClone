"""Independent nonsecret binding, backup and recovery journal; schema v2."""

import json
import sqlite3
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from btclone.domain.configuration import (
    ConfigBackup,
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
    Observation,
    PendingConfig,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import observe_backup
from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT
from btclone.infrastructure.config_retention import (
    protected_paths,
    prune_backups,
    prune_history,
)
from btclone.infrastructure.owned_files import dispose_leaf, held_directory, owned_entry
from btclone.infrastructure.paths import (
    create_state_file,
    prepare_directory,
    verify_leaf,
)

MAX_DATABASE_BYTES = CONFIG_SIZE_LIMIT


def binding_from(value: dict[str, Any]) -> ConfigBinding:
    observation = value.pop("observation")
    observation["protection"] = ConfigProtectionMode(observation["protection"])
    reference = value.pop("credential")
    source = ConfigSourceMode(value.pop("source"))
    context = tuple((item[0], item[1]) for item in value.pop("location_context", ()))
    return ConfigBinding(
        **value,
        observation=Observation(**observation),
        credential=CredentialReference(**reference) if reference else None,
        source=source,
        location_context=context,
    )


def encode(value: ConfigBinding | ConfigBackup | PendingConfig) -> str:
    return json.dumps(asdict(value), ensure_ascii=True)


def backup_schema_v1(connection: sqlite3.Connection, directory: Path) -> Path:
    """Retain a consistent nonsecret recovery copy before an additive migration."""
    if len(tuple(directory.glob("configurations-v1-*.sqlite3.backup"))) >= 5:
        raise OperationError(Issue.STATE_STORAGE)
    path = directory / f"configurations-v1-{uuid4()}.sqlite3.backup"
    create_state_file(path)
    deadline = time.monotonic() + 10

    def progress(status: int, remaining: int, total: int) -> None:
        if time.monotonic() > deadline:
            raise OperationError(Issue.STATE_STORAGE)

    destination = sqlite3.connect(path, timeout=2)
    try:
        connection.backup(destination, pages=64, progress=progress, sleep=0.05)
        if (
            destination.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            or destination.execute("PRAGMA user_version").fetchone()[0] != 1
            or destination.execute("PRAGMA application_id").fetchone()[0] != 1380142387
        ):
            raise OperationError(Issue.STATE_STORAGE)
    finally:
        destination.close()
    return path


def _archive_pending(connection: sqlite3.Connection, directory: Path) -> None:
    """Move exact journal bytes atomically, reusing their occupied SQLite pages.

    Inserting before deleting needs a second payload's worth of free space.
    The caller's transaction restores pending if archival fails. Retention only
    prunes older closed journals, never the current recovery intent.
    """
    rows = connection.execute("SELECT value FROM pending WHERE id=1").fetchall()
    for (value,) in rows:
        prune_history(connection, directory, value)
    rows = connection.execute(
        "DELETE FROM pending WHERE id=1 RETURNING value"
    ).fetchall()
    for (value,) in rows:
        connection.execute(
            "INSERT INTO history VALUES(json_extract(?, '$.operation_id'), ?)",
            (value, value),
        )


class ConfigRepository:
    """Connections are call-owned; pending intent and active binding commit together."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.directory = directory
        self.path = directory / "configurations.sqlite3"
        with self.connect() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if not tables and not version and not app_id:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE active (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE pending (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE backups (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE identities (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE credentials (service TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE history (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                connection.execute("PRAGMA application_id=1380142387")
                connection.execute("PRAGMA user_version=1")
            elif version not in {1, 2} or app_id != 1380142387:
                raise OperationError(Issue.STATE_STORAGE)
            if version < 2:
                # Additive, transactional migration preserves all v1 records.
                if version == 1:
                    backup_schema_v1(connection, directory)
                    connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE remotes (config_id TEXT NOT NULL, remote_id TEXT NOT NULL, name TEXT NOT NULL, backend TEXT NOT NULL, PRIMARY KEY(config_id,remote_id), UNIQUE(config_id,name))"
                )
                connection.execute("PRAGMA user_version=2")
            if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        verify_leaf(self.path)
        if self.path.exists() and self.path.stat().st_size > MAX_DATABASE_BYTES:
            raise OperationError(Issue.STATE_STORAGE)
        connection = sqlite3.connect(self.path, timeout=2)
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA synchronous=FULL")
            # Enforce the opening bound inside SQLite too. SQLITE_FULL rolls
            # back a growing write instead of committing an unreadable database.
            # Use its actual page size, including existing schema-v1 databases.
            pages = (
                MAX_DATABASE_BYTES
                // connection.execute("PRAGMA page_size").fetchone()[0]
            )
            if (
                connection.execute(f"PRAGMA max_page_count={pages}").fetchone()[0]
                != pages
            ):
                raise OperationError(Issue.STATE_STORAGE)
            with connection:
                yield connection
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            connection.close()

    def active(self) -> ConfigBinding | None:
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM active WHERE id=1").fetchone()
            return binding_from(json.loads(row[0])) if row else None

    def identity(self, path: str) -> ConfigBinding | None:
        with self.connect() as connection:
            rows = connection.execute("SELECT value FROM identities").fetchall()
            if len(rows) > 100:
                raise OperationError(Issue.STATE_STORAGE)
            return next(
                (
                    item
                    for row in rows
                    if (item := binding_from(json.loads(row[0]))).path.casefold()
                    == path.casefold()
                ),
                None,
            )

    def save(
        self,
        binding: ConfigBinding,
        expected: ConfigBinding | None,
        *,
        clear_pending: bool = False,
    ) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT value FROM active WHERE id=1").fetchone()
            if (binding_from(json.loads(row[0])) if row else None) != expected:
                raise OperationError(Issue.CONFIG_CONFLICT)
            connection.execute(
                "INSERT OR REPLACE INTO active VALUES(1,?)", (encode(binding),)
            )
            connection.execute(
                "INSERT OR REPLACE INTO identities VALUES(?,?)",
                (binding.config_id, encode(binding)),
            )
            if (
                connection.execute("SELECT count(*) FROM identities").fetchone()[0]
                > 100
            ):
                raise OperationError(Issue.STATE_STORAGE)
            if clear_pending:
                pending_row = connection.execute(
                    "SELECT value FROM pending WHERE id=1"
                ).fetchone()
                updates = (
                    json.loads(pending_row[0]).get("remote_updates")
                    if pending_row
                    else None
                )
                if updates is not None:
                    from btclone.infrastructure.remote_repository import (
                        write_identities,
                    )

                    write_identities(
                        connection,
                        binding.config_id,
                        tuple(tuple(row) for row in updates),
                    )
                _archive_pending(connection, self.directory)

    def pending(self) -> PendingConfig | None:
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM pending WHERE id=1").fetchone()
            if not row:
                return None
            data = json.loads(row[0])
            data["before"] = binding_from(data["before"]) if data["before"] else None
            data["after"] = binding_from(data["after"])
            if data.get("remote_updates") is not None:
                data["remote_updates"] = tuple(
                    tuple(row) for row in data["remote_updates"]
                )
            return PendingConfig(**data)

    def begin(self, pending: PendingConfig) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM pending").fetchone():
                raise OperationError(Issue.CONFIG_RECOVERY)
            prune_history(connection, self.directory, encode(pending))
            connection.execute("INSERT INTO pending VALUES(1,?)", (encode(pending),))

    def update(self, pending: PendingConfig) -> None:
        with self.connect() as connection:
            if (
                connection.execute(
                    "UPDATE pending SET value=? WHERE id=1", (encode(pending),)
                ).rowcount
                != 1
            ):
                raise OperationError(Issue.CONFIG_RECOVERY)

    def abandon(self) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            _archive_pending(connection, self.directory)

    def retain_reference(self, reference: CredentialReference) -> None:
        with self.connect() as connection:
            if (
                connection.execute("SELECT count(*) FROM credentials").fetchone()[0]
                >= 1000
            ):
                raise OperationError(Issue.CONFIG_RECOVERY)
            connection.execute(
                "INSERT OR IGNORE INTO credentials VALUES(?,?)",
                (reference.service, json.dumps(asdict(reference))),
            )

    def references(self) -> tuple[CredentialReference, ...]:
        with self.connect() as connection:
            return tuple(
                CredentialReference(**json.loads(row[0]))
                for row in connection.execute(
                    "SELECT value FROM credentials LIMIT 1000"
                )
            )

    def reference_in_use(self, reference: CredentialReference) -> bool:
        with self.connect() as connection:
            # Inactive identities and encrypted backups retain their generations.
            for row in connection.execute("SELECT value FROM identities"):
                if binding_from(json.loads(row[0])).credential == reference:
                    return True
            for row in connection.execute("SELECT value FROM backups"):
                if binding_from(json.loads(row[0])["binding"]).credential == reference:
                    return True
            row = connection.execute("SELECT value FROM pending WHERE id=1").fetchone()
            if row:
                pending = json.loads(row[0])
                if (
                    binding_from(pending["after"]).credential == reference
                    or pending["before"]
                    and binding_from(pending["before"]).credential == reference
                ):
                    return True
            return False

    def forget_reference(self, reference: CredentialReference) -> None:
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM credentials WHERE service=?", (reference.service,)
            )

    def delete_backup(self, backup: ConfigBackup) -> None:
        """Remove a verified backup or finish removing its metadata after a retry."""
        path = Path(backup.path)
        try:
            expected = (
                self.directory
                / "config-backups"
                / str(UUID(backup.binding.config_id))
                / f"{UUID(backup.backup_id)}.conf"
            )
        except ValueError as exc:
            raise OperationError(Issue.CONFIG_INVALID) from exc
        if path != expected:
            raise OperationError(Issue.CONFIG_INVALID)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if path in protected_paths(connection):
                raise OperationError(Issue.BACKUP_IN_USE)
            if (
                connection.execute(
                    "DELETE FROM backups WHERE id=? AND value=?",
                    (backup.backup_id, encode(backup)),
                ).rowcount
                != 1
            ):
                raise OperationError(Issue.CONFIG_CONFLICT)
            # A previous deletion can remove the file before SQLite commits.
            # Check absence without following links, inside the protected transaction.
            with held_directory(path.parent):
                if owned_entry(path) is not None:
                    observe_backup(backup)
                    dispose_leaf(path, expected_sha256=backup.sha256)

    def rebind_backup(
        self, backup: ConfigBackup, reference: CredentialReference
    ) -> ConfigBackup:
        from dataclasses import replace

        if (
            reference.config_id != backup.binding.config_id
            or backup.binding.observation.protection != ConfigProtectionMode.ENCRYPTED
        ):
            raise OperationError(Issue.CONFIG_INVALID)
        updated = replace(backup, binding=replace(backup.binding, credential=reference))
        with self.connect() as connection:
            if (
                connection.execute(
                    "UPDATE backups SET value=? WHERE id=? AND value=?",
                    (encode(updated), backup.backup_id, encode(backup)),
                ).rowcount
                != 1
            ):
                raise OperationError(Issue.CONFIG_CONFLICT)
        return updated

    def add_backup(self, backup: ConfigBackup, *, preserve: Path | None = None) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "INSERT INTO backups VALUES(?,?)", (backup.backup_id, encode(backup))
            )
            prune_backups(connection, self.directory, preserve)

    def backups(self) -> tuple[ConfigBackup, ...]:
        with self.connect() as connection:
            result: list[ConfigBackup] = []
            for row in connection.execute(
                "SELECT value FROM backups ORDER BY rowid DESC LIMIT 100"
            ):
                data = json.loads(row[0])
                data["binding"] = binding_from(data["binding"])
                result.append(ConfigBackup(**data))
            return tuple(result)
