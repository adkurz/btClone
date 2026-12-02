"""Negative and interrupted-write integration; never use production configs."""

from pathlib import Path

import pytest
import win32con
import win32file
from test_crypt_remotes_integration import external_remote_change, ready

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import observe, opened, write_private


def active_plain(service, root):
    path = root / "source.conf"
    write_private(path, b"[local]\ntype = local\nunknown = original\n")
    service.accept(service.inspect(path, ConfigSourceMode.EXPLICIT_PATH).binding)
    return path, ConfigTransactions(service)


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("changed_again", [False, True], ids=["stable", "raced"])
def test_restore_checks_the_backed_up_revision(
    configs, monkeypatch, source, mode, changed_again
):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    transactions = ConfigTransactions(service)
    stored = service.repository.active()
    path = Path(stored.path)
    original = path.read_bytes()
    restore_source = transactions.backup_source(transactions.backup())
    newer = external_remote_change(remotes, "update", "disk", {"nounc": "true"})
    assert newer != original and service.repository.active() == stored

    if changed_again:
        backup_revision = transactions.backup_revision

        def back_up_then_revert(binding, *, preserve=None):
            backup = backup_revision(binding, preserve=preserve)
            # Returning to the old database revision is still a concurrent write.
            path.write_bytes(original)
            return backup

        monkeypatch.setattr(transactions, "backup_revision", back_up_then_revert)
        with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
            transactions.restore(restore_source)
        assert service.repository.active() == stored
    else:
        restored = transactions.restore(restore_source)
        assert restored.state == ConfigState.READY
        assert restored.binding.config_id == stored.config_id
        assert restored.binding.source == source
        assert restored.binding.observation.protection == mode
        assert restored.binding.credential == stored.credential
        assert restored.binding == service.repository.active()

    assert path.read_bytes() == original
    assert any(
        Path(backup.path).read_bytes() == newer
        for backup in service.repository.backups()
    )


@pytest.mark.integration
def test_conflicting_external_writer_never_overwritten(configs):
    service, root = configs
    path, transactions = active_plain(service, root)
    binding = service.repository.active()
    backup = transactions.backup()
    with transactions.commit.prepare(
        transactions.backup_source(backup),
        path,
        ConfigProtectionMode.ENCRYPTED,
        "Config-conflict-test!",
        "restore",
    ) as (prepared, definitions):
        newer = b"[local]\ntype = local\nunknown = newer-token\n"
        path.write_bytes(newer)
        with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
            transactions.commit.commit(prepared, definitions)
    assert path.read_bytes() == newer
    assert service.repository.active() == binding
    assert service.reload().state == ConfigState.READY

    restored = transactions.recover_backup(backup)
    assert restored.state == ConfigState.READY
    assert restored.binding.config_id == binding.config_id
    assert b"original" in path.read_bytes()
    assert any(
        file.read_bytes() == newer
        for file in (root / "state/config-transactions").glob("preserved-*.incomplete")
    )


@pytest.mark.integration
def test_invalid_live_config_requires_an_explicit_restore(configs):
    service, root = configs
    path, transactions = active_plain(service, root)
    original = path.read_bytes()
    backup = transactions.backup()
    damaged = b"damaged-partial-write"
    path.write_bytes(damaged)
    assert service.reload().state == ConfigState.INVALID
    assert path.read_bytes() == damaged
    view = transactions.recover_backup(backup)
    assert view.state == ConfigState.READY
    assert view.binding.config_id == backup.binding.config_id
    assert path.read_bytes() == original


@pytest.mark.integration
def test_cancellation_and_failed_store_preserve_plaintext(configs, monkeypatch):
    service, root = configs
    path, transactions = active_plain(service, root)
    original = path.read_bytes()
    monkeypatch.setattr(
        service.secrets,
        "store",
        lambda *args: (_ for _ in ()).throw(OperationError(Issue.CREDENTIAL)),
    )
    with pytest.raises(OperationError) as failure:
        transactions.change_protection(
            ConfigProtectionMode.ENCRYPTED, "Config-store-failure!"
        )
    assert failure.value.issue == Issue.CREDENTIAL
    assert path.read_bytes() == original
    assert service.reload().state == ConfigState.READY
    service.cancel.set()
    with pytest.raises(OperationError) as failure:
        transactions.change_protection(ConfigProtectionMode.ENCRYPTED, "Config-cancel!")
    assert failure.value.issue == Issue.CANCELLED
    assert path.read_bytes() == original


