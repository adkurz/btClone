"""Transactional nonsecret preferences; corruption is never silently reset."""

import json
import sqlite3
from dataclasses import asdict, replace
from pathlib import Path
from typing import cast

from rclone_manager.domain.models import (
    Assessment,
    Issue,
    Language,
    OperationError,
    Settings,
    State,
)
from rclone_manager.infrastructure.paths import prepare_directory, verify_leaf

APPLICATION_ID = 0x52434D31


class SqliteSettings:
    """Each call owns its connection; worker threads never share SQLite handles."""

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "settings.sqlite3"
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        verify_leaf(self.path)
        if self.path.exists() and self.path.stat().st_size > 8 * 1024 * 1024:
            raise OperationError(Issue.STATE_STORAGE)
        connection = sqlite3.connect(self.path, timeout=2.0)
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA synchronous=FULL")
        except sqlite3.Error:
            connection.close()
            raise
        return connection

    def _initialize(self) -> None:
        connection: sqlite3.Connection | None = None
        try:
            with self._connect() as connection:
                app_id = connection.execute("PRAGMA application_id").fetchone()[0]
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                tables = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
                if app_id == 0 and version == 0 and not tables:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        "CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK(id=1), "
                        "language TEXT NOT NULL, selected TEXT, revision INTEGER NOT NULL)"
                    )
                    connection.execute(
                        "INSERT INTO settings VALUES(1, 'system', NULL, 0)"
                    )
                    connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    connection.execute("PRAGMA user_version=1")
                elif app_id != APPLICATION_ID or version != 1:
                    raise OperationError(Issue.STATE_STORAGE)
                if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise OperationError(Issue.STATE_STORAGE)
        except sqlite3.Error as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()

    def load(self) -> Settings:
        connection: sqlite3.Connection | None = None
        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT language, selected, revision FROM settings WHERE id=1"
                ).fetchone()
                if row is None:
                    raise OperationError(Issue.STATE_STORAGE)
                selected = None
                if row[1] is not None:
                    if len(row[1]) > 65536:
                        raise OperationError(Issue.STATE_STORAGE)
                    data = cast(dict[str, str], json.loads(row[1]))
                    selected = Assessment(
                        state=State(data.pop("state")),
                        issue=Issue(data.pop("issue")),
                        **data,
                    )
                    if not Path(selected.path).is_absolute():
                        raise OperationError(Issue.STATE_STORAGE)
                return Settings(Language(row[0]), selected, int(row[2]))
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()

    def save(self, settings: Settings) -> Settings:
        connection: sqlite3.Connection | None = None
        try:
            selected = (
                json.dumps(asdict(settings.selected)) if settings.selected else None
            )
            with self._connect() as connection:
                cursor = connection.execute(
                    "UPDATE settings SET language=?, selected=?, revision=revision+1 "
                    "WHERE id=1 AND revision=?",
                    (settings.language.value, selected, settings.revision),
                )
                if cursor.rowcount != 1:
                    raise OperationError(Issue.STATE_STORAGE)
            return replace(settings, revision=settings.revision + 1)
        except sqlite3.Error as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if connection is not None:
                connection.close()
