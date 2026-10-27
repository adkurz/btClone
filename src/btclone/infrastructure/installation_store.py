"""Legacy nonsecret installation metadata, retained for existing-path discovery."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import cast

from btclone.domain.installation import (
    Dependency,
    InstallRecord,
    InstallRun,
    Stage,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.paths import prepare_directory, verify_leaf

APP_ID = 0x52434932


class InstallationStore:
    def __init__(self, directory: Path, *, read_only: bool = False) -> None:
        """Read existing records without creating or reconciling installations.

        Writable access remains for legacy-format fixtures and recovery tools;
        the application opens an existing database read-only for discovery only.
        """
        self.read_only = read_only
        if not read_only:
            prepare_directory(directory)
        self.path = directory / "dependency-installations.sqlite3"
        with self.connection() as connection:
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if app_id == 0 and version == 0 and not tables and not read_only:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE records (dependency TEXT PRIMARY KEY, payload TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE runs (id TEXT PRIMARY KEY, payload TEXT NOT NULL, terminal INTEGER NOT NULL)"
                )
                connection.execute(f"PRAGMA application_id={APP_ID}")
                connection.execute("PRAGMA user_version=1")
            elif app_id != APP_ID or version != 1:
                raise OperationError(Issue.STATE_STORAGE)
            if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)

    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection]:
        connection = None
        try:
            verify_leaf(self.path)
            if self.path.exists() and self.path.stat().st_size > 8 * 1024 * 1024:
                raise OperationError(Issue.STATE_STORAGE)
            connection = sqlite3.connect(
                self.path.as_uri() + "?mode=ro" if self.read_only else self.path,
                timeout=2,
                uri=self.read_only,
            )
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA synchronous=FULL")
            with connection:
                yield connection
        except (sqlite3.Error, OSError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()

    def records(self) -> tuple[InstallRecord, ...]:
        try:
            with self.connection() as connection:
                rows = connection.execute(
                    "SELECT payload FROM records LIMIT 3"
                ).fetchall()
            result: list[InstallRecord] = []
            for row in rows:
                data = cast(dict[str, str], json.loads(row[0]))
                if not all(
                    type(value) is str and len(value) <= 32768
                    for value in data.values()
                ):
                    raise ValueError("record types")
                result.append(
                    InstallRecord(dependency=Dependency(data.pop("dependency")), **data)
                )
            if len(result) > 2:
                raise ValueError("record bound")
            return tuple(result)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc

    def runs(self) -> tuple[InstallRun, ...]:
        try:
            with self.connection() as connection:
                rows = connection.execute(
                    "SELECT payload FROM runs WHERE terminal=0 LIMIT 17"
                ).fetchall()
            result: list[InstallRun] = []
            for row in rows:
                data = cast(dict[str, object], json.loads(row[0]))
                dependency = Dependency(cast(str, data.pop("dependency")))
                stage = Stage(cast(str, data.pop("stage")))
                pid = cast(int, data.pop("pid"))
                if (
                    type(pid) is not int
                    or not 0 <= pid <= 0xFFFFFFFF
                    or not all(
                        isinstance(value, str) and len(value) <= 32768
                        for value in data.values()
                    )
                ):
                    raise ValueError("run types")
                result.append(
                    InstallRun(
                        dependency=dependency,
                        stage=stage,
                        pid=pid,
                        **cast(dict[str, str], data),
                    )
                )
            if len(result) > 16:
                raise ValueError("pending bound")
            return tuple(result)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc

    def save_run(self, run: InstallRun) -> None:
        terminal = int(
            run.stage
            in {Stage.READY, Stage.CANCELLED, Stage.FAILED, Stage.RESTART_REQUIRED}
        )
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            exists = connection.execute(
                "SELECT 1 FROM runs WHERE id=?", (run.id,)
            ).fetchone()
            if (
                exists is None
                and connection.execute(
                    "SELECT 1 FROM runs WHERE terminal=0 LIMIT 1"
                ).fetchone()
            ):
                raise OperationError(Issue.OUTCOME_UNKNOWN)
            connection.execute(
                "INSERT INTO runs VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, terminal=excluded.terminal",
                (run.id, json.dumps(asdict(run)), terminal),
            )
            # Retain every uncertain run; bound only terminal metadata history.
            connection.execute(
                "DELETE FROM runs WHERE terminal=1 AND rowid NOT IN (SELECT rowid FROM runs WHERE terminal=1 ORDER BY rowid DESC LIMIT 100)"
            )

    def finish(self, run: InstallRun, record: InstallRecord) -> None:
        if run.dependency != record.dependency:
            raise OperationError(Issue.STATE_STORAGE)
        with self.connection() as connection:
            connection.execute(
                "INSERT INTO records VALUES(?,?) ON CONFLICT(dependency) DO UPDATE SET payload=excluded.payload",
                (record.dependency.value, json.dumps(asdict(record))),
            )
            updated = connection.execute(
                "UPDATE runs SET payload=?,terminal=1 WHERE id=?",
                (json.dumps(asdict(run)), run.id),
            )
            if updated.rowcount != 1:
                raise OperationError(Issue.STATE_STORAGE)