@pytest.mark.integration
@pytest.mark.parametrize("rotation", [False, True])
def test_live_password_change_can_register_password_after_metadata_failure(
    configs, monkeypatch, rotation
):
    service, root = configs
    path, transactions = active_plain(service, root)
    if rotation:
        transactions.change_protection(
            ConfigProtectionMode.ENCRYPTED, "Old-password-fixture!"
        )
    before = service.repository.active()
    definitions = service.definitions(before)
    save = service.repository.save

    def fail_finalization(binding, expected):
        if binding.credential != before.credential:
            raise OperationError(Issue.STATE_STORAGE)
        return save(binding, expected)

    with monkeypatch.context() as patch:
        patch.setattr(service.repository, "save", fail_finalization)
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            transactions.change_protection(
                ConfigProtectionMode.ENCRYPTED, "New-password-fixture!"
            )
    live_bytes = path.read_bytes()
    assert observe(path).protection == ConfigProtectionMode.ENCRYPTED
    assert service.reload().state == ConfigState.LOCKED
    assert service.repository.active() == before

    preview = service.inspect(path, before.source, Path(before.cwd))
    recovered = service.accept(preview.binding, "New-password-fixture!")
    assert recovered.state == ConfigState.READY
    assert recovered.binding.config_id == before.config_id
    assert recovered.binding.credential != before.credential
    assert path.read_bytes() == live_bytes
    assert service.definitions(recovered.binding) == definitions


@pytest.mark.integration
@pytest.mark.parametrize("operation", ["enable", "rotate", "remove"])
def test_protection_change_rejects_external_write_after_backup(
    configs, monkeypatch, operation
):
    service, root = configs
    path, transactions = active_plain(service, root)
    if operation != "enable":
        transactions.change_protection(
            ConfigProtectionMode.ENCRYPTED, "Original-fixture-password!"
        )
    before = service.repository.active()
    original = path.read_bytes()
    changed = original + b"\n"
    backup_revision = transactions.backup_revision

    def back_up_then_edit(binding):
        backup = backup_revision(binding)
        assert Path(backup.path).read_bytes() == original
        path.write_bytes(changed)
        return backup

    def unexpected_command(*args, **kwargs):
        pytest.fail("Started an encryption command for a different file revision")

    monkeypatch.setattr(transactions, "backup_revision", back_up_then_edit)
    monkeypatch.setattr(
        "btclone.application.config_protection.command", unexpected_command
    )
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        if operation == "remove":
            transactions.change_protection(ConfigProtectionMode.PLAINTEXT)
        else:
            transactions.change_protection(
                ConfigProtectionMode.ENCRYPTED, "New-fixture-password!"
            )
    assert path.read_bytes() == changed
    assert service.repository.active() == before


@pytest.mark.integration
def test_failed_live_encryption_removal_keeps_file_and_credential(configs):
    service, root = configs
    path, transactions = active_plain(service, root)
    encrypted = transactions.change_protection(
        ConfigProtectionMode.ENCRYPTED, "Keep-encryption-fixture!"
    ).binding
    original = path.read_bytes()
    with opened(path), pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
        transactions.change_protection(ConfigProtectionMode.PLAINTEXT)
    assert path.read_bytes() == original
    assert service.reload().binding.credential == encrypted.credential


