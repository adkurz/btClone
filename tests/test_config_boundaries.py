"""Failed validation and stale authority must preserve live bytes and intent."""

from dataclasses import replace
from pathlib import Path

import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import ConfigProtectionMode as Mode
from btclone.domain.configuration import ConfigSourceMode as Source
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError, State
from btclone.infrastructure import config_retention
from btclone.infrastructure.config_files import write_private


def selected(service, root):
    path = root / "shared.conf"
    write_private(path, b"[local]\ntype = local\nunknown = retained\n")
    binding = service.accept(
        service.inspect(path, Source.EXPLICIT_PATH).binding
    ).binding
    return binding, ConfigTransactions(service)


@pytest.mark.integration
def test_unavailable_binary_and_unverified_help_never_enable_protection(
    configs, monkeypatch
):
    service, root = configs
    executable = service.executable
    path = root / "inspect-only.conf"
    write_private(path, b"")
    preview = service.inspect(path, Source.EXPLICIT_PATH)
    service.executable = None
    assert not service.protection_capable()
    with pytest.raises(OperationError) as failure:
        service.discover(root)
    assert failure.value.issue == Issue.CHECK_FAILED
    service.executable = replace(executable, state=State.INVALID)
    with pytest.raises(OperationError):
        service.context(preview.binding)
    service.executable = executable
    monkeypatch.setattr(
        "btclone.application.configurations.run_probe",
        lambda *args: b"unverified help",
    )
    assert not service.protection_capable()
    assert not service.protection_available
    assert service.repository.active() is None


@pytest.mark.integration
def test_changed_executable_and_locked_source_are_rejected_before_launch(
    configs, monkeypatch
):
    service, root = configs
    binding, _ = selected(service, root)
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.fingerprint",
        lambda *args: ("0" * 64, "changed"),
    )
    with pytest.raises(OperationError) as failure:
        service.discover(root)
    assert failure.value.issue == Issue.CHANGED
    service.executable = None
    with pytest.raises(OperationError) as failure:
        service.context(binding)
    assert failure.value.issue == Issue.CHECK_FAILED
    locked = replace(
        binding, observation=replace(binding.observation, protection=Mode.ENCRYPTED)
    )
    with pytest.raises(OperationError) as failure:
        service.definitions(locked)
    assert failure.value.issue == Issue.CONFIG_LOCKED
    assert service.repository.active() == binding


@pytest.mark.integration
def test_stale_preview_and_cancelled_acceptance_preserve_binding(configs):
    service, root = configs
    binding, _ = selected(service, root)
    path = Path(binding.path)
    newer = b"[local]\ntype = local\nunknown = external-token\n"
    path.write_bytes(newer)
    with pytest.raises(OperationError) as failure:
        service.validate_selection(binding)
    assert failure.value.issue == Issue.CONFIG_CONFLICT
    service.cancel.set()
    try:
        with pytest.raises(OperationError) as failure:
            service.validate_selection(binding)
        assert failure.value.issue == Issue.CANCELLED
    finally:
        service.cancel.clear()
    assert service.repository.active() == binding
    assert path.read_bytes() == newer


@pytest.mark.integration
def test_empty_validation_result_cannot_replace_active_binding(configs, monkeypatch):
    service, root = configs
    binding, _ = selected(service, root)
    monkeypatch.setattr(
        service,
        "validate_selection",
        lambda *args: ConfigView(None, ConfigState.INVALID),
    )
    with pytest.raises(OperationError) as failure:
        service.accept(binding)
    assert failure.value.issue == Issue.CONFIG_INVALID
    assert service.repository.active() == binding


@pytest.mark.integration
@pytest.mark.parametrize(
    "change", ["protection", "startup_bytes", "location", "validation_error"]
)
def test_reload_changed_source_retains_previous_identity(configs, monkeypatch, change):
    service, root = configs
    binding, _ = selected(service, root)
    path = Path(binding.path)
    state = ConfigState.CHANGED
    if change == "protection":
        state = ConfigState.LOCKED
        path.write_bytes(b"RCLONE_ENCRYPT_V0:\nlocked-fixture\n")
    elif change == "startup_bytes":
        state = ConfigState.READY
        path.write_bytes(b"[local]\ntype = local\nunknown = newer\n")
    elif change == "location":
        monkeypatch.setenv("HOME", str(root / "changed-home"))
    else:
        state = ConfigState.UNAVAILABLE

        def fail(*args):
            raise OperationError(Issue.STATE_STORAGE)

        monkeypatch.setattr(service, "definitions", fail)
    view = service.reload(startup=True)
    assert view.state == state
    assert service.repository.active().config_id == binding.config_id
    assert service.repository.active().path == binding.path


