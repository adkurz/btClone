"""Corrupt/foreign and exhausted metadata must preserve storage and live bindings."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from uuid import uuid4

import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
    PendingConfig,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import config_files, config_repository
from btclone.infrastructure.config_files import (
    observe,
    protection,
    write_private,
)
from btclone.infrastructure.config_repository import ConfigRepository, encode
from btclone.infrastructure.paths import prepare_directory


@pytest.mark.integration
def test_foreign_corrupt_and_oversized_metadata_preserved(workspace, monkeypatch):
    monkeypatch.setattr(config_repository, "MAX_DATABASE_BYTES", 64 * 1024)
    prepare_directory(workspace)
    for name in ("foreign", "corrupt", "oversized"):
        directory = workspace / name
        prepare_directory(directory)
        path = directory / "configurations.sqlite3"
        if name == "foreign":
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute("CREATE TABLE user_data (value TEXT)")
                connection.execute("INSERT INTO user_data VALUES('preserved')")
        elif name == "corrupt":
            write_private(path, b"not a database")
        else:
            write_private(path, b"")
            with path.open("r+b") as stream:
                stream.truncate(config_repository.MAX_DATABASE_BYTES + 1)
        before = path.read_bytes()
        with pytest.raises((OperationError, sqlite3.DatabaseError)):
            ConfigRepository(directory)
        assert path.read_bytes() == before


@pytest.mark.integration
def test_identity_bound_rolls_back_new_active_binding(configs):
    service, root = configs
    transactions = ConfigTransactions(service)
    binding = transactions.create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    ).binding
    with service.repository.connect() as connection:
        for _ in range(99):
            identity = str(uuid4())
            connection.execute(
                "INSERT INTO identities VALUES(?,?)",
                (identity, encode(replace(binding, config_id=identity))),
            )
    with pytest.raises(OperationError) as failure:
        service.repository.save(replace(binding, config_id=str(uuid4())), binding)
    assert failure.value.issue == Issue.STATE_STORAGE
    assert service.repository.active() == binding
    with service.repository.connect() as connection:
        assert (
            connection.execute("SELECT count(*) FROM identities").fetchone()[0] == 100
        )


@pytest.mark.integration
def test_pending_retains_generation_and_history_bound_rotates_oldest(configs):
    service, root = configs
    binding = (
        ConfigTransactions(service)
        .create(None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT)
        .binding
    )
    reference = CredentialReference.new(binding.config_id, service.namespace)
    encrypted = replace(
        binding,
        observation=replace(
            binding.observation, protection=ConfigProtectionMode.ENCRYPTED
        ),
        credential=reference,
    )
    pending = PendingConfig(
        str(uuid4()),
        binding,
        encrypted,
        str(root / "candidate.conf"),
        "a" * 64,
        "prepared",
    )
    assert not service.repository.reference_in_use(reference)
    service.repository.begin(pending)
    assert service.repository.reference_in_use(reference)
    service.repository.abandon()
    assert not service.repository.reference_in_use(reference)
    with pytest.raises(OperationError) as failure:
        service.repository.update(pending)
    assert failure.value.issue == Issue.CONFIG_RECOVERY
    with service.repository.connect() as connection:
        for _ in range(999):
            connection.execute(
                "INSERT INTO history VALUES(?,?)", (str(uuid4()), encode(pending))
            )
    newest = replace(pending, operation_id=str(uuid4()))
    service.repository.begin(newest)
    assert service.repository.pending() == newest
    with service.repository.connect() as connection:
        rows = connection.execute("SELECT id FROM history ORDER BY rowid").fetchall()
        assert len(rows) == 999
        assert (pending.operation_id,) not in rows
    service.repository.abandon()
    with service.repository.connect() as connection:
        assert connection.execute("SELECT count(*) FROM history").fetchone()[0] == 1000
    assert service.repository.pending() is None
    assert service.repository.active() == binding


@pytest.mark.integration
def test_invalid_encoding_and_oversize_creation_preserve_existing_files(
    configs, monkeypatch
):
    monkeypatch.setattr(config_files, "LIMIT", 1024)
    service, root = configs
    with pytest.raises(OperationError) as failure:
        protection(b"\xff\xfe")
    assert failure.value.issue == Issue.CONFIG_INVALID
    destination = root / "oversized.conf"
    with pytest.raises(OperationError):
        write_private(destination, b"x" * (config_files.LIMIT + 1))
    assert not destination.exists()
    with pytest.raises(OperationError):
        observe(root)
    path = root / "original.conf"
    write_private(path, b"original bytes")
    with pytest.raises(OperationError):
        write_private(path, b"replacement bytes")
    assert path.read_bytes() == b"original bytes"


@pytest.mark.integration
def test_optional_private_root_ignores_location_environment(monkeypatch):
    from btclone.infrastructure.paths import private_config_directory

    original = private_config_directory()
    for name in ("APPDATA", "USERPROFILE", "HOME", "RCLONE_CONFIG"):
        monkeypatch.setenv(name, "Z:\\untrusted\\redirect")
    assert private_config_directory() == original
    assert original.is_absolute() and original.name == "btClone"
