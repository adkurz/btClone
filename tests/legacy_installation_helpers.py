"""Create historical journal fixtures independently of the production reader."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from btclone.domain.installation import InstallRecord
from btclone.infrastructure.paths import prepare_directory


def create_legacy_journal(
    directory: Path,
    *,
    records: tuple[InstallRecord, ...] = (),
    run_payload: str | None = None,
) -> Path:
    """Write the legacy schema exclusively in disposable test storage.

    Run payloads deliberately remain opaque so tests can prove that startup
    preserves unknown or malformed installer intent without interpreting it.
    """
    prepare_directory(directory)
    path = directory / "dependency-installations.sqlite3"
    path.touch(exist_ok=False)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("PRAGMA application_id=0x52434932")
        connection.execute("PRAGMA user_version=1")
        connection.execute(
            "CREATE TABLE records (dependency TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE runs (id TEXT PRIMARY KEY, payload TEXT NOT NULL, terminal INTEGER NOT NULL)"
        )
        connection.executemany(
            "INSERT INTO records VALUES(?,?)",
            [
                (record.dependency.value, json.dumps(asdict(record)))
                for record in records
            ],
        )
        if run_payload is not None:
            connection.execute(
                "INSERT INTO runs VALUES('legacy-run',?,0)", (run_payload,)
            )
    return path