@pytest.mark.integration
def test_operation_refuses_missing_binding_changed_context_and_default(
    configs, monkeypatch
):
    service, root = configs
    with pytest.raises(OperationError) as failure:
        service.verified_active()
    assert failure.value.issue == Issue.CONFIG_MISSING
    binding, _ = selected(service, root)
    monkeypatch.setenv("HOME", str(root / "changed-home"))
    with pytest.raises(OperationError) as failure:
        service.verified_active()
    assert failure.value.issue == Issue.CONFIG_CONFLICT
    monkeypatch.undo()
    default = replace(binding, source=Source.RCLONE_DEFAULT)
    service.repository.save(default, binding)
    monkeypatch.setattr(service, "discover", lambda cwd: root / "another.conf")
    with pytest.raises(OperationError) as failure:
        service.verified_active()
    assert failure.value.issue == Issue.CONFIG_CONFLICT
    assert service.repository.active() == default


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["unsupported", "wrong_mode", "wrong_fields"])
def test_candidate_validation_failure_never_writes_live_file(
    configs, monkeypatch, fault
):
    service, root = configs
    binding, transactions = selected(service, root)
    original = Path(binding.path).read_bytes()
    if fault == "unsupported":
        monkeypatch.setattr(service, "protection_capable", lambda: False)
        mode, password = Mode.ENCRYPTED, "Disposable-coverage-password!"
    else:
        mode, password = Mode.PLAINTEXT, None
        if fault == "wrong_mode":
            from btclone.application import config_commit

            real = config_commit.observe

            def observed(path):
                value = real(path)
                return (
                    replace(value, protection=Mode.ENCRYPTED)
                    if path.name == "candidate.conf"
                    else value
                )

            monkeypatch.setattr(config_commit, "observe", observed)
        else:
            real = service.definitions
            monkeypatch.setattr(
                service,
                "definitions",
                lambda item: (
                    {"unexpected": {"type": "local"}}
                    if Path(item.path).name == "candidate.conf"
                    else real(item)
                ),
            )
    with pytest.raises(OperationError) as failure:
        transactions.commit.prepare(
            binding, Path(binding.path), mode, password, "replace"
        )
    assert failure.value.issue == (
        Issue.VERSION if fault == "unsupported" else Issue.CONFIG_INVALID
    )
    assert Path(binding.path).read_bytes() == original
    assert service.repository.active() == binding


@pytest.mark.integration
@pytest.mark.parametrize(
    "fault",
    ["cancel", "candidate_bytes", "missing_before", "resolved_target", "readback"],
)
def test_commit_guards_and_failed_readback_retain_recovery_intent(
    configs, monkeypatch, fault
):
    service, root = configs
    binding, transactions = selected(service, root)
    transactions.backup()
    original = Path(binding.path).read_bytes()
    pending, definitions = transactions.commit.prepare(
        binding, Path(binding.path), Mode.PLAINTEXT, None, "replace"
    )
    expected = Issue.CONFIG_CONFLICT
    if fault == "cancel":
        service.cancel.set()
        expected = Issue.CANCELLED
    elif fault == "candidate_bytes":
        Path(pending.candidate).write_bytes(b"[other]\ntype = local\n")
    elif fault == "missing_before":
        pending = replace(pending, before=None)
        expected = Issue.CONFIG_RECOVERY
    elif fault == "resolved_target":
        monkeypatch.setattr(
            "btclone.application.config_commit.target_path",
            lambda path: root / "different.conf",
        )
    else:
        monkeypatch.setattr(
            service, "definitions", lambda value: {"unexpected": {"type": "local"}}
        )
        expected = Issue.CONFIG_RECOVERY
    try:
        with pytest.raises(OperationError) as failure:
            transactions.commit.commit(pending, definitions)
        assert failure.value.issue == expected
    finally:
        service.cancel.clear()
    assert service.repository.pending() is not None
    assert service.repository.active() == binding
    assert Path(binding.path).read_bytes() == original
    assert Path(pending.candidate).exists()


@pytest.mark.integration
def test_failed_save_validation_and_backup_bounds_preserve_state(configs, monkeypatch):
    service, root = configs
    binding, transactions = selected(service, root)
    original = Path(binding.path).read_bytes()
    stale = replace(binding, observation=replace(binding.observation, sha256="0" * 64))
    with pytest.raises(OperationError) as failure:
        transactions.backup(stale)
    assert failure.value.issue == Issue.CONFIG_CONFLICT
    backup = transactions.backup()
    retained = Path(backup.path)
    with monkeypatch.context() as patch:
        # Retention can rotate eligible files. At capacity with a protected
        # restore source, the real registration must roll back the new copy.
        patch.setattr(config_retention, "BACKUP_LIMIT", 1)
        with pytest.raises(OperationError) as failure:
            transactions.backup(preserve=retained)
        assert failure.value.issue == Issue.CONFIG_RECOVERY
    assert service.repository.backups() == (backup,)
    assert tuple(retained.parent.iterdir()) == (retained,)
    assert retained.read_bytes() == original
    real = service.definitions
    count = 0

    def definitions(value):
        nonlocal count
        count += 1
        result = real(value)
        return {"changed": {"type": "local"}} if count == 3 else result

    monkeypatch.setattr(service, "definitions", definitions)
    with pytest.raises(OperationError) as failure:
        transactions.save()
    assert failure.value.issue == Issue.CONFIG_INVALID
    assert Path(binding.path).read_bytes() == original
    assert service.repository.active() == binding
    assert service.repository.pending().phase == "validated"


@pytest.mark.integration
def test_non_encrypted_backup_cannot_register_password(configs):
    service, root = configs
    binding, transactions = selected(service, root)
    backup = transactions.backup()
    with pytest.raises(OperationError) as failure:
        transactions.register_backup_password(backup, "Do-not-store-this-password!")
    assert failure.value.issue == Issue.CONFIG_INVALID
    assert service.repository.references() == ()
    assert service.repository.active() == binding


@pytest.mark.parametrize(
    "output", [b"unexpected output", b"Configuration file is stored at:\nNUL\n"]
)
def test_malformed_discovery_is_never_persistent_source_authority(
    monkeypatch, tmp_path, output
):
    import threading

    from btclone.infrastructure import config_locator

    monkeypatch.setattr(config_locator, "run_probe", lambda *args, **kwargs: output)
    locator = config_locator.ConfigLocator(
        tmp_path / "rclone.exe", tmp_path, threading.Event()
    )
    with pytest.raises(OperationError) as failure:
        locator.discover()
    assert failure.value.issue == Issue.CONFIG_SPECIAL
