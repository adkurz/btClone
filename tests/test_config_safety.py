"""Native safety boundaries and failure injection; isolated credentials/artifacts."""

import threading
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
import pywintypes

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    CredentialReference,
)
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_files import (
    LIMIT,
    observe,
    write_private,
)
from rclone_manager.infrastructure.config_lock import config_lease


@pytest.mark.integration
def test_native_identity_lease_refuses_another_thread():
    identity = str(uuid4())
    failures = []
    with config_lease(identity):

        def other():
            try:
                with config_lease(identity):
                    failures.append("acquired")
            except OperationError as exc:
                failures.append(exc.issue)

        thread = threading.Thread(target=other)
        thread.start()
        thread.join(timeout=2)
        assert not thread.is_alive()
    assert failures == [Issue.CONFIG_CONFLICT]


@pytest.mark.integration
def test_real_link_preserved_through_direct_use_and_protection_change(configs):
    service, root = configs
    target = root / "actual.conf"
    link = root / "linked.conf"
    write_private(target, b"[local]\ntype = local\nunknown = preserved\n")
    try:
        link.symlink_to(target)
    except OSError as exc:
        pytest.skip(
            f"Native symlink creation unavailable: Windows error {exc.winerror}"
        )
    view = service.accept(service.inspect(link, ConfigSourceMode.EXPLICIT_PATH).binding)
    assert view.binding.path == str(link)
    assert view.binding.observation.target == str(target)
    encrypted = ConfigTransactions(service).change_protection(
        ConfigProtectionMode.ENCRYPTED, "Phase3-link-password!"
    )
    assert link.is_symlink()
    assert link.read_bytes() == target.read_bytes()
    assert encrypted.binding.observation.protection == ConfigProtectionMode.ENCRYPTED


@pytest.mark.integration
def test_disk_full_at_write_retains_original_and_journal(configs, monkeypatch):
    service, root = configs
    path = root / "source.conf"
    original = b"[local]\ntype = local\nunknown = original\n"
    write_private(path, original)
    service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    transactions = ConfigTransactions(service)
    transactions.backup()
    pending, definitions = transactions.commit.prepare(
        service.repository.active(),
        path,
        ConfigProtectionMode.ENCRYPTED,
        "Phase3-disk-full!",
        "replace",
    )
    with monkeypatch.context() as patch:
        patch.setattr(
            "rclone_manager.infrastructure.config_files.win32file.WriteFile",
            lambda *args: (_ for _ in ()).throw(
                pywintypes.error(112, "WriteFile", "fixture disk full")
            ),
        )
        with pytest.raises(OperationError):
            transactions.commit.commit(pending, definitions)
    assert path.read_bytes() == original
    assert service.repository.pending().phase == "commit_intent"
    assert transactions.reconcile().state == ConfigState.READY


@pytest.mark.integration
def test_missing_active_file_never_recreated(configs):
    service, root = configs
    path = root / "source.conf"
    write_private(path, b"[local]\ntype = local\n")
    service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    transactions = ConfigTransactions(service)
    backup = transactions.backup()
    identity = service.repository.active().config_id
    path.unlink()
    assert service.reload().state == ConfigState.MISSING
    with pytest.raises(OperationError) as failure:
        ConfigTransactions(service).create(
            path, ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.PLAINTEXT
        )
    assert failure.value.issue == Issue.CONFIG_RECOVERY
    assert not path.exists()
    assert transactions.recover_backup(backup).state == ConfigState.READY
    assert service.repository.active().config_id == identity
    assert path.read_bytes() == b"[local]\ntype = local\n"


@pytest.mark.integration
@pytest.mark.parametrize("operation", ["store", "retrieve", "delete"])
def test_backend_failure_is_safe_and_never_falls_back(configs, monkeypatch, operation):
    service, root = configs
    reference = CredentialReference.new(str(uuid4()), service.namespace)
    service.repository.retain_reference(reference)
    if operation != "store":
        service.secrets.store(reference, "Phase3-retained-credential!")
    with monkeypatch.context() as patch:
        patch.setattr(
            "rclone_manager.infrastructure.credentials.backend",
            lambda: (_ for _ in ()).throw(RuntimeError("fixture failure")),
        )
        with pytest.raises(OperationError) as failure:
            if operation == "store":
                service.secrets.store(reference, "Phase3-candidate-credential!")
            elif operation == "retrieve":
                service.secrets.retrieve(reference)
            else:
                service.secrets.delete(reference)
        assert failure.value.issue == Issue.CREDENTIAL
        assert str(failure.value) == "credential"
    if operation != "store":
        assert service.secrets.retrieve(reference) == "Phase3-retained-credential!"


@pytest.mark.integration
@pytest.mark.parametrize("name", ["NUL", "con.conf", "name.", "name ", "LPT1.conf"])
def test_devices_and_aliases_rejected_before_creation(configs, name):
    service, root = configs
    with pytest.raises(OperationError):
        write_private(root / name, b"fixture")


