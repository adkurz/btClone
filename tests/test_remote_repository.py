"""Additive migration, atomic identity updates and bounded persistence."""

import sqlite3
from uuid import uuid4

import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import OperationError
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.remote_repository import write_identities


@pytest.mark.integration
def test_real_v1_migration_preserves_bindings_backups_and_new_ids(configs):
    service, _ = configs
    transactions = ConfigTransactions(service)
    transactions.create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    )
    before = service.repository.active()
    backup = transactions.backup()
    with service.repository.connect() as connection:
        connection.execute("DROP TABLE webdav_command_trust")
        connection.execute("DROP TABLE remotes")
        connection.execute("PRAGMA user_version=1")
    migrated = ConfigRepository(service.repository.directory)
    assert migrated.active() == before and migrated.backups() == (backup,)
    copies = tuple(
        service.repository.directory.glob("configurations-v1-*.sqlite3.backup")
    )
    assert len(copies) == 1
    recovery = sqlite3.connect(copies[0])
    try:
        assert recovery.execute("PRAGMA user_version").fetchone()[0] == 1
        assert recovery.execute("SELECT count(*) FROM backups").fetchone()[0] == 1
    finally:
        recovery.close()
    with migrated.connect() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 3
    remotes = RemoteService(service)
    first = remotes.begin("first", "local", {}).remotes[0]
    remotes.basic("delete", first)
    second = remotes.begin("first", "local", {}).remotes[0]
    assert second.remote_id != first.remote_id
    assert second.config_id == first.config_id


@pytest.mark.parametrize(
    "damage",
    [
        "bounds",
        "duplicate_id",
        "duplicate_name",
        "invalid_id",
        "empty_name",
        "backend_bounds",
    ],
)
def test_invalid_identity_sets_rejected_before_deleting_prior(damage):
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE remotes(config_id,remote_id,name,backend)")
    connection.execute("CREATE TABLE webdav_command_trust(config_id,remote_id,digest)")
    config, identity = str(uuid4()), str(uuid4())
    original = ((identity, "original", "local"),)
    write_identities(connection, config, original)
    cases = {
        "bounds": original * 4097,
        "duplicate_id": original + ((identity, "other", "local"),),
        "duplicate_name": original + ((str(uuid4()), "original", "local"),),
        "invalid_id": (("bad", "test", "local"),),
        "empty_name": ((identity, "", "local"),),
        "backend_bounds": ((identity, "test", "b" * 129),),
    }
    try:
        with pytest.raises((OperationError, ValueError)):
            write_identities(connection, config, cases[damage])
        assert connection.execute(
            "SELECT remote_id,name,backend FROM remotes"
        ).fetchall() == list(original)
    finally:
        connection.close()


def test_no_gui_remote_dispatch_has_no_widgets(monkeypatch):
    from btclone import config_verification, main

    calls = []
    monkeypatch.setattr(main, "prepare_external_program_runtime", lambda: None)
    monkeypatch.setattr(
        config_verification, "main", lambda *args: calls.append(args) or 7
    )
    monkeypatch.setattr(
        main.wx, "App", lambda *args: pytest.fail("No-GUI dispatch created widgets")
    )
    monkeypatch.setattr(
        "sys.argv", ["btclone", "--verify-remotes", "C:/isolated-state"]
    )
    assert main.main() == 7 and calls == [("C:/isolated-state", True)]
