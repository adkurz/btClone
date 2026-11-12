"""Bounded oldest-first retention with real isolated SQLite and Windows files."""

import sqlite3
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
import test_config_storage
from transfer_link_helpers import junction

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import config_retention
from btclone.infrastructure.config_files import digest, observe, write_private
from btclone.infrastructure.config_repository import ConfigRepository, encode
from btclone.infrastructure.paths import prepare_private_directory


@pytest.fixture(name="storage")
def retention_storage(workspace):
    return test_config_storage.storage.__wrapped__(workspace)


def private_stage(repository, identity, remote=False):
    root = repository.directory / "config-transactions"
    prepare_private_directory(root)
    if remote:
        root /= "remote-drafts"
        prepare_private_directory(root)
    stage = root / identity
    prepare_private_directory(stage)
    return stage


def history(repository):
    with repository.connect() as connection:
        return dict(connection.execute("SELECT id,value FROM history ORDER BY rowid"))


def fill_history(repository, pending, count=1000):
    rows = [
        (item.operation_id, encode(item))
        for item in (replace(pending, operation_id=str(uuid4())) for _ in range(count))
    ]
    with repository.connect() as connection:
        connection.executemany("INSERT INTO history VALUES(?,?)", rows)
    return dict(rows)


@pytest.mark.parametrize("operation", ["save", "abandon"])
def test_count_limit_rotates_oldest_and_preserves_pending_on_restart(
    storage, operation
):
    repository, binding, pending = storage
    retained = fill_history(repository, pending)
    repository.begin(pending)
    assert history(repository) == dict(list(retained.items())[1:])
    reopened = ConfigRepository(repository.directory)
    assert reopened.pending() == pending
    if operation == "save":
        reopened.save(binding, binding, clear_pending=True)
    else:
        reopened.abandon()
    expected = dict(list(retained.items())[1:]) | {
        pending.operation_id: encode(pending)
    }
    assert history(reopened) == expected
    assert reopened.pending() is None and reopened.active() == binding
    assert Path(binding.path).read_bytes() == b"[local]\ntype = local\n"


def test_pending_cannot_be_displaced_by_new_transaction(storage):
    repository, _, pending = storage
    repository.begin(pending)
    retained = fill_history(repository, pending)
    with pytest.raises(OperationError, match=Issue.CONFIG_RECOVERY):
        repository.begin(replace(pending, operation_id=str(uuid4())))
    assert repository.pending() == pending and history(repository) == retained


@pytest.mark.parametrize(
    "kind",
    [
        "candidate",
        "remote-draft",
        "missing",
        "external",
        "changed",
        "bad-hash",
        "stat-error",
    ],
)
def test_history_prunes_only_verified_owned_files(storage, monkeypatch, kind):
    repository, binding, pending = storage
    monkeypatch.setattr(config_retention, "HISTORY_LIMIT", 1)
    old_id = str(uuid4())
    stage = private_stage(repository, old_id, kind == "remote-draft")
    candidate = stage / "candidate.conf"
    if kind == "external":
        candidate = Path(binding.path)
    elif kind != "missing":
        write_private(candidate, b"old candidate")
    old = replace(
        pending,
        operation_id=old_id,
        candidate=str(candidate),
        candidate_hash="not a digest"
        if kind == "bad-hash"
        else digest(b"old candidate"),
    )
    if kind == "changed":
        candidate.write_bytes(b"new independent bytes")
    if kind == "stat-error":
        original_lstat = Path.lstat

        def lstat(path):
            if path == candidate:
                raise PermissionError("test stat denial")
            return original_lstat(path)

        monkeypatch.setattr(Path, "lstat", lstat)
    with repository.connect() as connection:
        connection.execute("INSERT INTO history VALUES(?,?)", (old_id, encode(old)))
    rejected = {
        "changed": Issue.CONFIG_CONFLICT,
        "bad-hash": Issue.CONFIG_INVALID,
        "stat-error": Issue.CLEANUP,
    }
    if kind in rejected:
        with pytest.raises(OperationError, match=rejected[kind]):
            repository.begin(pending)
        assert history(repository) == {old_id: encode(old)}
        assert repository.pending() is None
        assert candidate.read_bytes() == (
            b"new independent bytes" if kind == "changed" else b"old candidate"
        )
    else:
        repository.begin(pending)
        assert history(repository) == {} and repository.pending() == pending
        if kind == "external":
            assert candidate.read_bytes() == b"[local]\ntype = local\n"
        else:
            assert not stage.exists()


