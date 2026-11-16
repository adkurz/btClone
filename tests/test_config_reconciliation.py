"""Cross-identity restore and recovery failures preserve bytes and password owners."""

from pathlib import Path

import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import ConfigProtectionMode as Mode
from btclone.domain.configuration import ConfigSourceMode as Source
from btclone.domain.models import Issue, OperationError


@pytest.mark.integration
def test_cross_identity_encrypted_restore_registers_target_owned_generation(configs):
    service, root = configs
    transactions = ConfigTransactions(service)
    first = transactions.create(None, Source.MANAGED_PRIVATE, Mode.PLAINTEXT).binding
    second = transactions.create(
        None, Source.MANAGED_PRIVATE, Mode.ENCRYPTED, "Disposable-cross-identity-test!"
    ).binding
    original = Path(second.path).read_bytes()
    service.accept(first)
    restored = transactions.restore(second).binding
    assert restored.config_id == first.config_id
    assert restored.credential.config_id == first.config_id
    assert restored.credential != second.credential
    assert (
        service.secrets.retrieve(restored.credential)
        == "Disposable-cross-identity-test!"
    )
    assert Path(second.path).read_bytes() == original
    assert service.repository.reference_in_use(second.credential)


@pytest.mark.integration
def test_backup_readback_and_existing_creation_refuse_without_live_changes(
    configs, monkeypatch
):
    service, root = configs
    transactions = ConfigTransactions(service)
    binding = transactions.create(None, Source.MANAGED_PRIVATE, Mode.PLAINTEXT).binding
    original = Path(binding.path).read_bytes()
    with pytest.raises(OperationError) as failure:
        transactions.create(Path(binding.path), Source.EXPLICIT_PATH, Mode.PLAINTEXT)
    assert failure.value.issue == Issue.CONFIG_CONFLICT
    from btclone.application import config_transactions

    real = config_transactions.read
    monkeypatch.setattr(
        config_transactions,
        "read",
        lambda path: (
            b"different bytes" if "config-backups" in path.parts else real(path)
        ),
    )
    with pytest.raises(OperationError) as failure:
        transactions.backup()
    assert failure.value.issue == Issue.CONFIG_INVALID
    assert service.repository.backups() == ()
    assert service.repository.active() == binding
    assert Path(binding.path).read_bytes() == original


@pytest.mark.integration
def test_recovery_requires_matching_active_identity_and_retains_denied_read(
    configs, monkeypatch
):
    service, root = configs
    transactions = ConfigTransactions(service)
    first = transactions.create(None, Source.MANAGED_PRIVATE, Mode.PLAINTEXT).binding
    backup = transactions.backup()
    transactions.create(None, Source.MANAGED_PRIVATE, Mode.PLAINTEXT)
    with pytest.raises(OperationError) as failure:
        transactions.recover_backup(backup)
    assert failure.value.issue == Issue.CONFIG_RECOVERY
    service.accept(first)
    from btclone.application import config_transactions

    def denied(path):
        raise OperationError(Issue.CONFIG_ACCESS)

    monkeypatch.setattr(config_transactions, "read", denied)
    with pytest.raises(OperationError) as failure:
        transactions.recover_backup(backup)
    assert failure.value.issue == Issue.CONFIG_ACCESS
    assert service.repository.active() == first
