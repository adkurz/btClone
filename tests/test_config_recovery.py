"""Negative and interrupted-write integration; never use production configs."""

from dataclasses import replace

import pytest
import win32con
import win32file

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
def test_conflicting_external_writer_never_overwritten(configs):
    service, root = configs
    path, transactions = active_plain(service, root)
    original = service.repository.active()
    transactions.backup()
    pending, definitions = transactions.commit.prepare(
        original,
        path,
        ConfigProtectionMode.ENCRYPTED,
        "Config-conflict-test!",
        "replace",
    )
    newer = b"[local]\ntype = local\nunknown = newer-token\n"
    path.write_bytes(newer)
    with pytest.raises(OperationError) as failure:
        transactions.commit.commit(pending, definitions)
    assert failure.value.issue == Issue.CONFIG_CONFLICT
    assert path.read_bytes() == newer
    assert service.repository.active() == original
    assert service.reload().state == ConfigState.RECOVERY
    with pytest.raises(OperationError):
        transactions.reconcile()
    assert path.read_bytes() == newer
    backup = service.repository.backups()[0]
    restored = transactions.recover_backup(backup)
    assert restored.state == ConfigState.READY
    assert b"original" in path.read_bytes()
    assert any(
        file.read_bytes() == newer
        for file in (root / "state/config-transactions").glob("preserved-*.incomplete")
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "failure_stage", ["prepared", "validated", "after_write", "partial_write"]
)
def test_interrupted_conversion_reconciles_without_repeating_write(
    configs, monkeypatch, failure_stage
):
    service, root = configs
    path, transactions = active_plain(service, root)
    original = path.read_bytes()
    transactions.backup()
    pending, definitions = transactions.commit.prepare(
        service.repository.active(),
        path,
        ConfigProtectionMode.ENCRYPTED,
        "Config-interruption-fixture!",
        "replace",
    )
    if failure_stage in {"prepared", "validated"}:
        service.repository.update(replace(pending, phase=failure_stage))
        assert transactions.reconcile().state == ConfigState.READY
        assert path.read_bytes() == original
    elif failure_stage == "after_write":
        real = service.repository.save
        monkeypatch.setattr(
            service.repository,
            "save",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                OperationError(Issue.STATE_STORAGE)
            ),
        )
        with pytest.raises(OperationError):
            transactions.commit.commit(pending, definitions)
        monkeypatch.setattr(service.repository, "save", real)
        encrypted_bytes = path.read_bytes()
        assert transactions.reconcile().state == ConfigState.READY
        assert path.read_bytes() == encrypted_bytes
        assert service.repository.active().credential == pending.after.credential
    else:
        service.repository.update(replace(pending, phase="commit_intent"))
        path.write_bytes(b"damaged-partial-write")
        with pytest.raises(OperationError):
            transactions.reconcile()
        assert path.read_bytes() == b"damaged-partial-write"
        assert (
            transactions.recover_backup(service.repository.backups()[0]).state
            == ConfigState.READY
        )
        assert path.read_bytes() == original
    assert service.repository.pending() is None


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
    assert transactions.reconcile().state == ConfigState.READY
    service.cancel.set()
    with pytest.raises(OperationError) as failure:
        transactions.change_protection(ConfigProtectionMode.ENCRYPTED, "Config-cancel!")
    assert failure.value.issue == Issue.CANCELLED
    assert path.read_bytes() == original


@pytest.mark.integration
@pytest.mark.parametrize("rotation", [False, True])
def test_live_password_change_recovers_reference_after_metadata_failure(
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

    def fail_finalization(binding, expected, *, clear_pending=False):
        if clear_pending:
            raise OperationError(Issue.STATE_STORAGE)
        return save(binding, expected)

    with monkeypatch.context() as patch:
        patch.setattr(service.repository, "save", fail_finalization)
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            transactions.change_protection(
                ConfigProtectionMode.ENCRYPTED, "New-password-fixture!"
            )
    pending = service.repository.pending()
    assert pending.before == before and not pending.candidate
    assert pending.after.credential != before.credential
    live_bytes = path.read_bytes()
    assert observe(path).protection == ConfigProtectionMode.ENCRYPTED
    assert service.reload(startup=True).state == ConfigState.RECOVERY

    recovered = ConfigTransactions(service).reconcile()
    assert recovered.state == ConfigState.READY
    assert recovered.binding.credential == pending.after.credential
    assert path.read_bytes() == live_bytes
    assert service.definitions(recovered.binding) == definitions
    assert not service.repository.pending()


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
    assert service.reload(startup=True).binding.credential == encrypted.credential
    assert not service.repository.pending()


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
    assert not service.repository.pending()
    recovered = service.reload(startup=True)
    assert recovered.state == ConfigState.READY and recovered.binding.credential is None
    assert service.repository.reference_in_use(encrypted.credential)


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

    win32api.SetFileAttributes(str(path), win32con.FILE_ATTRIBUTE_READONLY)
    try:
        view = service.reload()
        assert view.state == ConfigState.READY
        assert not view.binding.observation.writable
        with pytest.raises(OperationError):
            transactions.save()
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
def test_pending_first_creation_recovery_without_active_binding(configs, monkeypatch):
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
    assert service.reload().state == ConfigState.RECOVERY
    assert transactions.reconcile().state == ConfigState.MISSING
    assert not list((root / "private").glob("*.conf"))