def test_history_preserves_pending_candidate_and_unknown_children(storage, monkeypatch):
    repository, _, pending = storage
    monkeypatch.setattr(config_retention, "HISTORY_LIMIT", 1)
    stage = private_stage(repository, pending.operation_id)
    candidate = stage / "candidate.conf"
    write_private(candidate, b"retained")
    extra = stage / "unknown.txt"
    extra.write_bytes(b"unknown")
    old = replace(pending, candidate=str(candidate), candidate_hash=digest(b"retained"))
    with repository.connect() as connection:
        connection.execute(
            "INSERT INTO history VALUES(?,?)", (old.operation_id, encode(old))
        )
    repository.begin(replace(old, operation_id=str(uuid4())))
    assert candidate.read_bytes() == b"retained" and extra.read_bytes() == b"unknown"
    repository.abandon()
    with repository.connect() as connection:
        connection.execute(
            "INSERT INTO history VALUES(?,?)", (old.operation_id, encode(old))
        )
    repository.begin(pending)
    assert not candidate.exists() and extra.read_bytes() == b"unknown"


def test_archival_rotation_rollback_preserves_pending(storage, monkeypatch):
    repository, _, pending = storage
    repository.begin(pending)
    retained = fill_history(repository, pending)
    # Duplicate newest ID fails after pruning; both metadata changes roll back.
    with repository.connect() as connection:
        connection.execute(
            "INSERT INTO history VALUES(?,?)", (pending.operation_id, encode(pending))
        )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        repository.abandon()
    assert repository.pending() == pending
    assert history(repository) == retained | {pending.operation_id: encode(pending)}


def test_history_cleanup_rejects_hardlinks(storage, monkeypatch):
    repository, binding, pending = storage
    monkeypatch.setattr(config_retention, "HISTORY_LIMIT", 1)
    old_id = str(uuid4())
    stage = private_stage(repository, old_id)
    candidate = stage / "candidate.conf"
    candidate.hardlink_to(Path(binding.path))
    old = replace(pending, operation_id=old_id, candidate=str(candidate))
    with repository.connect() as connection:
        connection.execute("INSERT INTO history VALUES(?,?)", (old_id, encode(old)))
    with pytest.raises(OperationError, match=Issue.CLEANUP):
        repository.begin(pending)
    assert history(repository) == {old_id: encode(old)}
    assert repository.pending() is None
    assert Path(binding.path).read_bytes() == b"[local]\ntype = local\n"


def test_backup_rotation_removes_files_oldest_first_and_keeps_newest(
    storage, unit_configs
):
    service, _ = unit_configs
    _, binding, _ = storage
    transactions = ConfigTransactions(service)
    backups = [transactions.backup(binding) for _ in range(103)]
    assert service.repository.backups() == tuple(reversed(backups[3:]))
    assert all(not Path(item.path).exists() for item in backups[:3])
    assert all(
        Path(item.path).read_bytes() == Path(binding.path).read_bytes()
        for item in backups[3:]
    )
    assert (
        len(tuple((service.repository.directory / "config-backups").rglob("*.conf")))
        == 100
    )


def test_backup_deletion_can_resume_after_file_removal_and_sql_rollback(
    storage, unit_configs, monkeypatch
):
    service, _ = unit_configs
    repository, binding, _ = storage
    transactions = ConfigTransactions(service)
    backup = transactions.backup(binding)
    path = Path(backup.path)

    def deny_commit(action, argument, *_):
        if action == sqlite3.SQLITE_TRANSACTION and argument == "COMMIT":
            assert not path.exists()
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    @contextmanager
    def failed_commit():
        with repository.connect() as connection:
            connection.set_authorizer(deny_commit)
            yield connection

    with monkeypatch.context() as fault:
        fault.setattr(service.repository, "connect", failed_commit)
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            transactions.delete_backup(backup)
    assert not path.exists() and repository.backups() == (backup,)

    service.repository = ConfigRepository(repository.directory)
    transactions = ConfigTransactions(service)
    with pytest.raises(OperationError, match=Issue.CONFIG_MISSING):
        transactions.backup_source(backup)
    transactions.delete_backup(backup)
    assert not path.exists() and repository.backups() == ()
    assert repository.active() == binding


