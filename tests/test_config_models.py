"""Fail-closed identities and explicit credential backend policy boundaries."""

from dataclasses import replace
from uuid import uuid4

import pytest

from rclone_manager.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
    Observation,
)
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.credentials import WindowsCredentialStore, backend


@pytest.mark.parametrize(
    "namespace",
    ["other-app", "RcloneManager-test-unsafe/path", "RcloneManager-test-" + "x" * 80],
)
def test_foreign_or_malformed_credential_namespaces_rejected(namespace):
    with pytest.raises(ValueError):
        CredentialReference(str(uuid4()), str(uuid4()), namespace)


@pytest.mark.parametrize("identity", ["not-a-uuid", str(uuid4()).upper()])
def test_credential_identity_is_canonical_and_not_display_text(identity):
    with pytest.raises(ValueError):
        CredentialReference(identity, str(uuid4()))


def test_binding_cannot_retarget_a_credential_or_plaintext_mode():
    identity = str(uuid4())
    observation = Observation(
        "C:\\fixture\\config.conf",
        "C:\\fixture\\config.conf",
        "a" * 64,
        "file-id",
        ConfigProtectionMode.PLAINTEXT,
        True,
        True,
    )
    binding = ConfigBinding(
        identity,
        ConfigSourceMode.EXPLICIT_PATH,
        observation.path,
        "C:\\fixture",
        observation,
    )
    with pytest.raises(ValueError):
        replace(binding, credential=CredentialReference.new(identity))
    with pytest.raises(ValueError):
        replace(
            binding,
            observation=replace(observation, protection=ConfigProtectionMode.ENCRYPTED),
            credential=CredentialReference.new(str(uuid4())),
        )
    for values in (
        {"config_id": "not-uuid"},
        {"path": "relative.conf"},
        {"cwd": "relative"},
        {"observation": replace(observation, path="C:\\other.conf")},
        {"location_context": (("RCLONE_CONFIG_PASS", "must-not-be-forwarded"),)},
        {"location_context": (("HOME", "a"), ("HOME", "b"))},
    ):
        with pytest.raises(ValueError):
            replace(binding, **values)


@pytest.mark.parametrize(
    "password", ["", "nul\x00value", "line\nvalue", "line\rvalue", "x" * 1281, "\ud800"]
)
def test_invalid_password_never_reaches_the_vault(monkeypatch, password):
    monkeypatch.setattr(
        "rclone_manager.infrastructure.credentials.backend",
        lambda: pytest.fail("Invalid secret reached keyring"),
    )
    with pytest.raises(OperationError) as failure:
        WindowsCredentialStore().store(CredentialReference.new(str(uuid4())), password)
    assert failure.value.issue == Issue.CREDENTIAL


def test_explicit_backend_failure_cannot_select_another_backend(monkeypatch):
    import keyring
    from keyring.backends import Windows

    monkeypatch.setattr(
        keyring, "get_keyring", lambda: pytest.fail("Automatic backend discovery")
    )
    monkeypatch.setattr(
        Windows,
        "WinVaultKeyring",
        lambda: (_ for _ in ()).throw(RuntimeError("fixture backend unavailable")),
    )
    with pytest.raises(OperationError) as failure:
        backend()
    assert failure.value.issue == Issue.CREDENTIAL


def test_backend_must_honor_same_user_local_persistence(monkeypatch):
    from keyring.backends import Windows

    class NonlocalBackend:
        @property
        def persist(self):
            return 3

        @persist.setter
        def persist(self, value):
            pass

    monkeypatch.setattr(Windows, "WinVaultKeyring", NonlocalBackend)
    with pytest.raises(OperationError) as failure:
        backend()
    assert failure.value.issue == Issue.CREDENTIAL