@pytest.mark.integration
def test_size_hardlinks_changed_backup_and_cleanup_fail_closed(configs):
    service, root = configs
    path = root / "large.conf"
    with path.open("wb") as stream:
        stream.truncate(LIMIT + 1)
    with pytest.raises(OperationError):
        observe(path)
    path.unlink()
    write_private(path, b"[local]\ntype = local\n")
    view = service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    other = root / "hardlinked.conf"
    other.hardlink_to(path)
    with pytest.raises(OperationError):
        observe(path)
    other.unlink()
    service.reload()
    transactions = ConfigTransactions(service)
    backup = transactions.backup()
    Path(backup.path).write_bytes(b"[changed]\ntype = local\n")
    with pytest.raises(OperationError):
        transactions.delete_backup(backup)
    assert Path(backup.path).exists()
    assert service.repository.active().config_id == view.binding.config_id


@pytest.mark.integration
def test_backup_metadata_cannot_authorize_deleting_an_external_file(configs):
    service, root = configs
    path = root / "source.conf"
    write_private(path, b"[local]\ntype = local\n")
    service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    transactions = ConfigTransactions(service)
    backup = transactions.backup()
    forged = replace(backup, backup_id=str(uuid4()), path=str(path))
    service.repository.add_backup(forged)
    with pytest.raises(OperationError):
        transactions.delete_backup(forged)
    assert path.exists()


@pytest.mark.integration
def test_retained_backup_generation_cannot_be_retired_before_last_backup(configs):
    service, root = configs
    transactions = ConfigTransactions(service)
    encrypted = transactions.create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        ConfigProtectionMode.ENCRYPTED,
        "Phase3-retained-backup!",
    )
    reference = encrypted.binding.credential
    assert service.repository.reference_in_use(reference)
    with pytest.raises(OperationError):
        transactions.retire_reference(reference)
    first = transactions.backup()
    transactions.change_protection(ConfigProtectionMode.PLAINTEXT)
    assert service.repository.reference_in_use(reference)
    with pytest.raises(OperationError):
        service.repository.rebind_backup(
            first, CredentialReference.new(str(uuid4()), service.namespace)
        )
    for backup in service.repository.backups():
        transactions.delete_backup(backup)
    assert not service.repository.reference_in_use(reference)
    assert service.secrets.retrieve(reference) == "Phase3-retained-backup!"
    transactions.retire_reference(reference)
    assert reference not in service.repository.references()
    with pytest.raises(OperationError) as failure:
        service.repository.forget_backup(first)
    assert failure.value.issue == Issue.CONFIG_CONFLICT


@pytest.mark.integration
def test_retirement_excludes_concurrent_source_acceptance(configs):
    service, root = configs
    reference = CredentialReference.new(str(uuid4()), service.namespace)
    service.repository.retain_reference(reference)
    service.secrets.store(reference, "Phase3-lease-retained!")
    acquired, release = threading.Event(), threading.Event()

    def adopting_source():
        with config_lease(reference.config_id):
            acquired.set()
            assert release.wait(5)

    thread = threading.Thread(target=adopting_source)
    thread.start()
    try:
        assert acquired.wait(2)
        with pytest.raises(OperationError) as failure:
            ConfigTransactions(service).retire_reference(reference)
        assert failure.value.issue == Issue.CONFIG_CONFLICT
        assert service.secrets.retrieve(reference) == "Phase3-lease-retained!"
    finally:
        release.set()
        thread.join(timeout=2)
    assert not thread.is_alive()
    ConfigTransactions(service).retire_reference(reference)
    assert reference not in service.repository.references()


@pytest.mark.integration
def test_backup_metadata_corruption_is_safe_storage_error(configs):
    import json
    from dataclasses import asdict

    service, root = configs
    transactions = ConfigTransactions(service)
    transactions.create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    )
    backup = transactions.backup()
    values = asdict(backup)
    for key, invalid in (
        ("backup_id", "not-uuid"),
        ("path", "relative.conf"),
        ("sha256", "invalid"),
        ("created_at", "2026-10-13T12:00:00"),
        ("created_at", "invalid"),
    ):
        damaged = dict(values, **{key: invalid})
        with service.repository.connect() as connection:
            connection.execute(
                "UPDATE backups SET value=? WHERE id=?",
                (json.dumps(damaged), backup.backup_id),
            )
        with pytest.raises(OperationError) as failure:
            service.repository.backups()
        assert failure.value.issue == Issue.STATE_STORAGE
    with service.repository.connect() as connection:
        connection.execute(
            "UPDATE backups SET value=? WHERE id=?",
            (json.dumps(values), backup.backup_id),
        )
    assert service.repository.backups() == (backup,)