@pytest.mark.integration
def test_live_encryption_removal_recovers_on_reload_without_journal(
    configs, monkeypatch
):
    service, root = configs
    path, transactions = active_plain(service, root)
    encrypted = transactions.change_protection(
        ConfigProtectionMode.ENCRYPTED, "Remove-encryption-fixture!"
    ).binding
    save = service.repository.save

    def fail_plaintext_metadata(binding, *args, **kwargs):
        if binding.observation.protection == ConfigProtectionMode.PLAINTEXT:
            raise OperationError(Issue.STATE_STORAGE)
        return save(binding, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(service.repository, "save", fail_plaintext_metadata)
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            transactions.change_protection(ConfigProtectionMode.PLAINTEXT)
    assert observe(path).protection == ConfigProtectionMode.PLAINTEXT
    assert service.repository.active().credential == encrypted.credential
    recovered = service.reload()
    assert recovered.state == ConfigState.READY and recovered.binding.credential is None
    assert service.repository.reference_in_use(encrypted.credential)


@pytest.mark.integration
@pytest.mark.parametrize("encrypted", [False, True])
def test_protection_command_without_effect_keeps_file_and_binding(
    configs, monkeypatch, encrypted
):
    service, root = configs
    path, transactions = active_plain(service, root)
    if encrypted:
        transactions.change_protection(
            ConfigProtectionMode.ENCRYPTED, "Original-fixture-password!"
        )
    before = service.verified_active()
    original = path.read_bytes()
    target = (
        ConfigProtectionMode.PLAINTEXT if encrypted else ConfigProtectionMode.ENCRYPTED
    )
    calls = []

    def unchanged(context, arguments, cancel, **kwargs):
        calls.append(arguments)
        return b""

    monkeypatch.setattr("btclone.application.config_protection.command", unchanged)
    with pytest.raises(OperationError, match=Issue.CONFIG_INVALID):
        transactions.change_protection(
            target, None if encrypted else "New-unused-fixture-password!"
        )
    assert calls == [("config", "encryption", "remove" if encrypted else "set")]
    assert path.read_bytes() == original
    assert service.reload().binding == before


@pytest.mark.integration
def test_held_handle_blocks_native_writes_and_readonly_reload(configs):
    service, root = configs
    path, transactions = active_plain(service, root)
    with opened(path, write=True):
        with pytest.raises(OSError):
            path.write_bytes(b"concurrent-writer")
        with pytest.raises(OSError):
            path.rename(path.with_suffix(".other"))
    handle = win32file.CreateFile(
        str(path),
        win32con.GENERIC_READ | win32con.GENERIC_WRITE,
        win32con.FILE_SHARE_READ,
        None,
        win32con.OPEN_EXISTING,
        0,
        None,
    )
    try:
        with pytest.raises(OperationError):
            transactions.backup()
    finally:
        handle.Close()
    import win32api

    original = path.read_bytes()
    identity = service.repository.active().observation.identity
    assert service.repository.active().observation.writable
    win32api.SetFileAttributes(str(path), win32con.FILE_ATTRIBUTE_READONLY)
    try:
        # The file can become read-only after the UI offers Rewrite.
        with pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
            transactions.save()
        view = service.reload()
        assert view.state == ConfigState.READY
        assert not view.binding.observation.writable
        assert view.binding.observation.identity == identity
        assert path.read_bytes() == original
    finally:
        win32api.SetFileAttributes(str(path), win32con.FILE_ATTRIBUTE_NORMAL)


@pytest.mark.integration
@pytest.mark.parametrize(
    "data",
    [
        b"not-an-ini",
        b"RCLONE_ENCRYPT_V99:\ninvalid",
        b"[broken",
        b"[remote]\nmalformed-no-equals\n",
        b"\x00\x00",
    ],
)
def test_corruption_cannot_become_ready_plaintext(configs, data):
    service, root = configs
    path = root / "invalid.conf"
    write_private(path, data)
    with pytest.raises(OperationError):
        preview = service.inspect(path, ConfigSourceMode.EXPLICIT_PATH)
        service.accept(preview.binding)
    assert service.repository.active() is None
    assert path.read_bytes() == data


@pytest.mark.integration
def test_failed_first_creation_leaves_no_file_or_active_binding(configs, monkeypatch):
    service, root = configs
    transactions = ConfigTransactions(service)
    monkeypatch.setattr(
        service.secrets,
        "store",
        lambda *args: (_ for _ in ()).throw(OperationError(Issue.CREDENTIAL)),
    )
    with pytest.raises(OperationError):
        transactions.create(
            None,
            ConfigSourceMode.MANAGED_PRIVATE,
            ConfigProtectionMode.ENCRYPTED,
            "Config-create-fail!",
        )
    assert service.reload().state == ConfigState.MISSING
    assert not list((root / "private").glob("*.conf"))
