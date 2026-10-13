"""Cross-identity restore and recovery failures preserve bytes and password owners."""

from dataclasses import replace
from pathlib import Path

import pytest

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.domain.configuration import ConfigProtectionMode as Mode
from rclone_manager.domain.configuration import ConfigSourceMode as Source
from rclone_manager.domain.configuration import ConfigState
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.config_files import write_private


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
    from rclone_manager.application import config_transactions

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
@pytest.mark.parametrize(
    "fault", ["missing_new", "original", "observe_error", "export"]
)
def test_reconciliation_never_repeats_writes(configs, monkeypatch, fault):
    service, root = configs
    transactions = ConfigTransactions(service)
    binding = transactions.create(None, Source.MANAGED_PRIVATE, Mode.PLAINTEXT).binding
    destination = (
        root / "export.conf"
        if fault in {"missing_new", "export"}
        else Path(binding.path)
    )
    action = "export" if fault in {"missing_new", "export"} else "replace"
    pending, definitions = transactions.commit.prepare(
        binding,
        destination,
        Mode.ENCRYPTED if fault == "original" else Mode.PLAINTEXT,
        "Disposable-original-reconciliation!" if fault == "original" else None,
        action,
    )
    service.repository.update(replace(pending, phase="commit_intent"))
    if fault == "export":
        write_private(destination, Path(pending.candidate).read_bytes())
    elif fault == "observe_error":
        from rclone_manager.application import config_transactions

        def denied(path):
            raise OperationError(Issue.CONFIG_ACCESS)

        monkeypatch.setattr(config_transactions, "observe", denied)
        with pytest.raises(OperationError) as failure:
            transactions.reconcile()
        assert failure.value.issue == Issue.CONFIG_ACCESS
        assert service.repository.pending().phase == "commit_intent"
        return
    monkeypatch.setattr(
        transactions.commit,
        "commit",
        lambda *args: pytest.fail("Reconciliation must not repeat a write"),
    )
    view = transactions.reconcile()
    assert view.state == ConfigState.READY
    assert service.repository.pending() is None
    assert service.repository.active() == binding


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
    from rclone_manager.application import config_transactions

    def denied(path):
        raise OperationError(Issue.CONFIG_ACCESS)

    monkeypatch.setattr(config_transactions, "read", denied)
    with pytest.raises(OperationError) as failure:
        transactions.recover_backup(backup)
    assert failure.value.issue == Issue.CONFIG_ACCESS
    assert service.repository.active() == first
    assert service.repository.pending() is None
