"""Actual Windows persistence and helper behavior, with isolated exact targets."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
import pywintypes
import win32cred

from btclone.application.config_transactions import ConfigTransactions
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    CredentialReference,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.config_rc import ConfigController


@pytest.mark.integration
def test_actual_credential_persistence_deleted_wrong_password_and_rebind(configs):
    service, root = configs
    transactions = ConfigTransactions(service)
    created = transactions.create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        ConfigProtectionMode.ENCRYPTED,
        "Config-real-vault-ä-123!",
    )
    reference = created.binding.credential
    record = win32cred.CredRead(reference.service, win32cred.CRED_TYPE_GENERIC)
    assert record["Type"] == win32cred.CRED_TYPE_GENERIC
    assert record["Persist"] == win32cred.CRED_PERSIST_LOCAL_MACHINE
    assert record["UserName"] == "config-unlock"
    encrypted_bytes = Path(created.binding.path).read_bytes()
    wrong = CredentialReference.new(created.binding.config_id, service.namespace)
    service.repository.retain_reference(wrong)
    service.secrets.store(wrong, "Config-wrong-password!")
    with pytest.raises(OperationError):
        service.definitions(replace(created.binding, credential=wrong))
    service.secrets.delete(reference)
    assert service.reload(startup=True).state == ConfigState.LOCKED
    with pytest.raises(OperationError):
        transactions.change_protection(ConfigProtectionMode.PLAINTEXT)
    assert Path(created.binding.path).read_bytes() == encrypted_bytes
    recovered = service.accept(created.binding, "Config-real-vault-ä-123!")
    assert recovered.binding.credential != reference
    assert Path(created.binding.path).read_bytes() == encrypted_bytes
    assert service.reload(startup=True).state == ConfigState.READY
    with pytest.raises(OperationError):
        service.secrets.store(recovered.binding.credential, "never-overwrite")


@pytest.mark.integration
@pytest.mark.parametrize(
    "mode", [ConfigProtectionMode.PLAINTEXT, ConfigProtectionMode.ENCRYPTED]
)
def test_actual_authenticated_rc_json_read_write(configs, mode, monkeypatch):
    service, root = configs
    transactions = ConfigTransactions(service)
    view = transactions.create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Config-rc-password!" if mode == ConfigProtectionMode.ENCRYPTED else None,
    )
    with ConfigController(
        service.context(view.binding), root / "state/config-runtime", service.cancel
    ).running() as controller:
        with httpx.Client(trust_env=False, timeout=2) as client:
            assert (
                client.post(controller.url + "/config/dump", json={}).status_code == 401
            )
        values = {
            "name": "local",
            "type": "local",
            "parameters": {"unknown_field": "fixture-token-must-stay-in-config"},
            "opt": {"noObscure": True, "nonInteractive": True, "noOutput": True},
        }
        controller.call("config/create", values)
        controller.call(
            "config/update",
            {
                "name": "local",
                "parameters": {"additional": "fixture-secret"},
                "opt": {"noObscure": True, "nonInteractive": True, "noOutput": True},
            },
        )
        fields = controller.definitions()["local"]
        assert fields["additional"] == "fixture-secret"
        assert fields["unknown_field"] == "fixture-token-must-stay-in-config"
        with pytest.raises(OperationError):
            controller.call("operations/deletefile", {})
        with monkeypatch.context() as quota:
            quota.setattr("btclone.infrastructure.config_rc.LIMIT", 1024)
            with pytest.raises(OperationError) as failure:
                controller.call(
                    "config/update",
                    {"name": "local", "parameters": {"large": "x" * 1024}},
                )
            assert failure.value.issue == Issue.OUTPUT_LIMIT
        with pytest.raises(OperationError):
            controller.call("config/dump", {"unexpected": "fixture"})
    assert service.reload().state == ConfigState.READY
    assert service.repository.active().observation.protection == mode
    assert not list(root.rglob("*.auth"))


@pytest.mark.integration
def test_cold_plaintext_restart_never_imports_keyring(configs):
    service, root = configs
    file = root / "plain.conf"
    write_private(file, b"[local]\ntype = local\n")
    service.accept(service.inspect(file, ConfigSourceMode.EXPLICIT_PATH).binding)
    script = """
import sys, threading
from pathlib import Path
from btclone.application.configurations import ConfigBindingService
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.domain.configuration import ConfigState
cancel = threading.Event()
service = ConfigBindingService(ConfigRepository(Path(sys.argv[1])), WindowsCredentialStore(), cancel, Path(sys.argv[1])/'unused-private')
service.executable = WindowsDependencies(cancel).rclone(sys.argv[2])
assert service.reload(startup=True).state == ConfigState.READY
assert not any(name.startswith('keyring') for name in sys.modules)
"""
    subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(service.repository.directory),
            service.executable.path,
        ],
        check=True,
        timeout=20,
    )


@pytest.mark.integration
def test_helper_rejects_unregistered_reference_and_plaintext_without_output(configs):
    service, root = configs
    reference = CredentialReference.new(
        "82b033a4-0044-459a-a3f3-86cf6b77cf01", service.namespace
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "btclone.password_helper",
            reference.config_id,
            reference.config_id,
            reference.generation,
            "none",
            reference.namespace,
            str(service.repository.directory),
        ],
        capture_output=True,
        timeout=10,
    )
    assert result.returncode != 0 and result.stdout == b""


@pytest.mark.integration
def test_credential_collision_never_relocates_another_username(configs):
    from uuid import uuid4

    from btclone.infrastructure.credentials import backend

    service, root = configs
    reference = CredentialReference.new(str(uuid4()), service.namespace)
    vault = backend()
    username = "fixture-foreign-user"
    vault.set_password(reference.service, username, "Config-existing-fixture-entry!")
    try:
        with pytest.raises(OperationError):
            service.secrets.store(reference, "Config-never-overwrite!")
        assert (
            vault.get_password(reference.service, username)
            == "Config-existing-fixture-entry!"
        )
        with pytest.raises(pywintypes.error):
            win32cred.CredRead(
                username + "@" + reference.service, win32cred.CRED_TYPE_GENERIC
            )
    finally:
        vault.delete_password(reference.service, username)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "btclone.password_helper",
            reference.config_id,
            reference.config_id,
            "none",
            "none",
            reference.namespace,
            str(service.repository.directory),
        ],
        capture_output=True,
        timeout=10,
    )
    assert result.returncode != 0 and result.stdout == b""
