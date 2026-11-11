"""Read the exact credential references and cache locations before uninstall."""

import json
import sqlite3
from collections.abc import Collection, Generator
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID

from btclone.domain.configuration import ConfigSourceMode, CredentialReference
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT
from btclone.infrastructure.config_repository import binding_from
from btclone.infrastructure.config_schema import (
    CONFIG_DATABASE_ID,
    CONFIG_DATABASE_VERSIONS,
)
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.mount_store import decode
from btclone.infrastructure.owned_files import held_directory
from btclone.infrastructure.paths import verify_leaf


@contextmanager
def _database(
    path: Path, app_id: int, versions: Collection[int]
) -> Generator[sqlite3.Connection | None]:
    # No store constructors, migrations, or new databases during removal.
    with held_directory(path.parent):
        verify_leaf(path)
        try:
            size = path.stat().st_size
        except FileNotFoundError:
            yield None
            return
        if size > CONFIG_SIZE_LIMIT:
            raise OperationError(Issue.CLEANUP)
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024 * 1024)
            if (
                db.execute("PRAGMA application_id").fetchone()[0] != app_id
                or db.execute("PRAGMA user_version").fetchone()[0] not in versions
            ):
                raise OperationError(Issue.CLEANUP)
            yield db


def configuration_inventory(
    state: Path, namespace: str
) -> tuple[set[Path], set[CredentialReference]]:
    """Keep external bindings and only remove referenced entries in our namespace."""
    protected: set[Path] = set()
    references: set[CredentialReference] = set()

    def add_binding(data: dict[str, object] | None) -> None:
        if data is None:
            return
        binding = binding_from(data)
        if binding.source != ConfigSourceMode.MANAGED_PRIVATE:
            protected.update((Path(binding.path), Path(binding.observation.target)))
        if binding.credential and binding.credential.namespace == namespace:
            references.add(binding.credential)

    with _database(
        state / "configurations.sqlite3", CONFIG_DATABASE_ID, CONFIG_DATABASE_VERSIONS
    ) as db:
        if db is None:
            return protected, references
        rows = db.execute("SELECT service,value FROM credentials LIMIT 1001").fetchall()
        if len(rows) > 1000:
            raise OperationError(Issue.CLEANUP)
        for service, value in rows:
            reference = CredentialReference(**json.loads(value))
            if service != reference.service:
                raise OperationError(Issue.CLEANUP)
            if reference.namespace == namespace:
                references.add(reference)
        bindings = db.execute(
            "SELECT value FROM identities UNION ALL SELECT value FROM active LIMIT 8193"
        ).fetchall()
        backups = db.execute("SELECT value FROM backups LIMIT 8193").fetchall()
        if max(len(bindings), len(backups)) > 8192:
            raise OperationError(Issue.CLEANUP)
        for (value,) in bindings:
            add_binding(json.loads(value))
        for (value,) in backups:
            add_binding(json.loads(value)["binding"])
        pending = db.execute("SELECT value FROM pending WHERE id=1").fetchone()
        if pending:
            record = json.loads(pending[0])
            add_binding(record["before"])
            add_binding(record["after"])
        if len(references) > 1000:
            raise OperationError(Issue.CLEANUP)
    return protected, references


def cache_leaf(value: str) -> Path:
    """Validate a local cache path with the generated configuration/profile suffix."""
    if not isinstance(value, str) or len(value) > 4096:
        raise OperationError(Issue.CLEANUP)
    path = local_absolute(value)
    if any(part.endswith((" ", ".")) for part in path.parts[1:]) or any(
        str(UUID(part)) != part for part in (path.parent.name, path.name)
    ):
        raise OperationError(Issue.CLEANUP)
    return path


def mount_cache_inventory(state: Path) -> set[Path]:
    """Read older profile/run records plus new durable custom-cache locations."""
    caches: set[Path] = set()
    with _database(state / "mounts.sqlite3", 1112818510, {1, 2}) as db:
        if db is None:
            return caches
        profiles = db.execute("SELECT id,value FROM profiles LIMIT 129").fetchall()
        runs = dict(db.execute("SELECT id,cache FROM runs LIMIT 129"))
        if len(profiles) > 128 or len(runs) > 128:
            raise OperationError(Issue.CLEANUP)
        for identity, value in profiles:
            profile = decode(value)
            if identity != profile.profile_id:
                raise OperationError(Issue.CLEANUP)
            caches.add(state / "mount-cache" / profile.config_id / identity)
            if profile.cache_root:
                caches.add(
                    cache_leaf(
                        str(Path(profile.cache_root) / profile.config_id / identity)
                    )
                )
            if (value := runs.pop(identity, None)) is not None:
                path = cache_leaf(value)
                if (path.parent.name, path.name) != (profile.config_id, identity):
                    raise OperationError(Issue.CLEANUP)
                caches.add(path)
        if runs:
            raise OperationError(Issue.CLEANUP)
        if db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='cache_locations'"
        ).fetchone():
            rows = db.execute("SELECT path FROM cache_locations LIMIT 8193").fetchall()
            if len(rows) > 8192:
                raise OperationError(Issue.CLEANUP)
            caches.update(cache_leaf(value) for (value,) in rows)
    return caches
