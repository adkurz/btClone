"""Real external-rclone and Windows configuration/credential integration."""

import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.infrastructure.config_files import observe, write_private
from btclone.infrastructure.paths import prepare_private_directory


@pytest.mark.integration
def test_direct_plaintext_rc_and_restart_no_keyring(configs, monkeypatch):
    service, root = configs
    file = root / "existing ü config.conf"
    content = b"[existing]\ntype = local\nunknown_field = preserved\n\n[encrypted-content]\ntype = crypt\nremote = existing:folder\npassword = obscured-fixture\n"
    write_private(file, content)
    monkeypatch.setattr(
        "btclone.infrastructure.credentials.backend",
        lambda: pytest.fail("Plaintext accessed keyring"),
    )
    preview = service.inspect(file, ConfigSourceMode.EXPLICIT_PATH)
    assert preview.is_preview
    assert preview.binding.observation.protection == ConfigProtectionMode.PLAINTEXT
    view = service.accept(preview.binding)
    assert view.state == ConfigState.READY
    assert not view.is_preview
    assert {remote.name for remote in view.remotes} == {"existing", "encrypted-content"}
    assert file.read_bytes() == content
    assert service.repository.active() == view.binding
    assert service.reload(startup=True).state == ConfigState.READY
    assert not list(root.rglob("*.auth"))


@pytest.mark.integration
def test_real_discovery_exact_override_and_no_password_command(configs, monkeypatch):
    service, root = configs
    path = root / "chosen ü.conf"
    write_private(path, b"")
    monkeypatch.setenv("RCLONE_CONFIG", str(path))
    monkeypatch.setenv("RCLONE_PASSWORD_COMMAND", "invalid-command-never-run")
    monkeypatch.setenv("RCLONE_CONFIG_PASS", "invalid-password-never-forwarded")
    assert service.discover(root) == path
    assert observe(path).protection == ConfigProtectionMode.PLAINTEXT


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_keyring_conversion_rotation_restore_and_private_create(
    configs, monkeypatch, source
):
    service, root = configs
    transactions = ConfigTransactions(service)
    path = root / "shared-source.conf"
    if source == ConfigSourceMode.MANAGED_PRIVATE:
        prepare_private_directory(service.private_directory)
        path = service.private_directory / path.name
    elif source == ConfigSourceMode.RCLONE_DEFAULT:
        monkeypatch.setenv("RCLONE_CONFIG", str(path))
    content = b"[local]\ntype = local\nunknown_field = keep-value\n[crypt]\ntype = crypt\nremote = local:folder\npassword = fixture-obscured\npassword2 = fixture-salt\n"
    write_private(path, content)
    original = service.accept(service.inspect(path, source).binding)
    definitions = service.definitions(original.binding)
    with monkeypatch.context() as patch:
        patch.setattr(
            transactions.commit,
            "prepare",
            lambda *args: pytest.fail("Live protection change staged a candidate"),
        )
        encrypted = transactions.change_protection(
            ConfigProtectionMode.ENCRYPTED, "Config-test-ä-password-321!"
        )
        assert (
            encrypted.binding.observation.protection == ConfigProtectionMode.ENCRYPTED
        )
        assert b"fixture-obscured" not in path.read_bytes()
        assert service.reload(startup=True).state == ConfigState.READY
        rotated = transactions.change_protection(
            ConfigProtectionMode.ENCRYPTED, "Config-new-test-ß-password-456!"
        )
        assert rotated.binding.credential != encrypted.binding.credential
        plaintext = transactions.change_protection(ConfigProtectionMode.PLAINTEXT)
    assert plaintext.binding.config_id == original.binding.config_id
    assert plaintext.binding.credential is None
    assert not service.repository.pending()
    assert service.definitions(plaintext.binding) == definitions
    backups = service.repository.backups()
    encrypted_backup = next(
        item
        for item in backups
        if item.binding.credential == encrypted.binding.credential
    )
    restored = transactions.restore(transactions.backup_source(encrypted_backup))
    assert restored.binding.credential == encrypted.binding.credential
    assert service.reload(startup=True).state == ConfigState.READY
    created = transactions.create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        ConfigProtectionMode.ENCRYPTED,
        "Config-empty-config-test-789!",
    )
    assert created.remotes == ()
    assert created.binding.source == ConfigSourceMode.MANAGED_PRIVATE
    assert created.binding.config_id != restored.binding.config_id
