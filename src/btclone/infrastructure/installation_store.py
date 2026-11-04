"""Legacy nonsecret installation metadata, retained for existing-path discovery."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

from btclone.domain.installation import (
    Dependency,
    InstallRecord,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.paths import verify_leaf

APP_ID = 0x52434932


class InstallationStore:
    """Read bounded discovery hints without changing historical installation data."""

    def __init__(self, directory: Path) -> None:
        self.path = directory / "dependency-installations.sqlite3"
        with self._connection() as connection:
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if app_id != APP_ID or version != 1:
                raise OperationError(Issue.STATE_STORAGE)
            if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection]:
        connection = None
        try:
            verify_leaf(self.path)
            if self.path.exists() and self.path.stat().st_size > 8 * 1024 * 1024:
                raise OperationError(Issue.STATE_STORAGE)
            connection = sqlite3.connect(
                self.path.as_uri() + "?mode=ro",
                timeout=2,
                uri=True,
            )
            connection.execute("PRAGMA query_only=ON")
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
        """Return validated path hints; pending installer runs are never interpreted."""
        try:
            with self._connection() as connection:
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
