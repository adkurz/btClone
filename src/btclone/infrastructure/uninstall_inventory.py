"""Read recorded configuration and mount-cache locations from application state."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path
from uuid import UUID

from btclone.domain.configuration import CredentialReference
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import target_path
from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT
from btclone.infrastructure.config_repository import binding_from
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.mount_store import decode
from btclone.infrastructure.owned_files import held_directory
from btclone.infrastructure.paths import verify_leaf


@contextmanager
def _database(
    path: Path, app_id: int, versions: set[int], *, for_cleanup: bool = True
) -> Generator[sqlite3.Connection | None]:
    # Keep the stricter directory guard for callers that will remove files.
    with held_directory(path.parent) if for_cleanup else nullcontext():
        verify_leaf(path)
        try:
            size = path.stat().st_size
        except FileNotFoundError:
            yield None
            return
        if for_cleanup and size > CONFIG_SIZE_LIMIT:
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
) -> tuple[set[tuple[Path, Path]], set[CredentialReference]]:
    """Read configured paths, their last observed targets and owned credentials."""
    paths: set[tuple[Path, Path]] = set()
    references: set[CredentialReference] = set()

    def add_binding(data: dict[str, object]) -> None:
        binding = binding_from(data)
        paths.add((Path(binding.path), Path(binding.observation.target)))
        if binding.credential and binding.credential.namespace == namespace:
            references.add(binding.credential)

    with _database(state / "configurations.sqlite3", 1380142387, {1, 2}) as db:
        if db is None:
            return paths, references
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
        if len(references) > 1000:
            raise OperationError(Issue.CLEANUP)
    return paths, references


def current_configuration_targets(
    configured: set[tuple[Path, Path]],
) -> dict[Path, Path]:
    """Resolve registered paths before deleting anything, without unlocking files."""
    targets = {}
    for path in {path for path, _ in configured}:
        try:
            targets[path] = target_path(path)
        except OperationError as exc:
            if exc.issue != Issue.CONFIG_MISSING:
                raise
    return targets


def cache_leaf(value: str) -> Path:
    """Validate a local cache path with the generated configuration/profile suffix."""
    path = _recorded_cache_path(value)
    local_absolute(value)
    if any(part.endswith((" ", ".")) for part in path.parts[1:]):
        raise OperationError(Issue.CLEANUP)
    return path


def _recorded_cache_path(value: str) -> Path:
    """Parse a cache record without requiring its drive to be present."""
    if not isinstance(value, str) or len(value) > 4096:
        raise OperationError(Issue.CLEANUP)
    path = Path(value)
    if (
        not path.is_absolute()
        or any(ord(char) < 32 for char in value)
        or any(str(UUID(part)) != part for part in (path.parent.name, path.name))
    ):
        raise OperationError(Issue.CLEANUP)
    return path


def mount_cache_inventory(state: Path) -> set[Path]:
    """Collect and validate the full inventory before removing any caches."""
    return set(iter_mount_cache_paths(state, for_cleanup=True))


def iter_mount_cache_paths(
    state: Path, *, for_cleanup: bool = False
) -> Generator[Path]:
    """Read saved profiles, retained runs and historical custom cache locations.

    Transfer checks need recorded names even for unplugged drives. Cleanup
    callers additionally require that the paths are valid for local removal.
    """
    parse_path = cache_leaf if for_cleanup else _recorded_cache_path
    with _database(
        state / "mounts.sqlite3", 1112818510, {1, 2}, for_cleanup=for_cleanup
    ) as db:
        if db is None:
            return
        db.execute("BEGIN")  # Profiles, runs and history belong to one snapshot.
        profiles = db.execute("SELECT id,value FROM profiles LIMIT 129").fetchall()
        runs = dict(db.execute("SELECT id,cache FROM runs LIMIT 129"))
        if len(profiles) > 128 or len(runs) > 128:
            raise OperationError(Issue.CLEANUP)
        for identity, value in profiles:
            profile = decode(value)
            if identity != profile.profile_id:
                raise OperationError(Issue.CLEANUP)
            if for_cleanup:
                yield state / "mount-cache" / profile.config_id / identity
            if profile.cache_root:
                yield parse_path(
                    str(Path(profile.cache_root) / profile.config_id / identity)
                )
            if (value := runs.pop(identity, None)) is not None:
                path = parse_path(value)
                if (path.parent.name, path.name) != (profile.config_id, identity):
                    raise OperationError(Issue.CLEANUP)
                yield path
        if runs:
            raise OperationError(Issue.CLEANUP)
        if db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='cache_locations'"
        ).fetchone():
            for index, (value,) in enumerate(
                db.execute("SELECT path FROM cache_locations")
            ):
                if for_cleanup and index >= 8192:
                    raise OperationError(Issue.CLEANUP)
                yield parse_path(value)
