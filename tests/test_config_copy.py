"""Private import, mode-aware export/save and bounded sensitive-artifact leaks."""

from pathlib import Path

import pytest

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from rclone_manager.domain.models import OperationError
from rclone_manager.infrastructure.config_files import observe, write_private


@pytest.mark.integration
@pytest.mark.parametrize("source_mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("target_mode", list(ConfigProtectionMode))
def test_private_import_export_preserves_all_fields_and_original(
    configs, source_mode, target_mode
):
    service, root = configs
    transactions = ConfigTransactions(service)
    source = root / "external source ü.conf"
    original = b"# sensitive fixture\n[local]\ntype = local\nfuture_field = phase3-secret-token-sentinel\n[crypt]\ntype = crypt\nremote = local:folder\npassword = phase3-crypt-secret-sentinel\npassword2 = phase3-crypt-salt-sentinel\nfilename_encryption = obfuscate\n"
    write_private(source, original)
    view = service.accept(
        service.inspect(source, ConfigSourceMode.EXPLICIT_PATH).binding
    )
    if source_mode == ConfigProtectionMode.ENCRYPTED:
        view = transactions.change_protection(
            source_mode, "Phase3-source-password-sentinel-ä!"
        )
    source_bytes = source.read_bytes()
    imported = transactions.import_copy(
        view.binding,
        target_mode,
        "Phase3-destination-password-sentinel-ß!"
        if target_mode == ConfigProtectionMode.ENCRYPTED
        and source_mode == ConfigProtectionMode.PLAINTEXT
        else None,
    )
    assert source.read_bytes() == source_bytes
    assert imported.binding.source == ConfigSourceMode.MANAGED_PRIVATE
    assert imported.binding.config_id != view.binding.config_id
    assert imported.binding.observation.protection == target_mode
    assert imported.binding.cwd == view.binding.cwd
    assert imported.binding.observation.private
    before = service.repository.active()
    destination = root / "export ü.conf"
    transactions.export(destination, target_mode)
    assert observe(destination).protection == target_mode
    assert service.repository.active() == before
    with pytest.raises(OperationError):
        transactions.export(destination, target_mode)
    transactions.reconcile()
    saved = transactions.save()
    assert saved.state == ConfigState.READY
    definitions = service.definitions(saved.binding)
    assert definitions["local"]["future_field"] == "phase3-secret-token-sentinel"
    assert definitions["crypt"]["password2"] == "phase3-crypt-salt-sentinel"
    allowed_plaintext = {
        Path(item.path)
        for item in service.repository.backups()
        if item.binding.observation.protection == ConfigProtectionMode.PLAINTEXT
    }
    if source_mode == ConfigProtectionMode.PLAINTEXT:
        allowed_plaintext.add(source)
    if target_mode == ConfigProtectionMode.PLAINTEXT:
        allowed_plaintext.update({destination, Path(saved.binding.path)})
    # Unlock passwords never appear in any disk artifact, including SQLite/WAL.
    for file in root.rglob("*"):
        if file.is_file():
            data = file.read_bytes()
            assert b"Phase3-source-password-sentinel" not in data
            assert b"Phase3-destination-password-sentinel" not in data
            if b"phase3-secret-token-sentinel" in data:
                # Only explicitly accepted plaintext source/output, private live
                # config and restricted same-mode backups/transaction candidates.
                assert file in allowed_plaintext
                if file not in {source, destination}:
                    assert observe(file).private


@pytest.mark.integration
def test_plaintext_create_copy_save_restore_with_unavailable_store(
    configs, monkeypatch
):
    service, root = configs
    monkeypatch.setattr(
        "rclone_manager.infrastructure.credentials.backend",
        lambda: pytest.fail("Plaintext must not initialize the backend"),
    )
    transactions = ConfigTransactions(service)
    created = transactions.create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    )
    assert created.binding.credential is None
    imported = transactions.import_copy(created.binding, ConfigProtectionMode.PLAINTEXT)
    backup = transactions.backup()
    transactions.export(root / "export.conf", ConfigProtectionMode.PLAINTEXT)
    transactions.save()
    restored = transactions.restore(transactions.backup_source(backup))
    assert restored.binding.config_id == imported.binding.config_id
    assert restored.binding.credential is None
    assert service.reload(startup=True).state == ConfigState.READY


@pytest.mark.integration
def test_private_copy_defers_config_directory_references(configs):
    service, root = configs
    path = root / "external.conf"
    content = b"[sftp]\ntype = sftp\nkey_file = ${RCLONE_CONFIG_DIR}/private-key\n"
    write_private(path, content)
    view = service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    with pytest.raises(OperationError):
        ConfigTransactions(service).import_copy(
            view.binding, ConfigProtectionMode.PLAINTEXT
        )
    assert path.read_bytes() == content
    assert service.repository.active() == view.binding


@pytest.mark.integration
def test_restore_with_explicit_target_mode_and_backup_password_recovery(configs):
    service, root = configs
    transactions = ConfigTransactions(service)
    view = transactions.create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    )
    plain_backup = transactions.backup()
    encrypted = transactions.restore(
        transactions.backup_source(plain_backup),
        ConfigProtectionMode.ENCRYPTED,
        "Phase3-restore-target-password!",
    )
    assert encrypted.binding.config_id == view.binding.config_id
    backup = transactions.backup()
    transactions.change_protection(ConfigProtectionMode.PLAINTEXT)
    service.secrets.delete(backup.binding.credential)
    updated = transactions.register_backup_password(
        backup, "Phase3-restore-target-password!"
    )
    assert updated.sha256 == backup.sha256
    restored = transactions.restore(transactions.backup_source(updated))
    assert restored.binding.credential == updated.binding.credential
    converted = transactions.restore(
        transactions.backup_source(updated), ConfigProtectionMode.PLAINTEXT
    )
    assert converted.binding.credential is None


@pytest.mark.integration
def test_encrypted_private_import_can_use_a_different_password(configs):
    from dataclasses import replace

    from rclone_manager.domain.configuration import CredentialReference

    service, root = configs
    transactions = ConfigTransactions(service)
    source = transactions.create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        ConfigProtectionMode.ENCRYPTED,
        "Phase3-original-import-password!",
    ).binding
    original_bytes = Path(source.path).read_bytes()
    imported = transactions.import_copy(
        source, ConfigProtectionMode.ENCRYPTED, "Phase3-new-import-password!"
    ).binding
    assert imported.config_id != source.config_id
    assert (
        service.secrets.retrieve(imported.credential) == "Phase3-new-import-password!"
    )
    assert service.definitions(imported) == {}
    wrong = CredentialReference.new(imported.config_id, service.namespace)
    service.repository.retain_reference(wrong)
    service.secrets.store(wrong, "Phase3-original-import-password!")
    with pytest.raises(OperationError):
        service.definitions(replace(imported, credential=wrong))
    assert Path(source.path).read_bytes() == original_bytes