def test_missing_backup_remains_protected_as_an_active_source(storage, unit_configs):
    service, _ = unit_configs
    repository, binding, _ = storage
    transactions = ConfigTransactions(service)
    backup = transactions.backup(binding)
    path = Path(backup.path)
    active = replace(binding, path=str(path), observation=observe(path))
    repository.save(active, binding)
    path.unlink()

    with pytest.raises(OperationError, match=Issue.BACKUP_IN_USE):
        transactions.delete_backup(backup)
    assert repository.backups() == (backup,) and repository.active() == active


def test_backup_deletion_preserves_dangling_junction(storage, unit_configs):
    service, root = unit_configs
    repository, binding, _ = storage
    transactions = ConfigTransactions(service)
    backup = transactions.backup(binding)
    path = Path(backup.path)
    path.unlink()
    target = root / "target-directory"
    target.mkdir()
    with junction(path, target):
        target.rmdir()
        with pytest.raises(OperationError, match=Issue.CLEANUP):
            transactions.delete_backup(backup)
        assert path.is_junction() and repository.backups() == (backup,)


@pytest.mark.parametrize("fault", ["changed", "missing", "sql", "pending", "active"])
def test_backup_rotation_failures_and_protected_sources(
    storage, unit_configs, monkeypatch, fault
):
    service, _ = unit_configs
    _, binding, pending = storage
    transactions = ConfigTransactions(service)
    monkeypatch.setattr(config_retention, "BACKUP_LIMIT", 1)
    backup = transactions.backup(binding)
    path = Path(backup.path)
    if fault == "changed":
        path.write_bytes(b"independent change")
    elif fault == "missing":
        path.unlink()
    elif fault == "sql":
        with service.repository.connect() as connection:
            connection.execute(
                "CREATE TRIGGER reject_backup BEFORE INSERT ON backups BEGIN SELECT RAISE(ABORT, 'test'); END"
            )
    elif fault == "pending":
        service.repository.begin(pending)
    elif fault == "active":
        bound_backup = replace(binding, path=str(path), observation=observe(path))
        service.repository.save(bound_backup, binding)
        service.workloads = lambda: True
        with pytest.raises(OperationError, match=Issue.BACKUP_IN_USE):
            transactions.delete_backup(backup)
    if fault == "missing":
        new = transactions.backup(binding)
        assert service.repository.backups() == (new,)
    else:
        with pytest.raises(OperationError):
            transactions.backup(binding)
        assert service.repository.backups() == (backup,)
        assert len(tuple(path.parent.glob("*.conf"))) == 1
        assert path.read_bytes() == (
            b"independent change"
            if fault == "changed"
            else Path(binding.path).read_bytes()
        )


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_same_mode_rotation_restore_and_restart(
    configs, monkeypatch, mode, source
):
    from test_crypt_remotes_integration import ready

    service, _, _ = ready(configs, mode, source, monkeypatch)
    transactions = ConfigTransactions(service)
    binding = service.verified_active()
    original = Path(binding.path).read_bytes()
    reference = binding.credential
    # Exercise the actual boundary with real backups in all six source/mode pairs.
    backups = [transactions.backup(binding) for _ in range(101)]
    assert not Path(backups[0].path).exists()
    assert service.repository.backups() == tuple(reversed(backups[1:]))
    assert Path(binding.path).read_bytes() == original
    if reference:
        assert service.secrets.retrieve(reference) == "Disposable-config-unlock!"
    transactions.restore(transactions.backup_source(backups[1]))
    assert len(service.repository.backups()) == 100
    assert service.reload(startup=True).binding == service.repository.active()
    assert Path(binding.path).read_bytes() == original
