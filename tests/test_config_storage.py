"""Real SQLite capacity failures preserve readable configuration metadata."""

import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigSourceMode,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import config_repository
from btclone.infrastructure.config_files import observe, write_private
from btclone.infrastructure.config_repository import ConfigRepository, encode
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.remote_repository import write_identities


@pytest.fixture
def storage(workspace):
    prepare_directory(workspace)
    path = workspace / "external.conf"
    write_private(path, b"[local]\ntype = local\n")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        str(path),
        str(workspace),
        observe(path),
    )
    repository = ConfigRepository(workspace / "state")
    repository.save(binding, None)
    return repository, binding


@pytest.mark.parametrize("page_size", [1024, 4096, 65536])
def test_actual_sqlite_capacity_rejects_growth_and_keeps_state_readable(
    workspace, monkeypatch, page_size
):
    prepare_directory(workspace)
    path = workspace / "configurations.sqlite3"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(f"PRAGMA page_size={page_size}")
        connection.execute("VACUUM")
    repository = ConfigRepository(workspace)
    external = workspace / "source.conf"
    write_private(external, b"")
    binding = ConfigBinding(
        str(uuid4()),
        ConfigSourceMode.EXPLICIT_PATH,
        str(external),
        str(workspace),
        observe(external),
    )
    repository.save(binding, None)
    # Keep the existing schema and binding within the bound, but leave no room
    # for this valid, large identity set. Exercise SQLITE_FULL, not an injected exception.
    limit = max(512 * 1024, repository.path.stat().st_size)
    monkeypatch.setattr(config_repository, "MAX_DATABASE_BYTES", limit)
    updates = tuple((str(uuid4()), str(i) + "x" * 115, "local") for i in range(4096))
    with pytest.raises(OperationError) as failure, repository.connect() as connection:
        write_identities(connection, binding.config_id, updates)
    assert failure.value.issue == Issue.STATE_STORAGE
    assert isinstance(failure.value.__cause__, sqlite3.Error)
    assert failure.value.__cause__.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert repository.path.stat().st_size <= limit
    reopened = ConfigRepository(workspace)
    assert reopened.active() == binding
    with reopened.connect() as connection:
        assert connection.execute("SELECT count(*) FROM remotes").fetchone()[0] == 0
    assert external.read_bytes() == b""


def test_capacity_failure_during_v1_migration_preserves_schema_and_backup(
    storage, monkeypatch
):
    repository, binding = storage
    with repository.connect() as connection:
        connection.execute("DROP TABLE remotes")
        connection.execute("PRAGMA user_version=1")
    with closing(sqlite3.connect(repository.path)) as connection:
        connection.execute("VACUUM")
        assert connection.execute("PRAGMA freelist_count").fetchone()[0] == 0
    size = repository.path.stat().st_size
    with monkeypatch.context() as quota:
        quota.setattr(config_repository, "MAX_DATABASE_BYTES", size)
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE) as failure:
            ConfigRepository(repository.directory)
        assert failure.value.__cause__.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert repository.path.stat().st_size == size
    copies = tuple(repository.directory.glob("configurations-v1-*.sqlite3.backup"))
    assert len(copies) == 1
    for path in (repository.path, copies[0]):
        with closing(sqlite3.connect(path)) as connection:
            assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
            assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            assert connection.execute("SELECT value FROM active").fetchone()[
                0
            ] == encode(binding)
            assert not connection.execute(
                "SELECT name FROM sqlite_master WHERE name='remotes'"
            ).fetchall()
    assert ConfigRepository(repository.directory).active() == binding


def test_database_above_old_limit_reopens_with_256_mib_capacity(storage):
    repository, binding = storage
    with repository.connect() as connection:
        page_size = connection.execute("PRAGMA page_size").fetchone()[0]
        pages = connection.execute("PRAGMA max_page_count").fetchone()[0]
        assert pages * page_size == 256 * 1024 * 1024
        connection.execute("CREATE TABLE capacity_probe (payload BLOB NOT NULL)")
        connection.execute(
            "INSERT INTO capacity_probe VALUES(zeroblob(?))", (17 * 1024 * 1024,)
        )
    assert repository.path.stat().st_size > 16 * 1024 * 1024
    reopened = ConfigRepository(repository.directory)
    assert reopened.active() == binding
    with reopened.connect() as connection:
        assert (
            connection.execute("SELECT length(payload) FROM capacity_probe").fetchone()[
                0
            ]
            == 17 * 1024 * 1024
        )
