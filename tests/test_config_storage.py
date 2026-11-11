"""Real SQLite capacity failures preserve readable bindings and complete journals."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from uuid import uuid4

import pytest

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
    PendingConfig,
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
    pending = PendingConfig(
        str(uuid4()),
        binding,
        binding,
        str(workspace / "candidate.conf"),
        binding.observation.sha256,
        "validated",
    )
    return repository, binding, pending


def history(repository):
    with repository.connect() as connection:
        return dict(connection.execute("SELECT id,value FROM history"))


def test_large_journals_cannot_commit_an_unreadable_database(storage, monkeypatch):
    """Keep retention under pressure independently of the production capacity."""
    monkeypatch.setattr(config_repository, "MAX_DATABASE_BYTES", 16 * 1024 * 1024)
    repository, binding, template = storage
    updates = tuple((str(uuid4()), str(i) + "x" * 115, "local") for i in range(4096))
    retained = {}
    for _ in range(50):
        pending = replace(template, operation_id=str(uuid4()), remote_updates=updates)
        repository.begin(pending)
        repository.save(binding, binding, clear_pending=True)
        retained[pending.operation_id] = encode(pending)
        assert repository.path.stat().st_size <= 16 * 1024 * 1024
    reopened = ConfigRepository(repository.directory)
    actual = history(reopened)
    assert reopened.active() == binding and reopened.pending() is None
    assert 0 < len(actual) < len(retained)
    assert list(actual) == list(retained)[-len(actual) :]
    assert all(actual[identity] == retained[identity] for identity in actual)
    assert repository.path.stat().st_size <= 16 * 1024 * 1024


@pytest.mark.parametrize("operation", ["save", "abandon"])
def test_complete_journal_moves_without_space_for_another_copy(
    storage, monkeypatch, operation
):
    repository, binding, template = storage
    updates = tuple((str(uuid4()), str(i) + "x" * 115, "local") for i in range(512))
    with repository.connect() as connection:
        write_identities(connection, binding.config_id, updates)
    pending = replace(template, remote_updates=updates)
    repository.begin(pending)
    size = repository.path.stat().st_size
    monkeypatch.setattr(config_repository, "MAX_DATABASE_BYTES", size)
    if operation == "save":
        repository.save(binding, binding, clear_pending=True)
    else:
        repository.abandon()
    assert repository.path.stat().st_size == size
    reopened = ConfigRepository(repository.directory)
    assert reopened.active() == binding and reopened.pending() is None
    assert history(reopened) == {pending.operation_id: encode(pending)}
    with reopened.connect() as connection:
        assert set(
            connection.execute("SELECT remote_id,name,backend FROM remotes")
        ) == set(updates)


@pytest.mark.parametrize("operation", ["begin", "update", "identities"])
@pytest.mark.parametrize("page_size", [1024, 4096, 65536])
def test_actual_sqlite_capacity_rejects_growth_and_keeps_state_readable(
    workspace, monkeypatch, operation, page_size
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
    pending = PendingConfig(
        str(uuid4()),
        binding,
        binding,
        str(workspace / "candidate.conf"),
        binding.observation.sha256,
        "validated",
    )
    if operation == "update":
        repository.begin(pending)
    # Keep the existing schema and binding within the bound, but leave no room
    # for this valid, large identity set. Exercise SQLITE_FULL, not an injected exception.
    limit = max(512 * 1024, repository.path.stat().st_size)
    monkeypatch.setattr(config_repository, "MAX_DATABASE_BYTES", limit)
    updates = tuple((str(uuid4()), str(i) + "x" * 115, "local") for i in range(4096))
    with pytest.raises(OperationError) as failure:
        if operation == "begin":
            repository.begin(replace(pending, remote_updates=updates))
        elif operation == "update":
            repository.update(replace(pending, remote_updates=updates))
        else:
            with repository.connect() as connection:
                write_identities(connection, binding.config_id, updates)
    assert failure.value.issue == Issue.STATE_STORAGE
    assert isinstance(failure.value.__cause__, sqlite3.Error)
    assert failure.value.__cause__.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert repository.path.stat().st_size <= limit
    reopened = ConfigRepository(workspace)
    assert reopened.active() == binding
    assert reopened.pending() == (pending if operation == "update" else None)
    assert history(reopened) == {}
    assert external.read_bytes() == b""


def test_failed_finalization_rolls_back_binding_identities_and_retains_generation(
    storage, monkeypatch
):
    repository, binding, template = storage
    reference = CredentialReference.new(binding.config_id, "btClone-test-capacity")
    after = replace(
        binding,
        observation=replace(
            binding.observation, protection=ConfigProtectionMode.ENCRYPTED
        ),
        credential=reference,
    )
    updates = tuple((str(uuid4()), str(i) + "x" * 115, "local") for i in range(4096))
    pending = replace(template, after=after, phase="written", remote_updates=updates)
    repository.begin(pending)
    limit = repository.path.stat().st_size
    monkeypatch.setattr(config_repository, "MAX_DATABASE_BYTES", limit)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        repository.save(after, binding, clear_pending=True)
    reopened = ConfigRepository(repository.directory)
    assert reopened.active() == binding and reopened.pending() == pending
    assert reopened.reference_in_use(reference)
    assert history(reopened) == {}
    with reopened.connect() as connection:
        assert connection.execute("SELECT count(*) FROM remotes").fetchone()[0] == 0


@pytest.mark.parametrize("operation", ["save", "abandon"])
def test_archival_failure_restores_exact_pending_journal(storage, operation):
    repository, binding, pending = storage
    repository.begin(pending)
    retained = encode(replace(pending, phase="prepared"))
    with repository.connect() as connection:
        connection.execute(
            "INSERT INTO history VALUES(?,?)", (pending.operation_id, retained)
        )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        if operation == "save":
            repository.save(binding, binding, clear_pending=True)
        else:
            repository.abandon()
    reopened = ConfigRepository(repository.directory)
    assert reopened.active() == binding and reopened.pending() == pending
    assert history(reopened) == {pending.operation_id: retained}


def test_archival_capacity_failure_retains_recovery_until_space_is_available(
    storage, monkeypatch
):
    repository, binding, pending = storage
    older = replace(
        pending, operation_id=str(uuid4()), candidate=pending.candidate + "x" * 1800
    )
    retained = encode(older)
    with repository.connect() as connection:
        connection.execute(
            "INSERT INTO history VALUES(?,?)", (older.operation_id, retained)
        )
    repository.begin(pending)
    size = repository.path.stat().st_size
    with monkeypatch.context() as quota:
        quota.setattr(config_repository, "MAX_DATABASE_BYTES", size)
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE) as failure:
            repository.abandon()
        assert failure.value.__cause__.sqlite_errorcode == sqlite3.SQLITE_FULL
        reopened = ConfigRepository(repository.directory)
        assert reopened.active() == binding and reopened.pending() == pending
        assert history(reopened) == {older.operation_id: retained}
        assert repository.path.stat().st_size == size
    # Raising a quota is test-only; production never silently raises its bound.
    # A later explicit attempt may finish once capacity is actually available.
    repository.abandon()
    assert repository.pending() is None
    assert history(repository) == {
        older.operation_id: retained,
        pending.operation_id: encode(pending),
    }


def test_capacity_failure_during_v1_migration_preserves_schema_and_backup(
    storage, monkeypatch
):
    repository, binding, _ = storage
    with repository.connect() as connection:
        connection.execute("DROP TABLE webdav_command_trust")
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
    repository, binding, _ = storage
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
    assert reopened.active() == binding and reopened.pending() is None
    with reopened.connect() as connection:
        assert (
            connection.execute("SELECT length(payload) FROM capacity_probe").fetchone()[
                0
            ]
            == 17 * 1024 * 1024
        )
