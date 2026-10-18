"""Independent, bounded profile database; uncertain caches require manual recovery."""

import json
import re
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import cast

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import CacheMode, MountMode, MountProfile, VfsSettings
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.paths import prepare_directory, verify_leaf


def decode(value: str) -> MountProfile:
    try:
        if len(value) > 32768:
            raise ValueError
        raw = json.loads(value)
        settings = raw.pop("vfs")
        settings["cache_mode"] = CacheMode(settings["cache_mode"])
        raw["mode"] = MountMode(raw["mode"])
        return MountProfile(**raw, vfs=VfsSettings(**settings))
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


class MountStore:
    """Record intent before launch. Never automatically replay a prior launch."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "mounts.sqlite3"
        if not self.path.exists():
            write_private(self.path, b"")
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
                # Old runs remain intact but cannot acquire a guessed identity.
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
        value = json.dumps(asdict(profile))
        if len(value) > 32768:
            raise OperationError(Issue.MOUNT_INPUT)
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

    def delete(self, identity: str) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM runs WHERE id=?", (identity,)
            ).fetchone():
                raise OperationError(Issue.MOUNT_BUSY)
            connection.execute("DELETE FROM profiles WHERE id=?", (identity,))

    def previous(self, identity: str) -> tuple[str, str] | None:
        """Read retained launch locations without clearing uncertain intent."""
        with self.connect() as connection:
            row = connection.execute(
                "SELECT target,cache FROM runs WHERE id=?", (identity,)
            ).fetchone()
        if row is None:
            return None
        if any(not isinstance(v, str) or not v or len(v) > 4096 for v in row):
            raise OperationError(Issue.STATE_STORAGE)
        return row[0], row[1]

    def launch(
        self,
        identity: str,
        target: str,
        cache: str,
        *,
        fingerprint: str,
        recover: bool = False,
    ) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = connection.execute(
                "SELECT target,cache FROM runs WHERE id=?", (identity,)
            ).fetchone()
            if previous is not None or recover:
                if not recover or previous != (target, cache):
                    raise OperationError(Issue.MOUNT_RECOVERY)
                self.require_identity(identity, fingerprint, connection=connection)
                # Recovery keeps the original durable intent through preflight,
                # failed launches and another crash. Only a clean stop clears it.
                return
            connection.execute(
                "INSERT INTO runs VALUES (?,1,?,?)", (identity, target, cache)
            )
            if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
                raise OperationError(Issue.STATE_STORAGE)
            connection.execute(
                "INSERT INTO run_identity VALUES (?,?, '')", (identity, fingerprint)
            )

    def require_identity(
        self,
        identity: str,
        fingerprint: str,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> tuple[str, str] | None:
        """Legacy/mismatching inputs never authorize replay, even after review."""
        if connection is None:
            with self.connect() as current:
                return self.require_identity(identity, fingerprint, connection=current)
        row = connection.execute(
            "SELECT fingerprint,paths FROM run_identity WHERE id=?", (identity,)
        ).fetchone()
        if (
            not re.fullmatch(r"[0-9a-f]{64}", fingerprint)
            or row is None
            or row[0] != fingerprint
        ):
            raise OperationError(Issue.MOUNT_IDENTITY)
        if row[1] == "":
            return None
        try:
            if not isinstance(row[1], str) or len(row[1]) > 65536:
                raise ValueError
            raw: object = json.loads(row[1])
            if not isinstance(raw, list):
                raise ValueError
            paths = cast(list[object], raw)
            if len(paths) != 2 or any(
                not isinstance(p, str) or not p or len(p) > 4096 for p in paths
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
                "SELECT paths FROM run_identity WHERE id=?", (identity,)
            ).fetchone()
            if row is None or row[0] not in ("", value):
                raise OperationError(Issue.MOUNT_IDENTITY)
            if not row[0]:
                connection.execute(
                    "UPDATE run_identity SET paths=? WHERE id=?", (value, identity)
                )

    def stopped(self, identity: str) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM runs WHERE id=?", (identity,))

    def uncertain(self) -> tuple[str, ...]:
        with self.connect() as connection:
            return tuple(
                row[0] for row in connection.execute("SELECT id FROM runs LIMIT 129")
            )
