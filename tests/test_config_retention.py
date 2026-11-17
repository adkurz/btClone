"""Bounded oldest-first retention with real isolated SQLite and Windows files."""

import sqlite3
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
import test_config_storage
from transfer_link_helpers import junction

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import config_retention
from btclone.infrastructure.config_files import observe
from btclone.infrastructure.config_repository import ConfigRepository


@pytest.fixture(name="storage")
def retention_storage(workspace):
    return test_config_storage.storage.__wrapped__(workspace)


def test_backup_rotation_removes_files_oldest_first_and_keeps_newest(
    storage, unit_configs
):
    service, _ = unit_configs
    _, binding = storage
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
    repository, binding = storage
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
    repository, binding = storage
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
    repository, binding = storage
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


@pytest.mark.parametrize("fault", ["changed", "missing", "sql", "active"])
def test_backup_rotation_failures_and_protected_sources(
    storage, unit_configs, monkeypatch, fault
):
    service, _ = unit_configs
    _, binding = storage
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


@pytest.mark.parametrize(
    "fault,issue",
    [
        ("digest", Issue.CONFIG_INVALID),
        ("path", Issue.CONFIG_INVALID),
        ("unreadable", Issue.CLEANUP),
    ],
)
def test_rotation_keeps_files_and_inventory_when_oldest_cannot_be_validated(
    storage, unit_configs, monkeypatch, fault, issue
):
    service, root = unit_configs
    repository, binding = storage
    transactions = ConfigTransactions(service)
    monkeypatch.setattr(config_retention, "BACKUP_LIMIT", 1)
    backup = transactions.backup(binding)
    path = Path(backup.path)
    data = path.read_bytes()
    unrelated = root / "unrelated.conf"
    unrelated.write_bytes(b"unrelated bytes")
    with repository.connect() as connection:
        if fault in {"path", "digest"}:
            key, value = (
                ("$.path", str(unrelated))
                if fault == "path"
                else ("$.sha256", "invalid")
            )
            connection.execute(
                "UPDATE backups SET value=json_set(value, ?, ?) WHERE id=?",
                (key, value, backup.backup_id),
            )
        before = connection.execute("SELECT id,value FROM backups").fetchall()
    original_lstat = Path.lstat

    def lstat(candidate):
        if candidate == path:
            raise PermissionError("test backup access denied")
        return original_lstat(candidate)

    with monkeypatch.context() as patch:
        if fault == "unreadable":
            patch.setattr(Path, "lstat", lstat)
        with pytest.raises(OperationError, match=issue):
            transactions.backup(binding)
    with repository.connect() as connection:
        assert connection.execute("SELECT id,value FROM backups").fetchall() == before
    assert tuple(path.parent.glob("*.conf")) == (path,)
    assert path.read_bytes() == data
    assert unrelated.read_bytes() == b"unrelated bytes"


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
    assert service.reload().binding == service.repository.active()
    assert Path(binding.path).read_bytes() == original
