"""Independent, bounded profile database; uncertain caches require manual recovery."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from typing import cast

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import CacheMode, MountMode, MountProfile, VfsSettings
from btclone.domain.remote_directory import MAX_REMOTE_PATH
from btclone.infrastructure.paths import (
    create_state_file,
    prepare_directory,
    verify_leaf,
)

_RETAINED = 1
_REMOVING = 2
# ASCII JSON may encode a single non-BMP character as two six-character escapes.
_PROFILE_LIMIT = 32_768
_MAX_PROFILE_JSON = _PROFILE_LIMIT + 12 * MAX_REMOTE_PATH
# Rclone appends the remote root to the Windows VFS data and metadata paths.
MAX_VFS_PATH = 32_768
_MAX_VFS_JSON = 2 * 12 * MAX_VFS_PATH + len('["", ""]')


def _fits_profile(value: str, subpath: str) -> bool:
    # Preserve the original budget for all fields other than the remote path.
    return (
        len(value) <= _PROFILE_LIMIT
        or len(value) - (len(json.dumps(subpath)) - 2) <= _PROFILE_LIMIT
    )


def _encode(profile: MountProfile) -> str:
    value = json.dumps(asdict(profile))
    if not _fits_profile(value, profile.subpath):
        raise OperationError(Issue.MOUNT_INPUT)
    return value


def decode(value: str) -> MountProfile:
    try:
        if len(value) > _MAX_PROFILE_JSON:
            raise ValueError
        raw = json.loads(value)
        settings = raw.pop("vfs")
        if settings.get("cache_mode") is not None:
            settings["cache_mode"] = CacheMode(settings["cache_mode"])
        raw["mode"] = MountMode(raw["mode"])
        profile = MountProfile(**raw, vfs=VfsSettings(**settings))
        if not _fits_profile(value, profile.subpath):
            raise ValueError
        return profile
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OperationError,
        RecursionError,
    ) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


class MountStore:
    """Record intent before launch. Never automatically replay a prior launch."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "mounts.sqlite3"
        verify_leaf(self.path)
        if not self.path.exists():
            create_state_file(self.path)
        with self.connect() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if not version and not app_id and not tables:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE profiles (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE runs (id TEXT PRIMARY KEY REFERENCES profiles(id), uncertain INTEGER NOT NULL, target TEXT NOT NULL, cache TEXT NOT NULL)"
                )
                connection.execute("PRAGMA user_version=1")
                connection.execute("PRAGMA application_id=1112818510")
                version, app_id = 1, 1112818510
            if (version, app_id) == (1, 1112818510):
                # Keep v2 compatibility; the obsolete fingerprint is never read.
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE run_identity (id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE, fingerprint TEXT NOT NULL, paths TEXT NOT NULL)"
                )
                connection.execute("PRAGMA user_version=2")
            elif (version, app_id) != (2, 1112818510):
                raise OperationError(Issue.STATE_STORAGE)
            if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)
            if connection.execute("PRAGMA foreign_key_check").fetchone():
                raise OperationError(Issue.STATE_STORAGE)

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        verify_leaf(self.path)
        connection = None
        try:
            connection = sqlite3.connect(self.path, timeout=2)
            connection.execute("PRAGMA foreign_keys=ON")
            with connection:
                yield connection
        except sqlite3.Error as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()

    def profiles(self) -> tuple[MountProfile, ...]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT id,value FROM profiles ORDER BY id LIMIT 129"
            ).fetchall()
        if len(rows) > 128:
            raise OperationError(Issue.STATE_STORAGE)
        result = tuple(decode(row[1]) for row in rows)
        if any(
            item.profile_id != row[0] for item, row in zip(result, rows, strict=True)
        ):
            raise OperationError(Issue.STATE_STORAGE)
        return result

    def save(self, profile: MountProfile) -> None:
        value = _encode(profile)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            count = connection.execute(
                "SELECT COUNT(*) FROM profiles WHERE id!=?", (profile.profile_id,)
            ).fetchone()[0]
            if (
                count >= 128
                or connection.execute(
                    "SELECT 1 FROM runs WHERE id=?", (profile.profile_id,)
                ).fetchone()
            ):
                raise OperationError(Issue.MOUNT_BUSY)
            connection.execute(
                "INSERT OR REPLACE INTO profiles VALUES (?,?)",
                (profile.profile_id, value),
            )

    def set_automatic_recovery(self, identity: str, enabled: bool) -> None:
        """Change only the preference, including while a launch/cache is retained.

        Read under the write transaction: a stale GUI profile cannot overwrite
        newer VFS/target settings. UPDATE preserves all run and policy records.
        Legacy JSON without this optional field remains disabled until consent.
        """
        if type(enabled) is not bool:
            raise OperationError(Issue.MOUNT_INPUT)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT value FROM profiles WHERE id=?", (identity,)
            ).fetchone()
            if row is None:
                raise OperationError(Issue.MOUNT_INPUT)
            profile = decode(row[0])
            if profile.profile_id != identity:
                raise OperationError(Issue.STATE_STORAGE)
            value = _encode(replace(profile, automatic_recovery=enabled))
            connection.execute(
                "UPDATE profiles SET value=? WHERE id=?", (value, identity)
            )

    def delete(self, identity: str) -> None:
        """Delete an ordinary stopped profile."""
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM runs WHERE id=?", (identity,)
            ).fetchone():
                raise OperationError(Issue.MOUNT_BUSY)
            connection.execute("DELETE FROM profiles WHERE id=?", (identity,))

    def begin_removal(self, identity: str) -> None:
        """Disable resume durably before the caller deletes cache files."""
        with self.connect() as connection:
            updated = connection.execute(
                "UPDATE runs SET uncertain=? WHERE id=? AND uncertain IN (?,?)",
                (_REMOVING, identity, _RETAINED, _REMOVING),
            )
            if updated.rowcount != 1:
                raise OperationError(Issue.MOUNT_RECOVERY)

    def complete_removal(self, identity: str, *, keep_profile: bool = False) -> None:
        """Clear cache and launch records after deletion, optionally keeping the profile."""
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            removed = connection.execute(
                "DELETE FROM runs WHERE id=? AND uncertain=?", (identity, _REMOVING)
            )
            if removed.rowcount != 1 and (
                not keep_profile
                or connection.execute(
                    "SELECT 1 FROM runs WHERE id=?", (identity,)
                ).fetchone()
            ):
                raise OperationError(Issue.MOUNT_RECOVERY)
            if connection.execute(
                "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='cache_locations'"
            ).fetchone():
                suffix = "\\" + identity
                connection.execute(
                    "DELETE FROM cache_locations WHERE substr(replace(path, '/', char(92)), -?)=?",
                    (len(suffix), suffix),
                )
            if not keep_profile:
                connection.execute("DELETE FROM profiles WHERE id=?", (identity,))
            elif connection.execute(
                "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='recovery'"
            ).fetchone():
                connection.execute("DELETE FROM recovery WHERE id=?", (identity,))

    def previous(self, identity: str) -> tuple[str, str] | None:
        """Read retained launch locations without clearing uncertain intent."""
        run = self.retained(identity)
        return run[:2] if run is not None else None

    def retained(self, identity: str) -> tuple[str, str, bool] | None:
        """Read the original target, cache and whether cache removal has begun."""
        with self.connect() as connection:
            row = connection.execute(
                "SELECT target,cache,uncertain FROM runs WHERE id=?", (identity,)
            ).fetchone()
        if row is None:
            return None
        target, cache, status = row
        if status not in (_RETAINED, _REMOVING) or any(
            not isinstance(v, str) or not v or len(v) > 4096 for v in (target, cache)
        ):
            raise OperationError(Issue.STATE_STORAGE)
        return target, cache, status == _REMOVING

    def launch(
        self,
        identity: str,
        target: str,
        cache: str,
        *,
        recover: bool = False,
        remember_cache: bool = False,
    ) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = connection.execute(
                "SELECT target,cache,uncertain FROM runs WHERE id=?", (identity,)
            ).fetchone()
            if previous is not None and previous[2] == _REMOVING:
                raise OperationError(Issue.MOUNT_CACHE_REMOVAL)
            if previous is not None or recover:
                if (
                    not recover
                    or previous is None
                    or previous[1:] != (cache, _RETAINED)
                ):
                    raise OperationError(Issue.MOUNT_RECOVERY)
                connection.execute(
                    "UPDATE runs SET target=? WHERE id=?", (target, identity)
                )
            else:
                connection.execute(
                    "INSERT INTO runs VALUES (?,?,?,?)",
                    (identity, _RETAINED, target, cache),
                )
                connection.execute(
                    "INSERT INTO run_identity VALUES (?, '', '')", (identity,)
                )
            if remember_cache:
                # Keep the exact custom leaf even after a clean stop, profile
                # edit or removal. The uninstall purge owns this inventory.
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS cache_locations (path TEXT PRIMARY KEY)"
                )
                connection.execute(
                    "INSERT OR IGNORE INTO cache_locations VALUES (?)", (cache,)
                )

    def recorded_cache_paths(self, identity: str) -> tuple[str, str] | None:
        """Read optional rclone observations. Older runs need no invented history."""
        with self.connect() as connection:
            row = connection.execute(
                "SELECT paths FROM run_identity WHERE id=?", (identity,)
            ).fetchone()
        if row is None or row[0] == "":
            return None
        try:
            if not isinstance(row[0], str) or len(row[0]) > _MAX_VFS_JSON:
                raise ValueError
            raw: object = json.loads(row[0])
            if not isinstance(raw, list):
                raise ValueError
            paths = cast(list[object], raw)
            if len(paths) != 2 or any(
                not isinstance(p, str) or not p or len(p) > MAX_VFS_PATH for p in paths
            ):
                raise ValueError
            return cast(str, paths[0]), cast(str, paths[1])
        except (ValueError, TypeError, RecursionError) as exc:
            raise OperationError(Issue.MOUNT_IDENTITY) from exc

    def verify_cache_paths(self, identity: str, paths: tuple[str, str]) -> None:
        """Persist the first observed namespace, then refuse any replacement."""
        value = json.dumps(paths)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT run_identity.paths FROM runs LEFT JOIN run_identity USING(id) WHERE runs.id=?",
                (identity,),
            ).fetchone()
            if row is None or row[0] not in (None, "", value):
                raise OperationError(Issue.MOUNT_IDENTITY)
            if not row[0]:
                connection.execute(
                    "INSERT INTO run_identity VALUES (?, '', ?) ON CONFLICT(id) DO UPDATE SET paths=excluded.paths",
                    (identity, value),
                )

    def stopped(self, identity: str) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM runs WHERE id=?", (identity,))

    def uncertain(self) -> tuple[str, ...]:
        with self.connect() as connection:
            return tuple(
                row[0] for row in connection.execute("SELECT id FROM runs LIMIT 129")
            )
