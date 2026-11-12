"""Explicit, revision-bound permanent SSH trust against a real rotating server."""

import threading
from dataclasses import replace
from pathlib import Path

import paramiko
import pytest
from remote_servers import sftp
from test_crypt_remotes_integration import ready, selected

from btclone.application.remote_testing import test_connection as connection
from btclone.application.remote_trust import inspect_host_key, trust_host_key
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState
from btclone.domain.ssh_trust import fingerprint


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_permanent_trust_and_rotation_preserve_source_and_secrets(
    configs, monkeypatch, mode, source
):
    service, remotes, root = ready(configs, mode, source, monkeypatch)
    keys = [paramiko.RSAKey.generate(2048)]
    authenticated = threading.Event()
    with sftp(root, host_keys=keys, authenticated=authenticated) as (fields, known):
        known.write_text("", encoding="ascii")
        fields["pin_host_key"] = "true"  # Must be removed on explicit pinning.
        remotes.begin("ssh", "sftp", fields)
        remotes.begin("wrapped", "alias", {"remote": "ssh:/"})
        binding = service.verified_active()
        original = Path(binding.path)
        before = original.read_bytes()
        definitions = service.definitions(binding)
        identity = selected(remotes, "ssh").remote_id
        offer = inspect_host_key(remotes, selected(remotes, "wrapped"))
        assert offer.remote.name == "ssh"
        assert offer.fingerprint == keys[0].fingerprint
        assert offer.public_key == f"ssh-rsa {keys[0].get_base64()}"
        assert not authenticated.is_set()  # Retrieval cannot send login credentials.
        assert original.read_bytes() == before  # Closing/cancelling changes nothing.
        backup_count = len(service.repository.backups())
        result = trust_host_key(remotes, offer)
        backups = service.repository.backups()
        assert len(backups) == backup_count + 1
        assert backups[0].binding.observation.protection == mode
        assert Path(backups[0].path).read_bytes() == before
        assert result.config_view.binding.path == binding.path
        assert result.config_view.binding.config_id == binding.config_id
        assert result.config_view.binding.source == source
        assert result.config_view.binding.observation.protection == mode
        saved = service.definitions(service.verified_active())
        assert saved["ssh"]["host_keys"] == offer.public_key
        assert (
            "known_hosts_file" not in saved["ssh"]
            and "pin_host_key" not in saved["ssh"]
        )
        assert known.read_bytes() == b""
        assert {k: v for k, v in saved["ssh"].items() if k != "host_keys"} == {
            k: v
            for k, v in definitions["ssh"].items()
            if k not in {"known_hosts_file", "pin_host_key"}
        }
        assert saved["wrapped"] == definitions["wrapped"]
        assert selected(remotes, "ssh").remote_id == identity
        assert (
            connection(remotes, selected(remotes, "wrapped")).state
            == ConnectionState.SUCCESS
        )
        keys[0] = paramiko.RSAKey.generate(2048)
        assert (
            connection(remotes, selected(remotes, "wrapped")).state
            == ConnectionState.TRUST
        )
        authenticated.clear()
        offer2 = inspect_host_key(remotes, selected(remotes, "wrapped"))
        assert offer2.previous_fingerprints == (offer.fingerprint,)
        assert offer2.fingerprint != offer.fingerprint
        assert not authenticated.is_set()
        reviewed_key = keys[0]
        keys[0] = paramiko.RSAKey.generate(2048)
        trust_host_key(remotes, offer2)
        assert not authenticated.is_set()
        assert (
            connection(remotes, selected(remotes, "wrapped")).state
            == ConnectionState.TRUST
        )
        keys[0] = reviewed_key
        service.reload()
        assert (
            connection(remotes, selected(remotes, "wrapped")).state
            == ConnectionState.SUCCESS
        )
        assert (
            service.definitions(service.verified_active())["ssh"]["host_keys"]
            == offer2.public_key
        )
        assert selected(remotes, "ssh").remote_id == identity
        assert not service.repository.pending()
        assert remotes.setup is None


@pytest.mark.integration
@pytest.mark.parametrize(
    "fault,mode",
    [
        (fault, mode)
        for fault in ("expired", "external", "busy", "missing_credential")
        for mode in ConfigProtectionMode
        if fault != "missing_credential" or mode == ConfigProtectionMode.ENCRYPTED
    ],
)
def test_trust_refuses_stale_approval_or_unsafe_publication(
    configs, monkeypatch, mode, fault
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    with sftp(root) as (fields, _known):
        remotes.begin("ssh", "sftp", fields)
        offer = inspect_host_key(remotes, selected(remotes, "ssh"))
        if fault == "expired":
            offer = replace(offer, expires_at=0)
        elif fault == "external":
            with remotes.controller(service.verified_active()).running() as rc:
                rc.call(
                    "config/update",
                    {
                        "name": "ssh",
                        "parameters": {"description": "external edit"},
                        "opt": {"nonInteractive": True},
                    },
                )
        elif fault == "busy":

            def busy(config, affected):
                raise OperationError(Issue.REMOTE_CHANGE_MOUNT)

            monkeypatch.setattr(service.guards, "require_remote_write", busy)
        else:
            service.secrets.delete(service.repository.active().credential)
        path = Path(service.repository.active().path)
        before = path.read_bytes()
        with pytest.raises(OperationError):
            trust_host_key(remotes, offer)
        assert path.read_bytes() == before
        assert not service.repository.pending()
        assert remotes.setup is None


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_failed_host_key_save_discards_draft_without_changing_trust(
    configs, monkeypatch, mode
):
    service, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    with sftp(root) as (fields, known):
        remotes.begin("ssh", "sftp", fields)
        offer = inspect_host_key(remotes, selected(remotes, "ssh"))
        config = Path(service.repository.active().path)
        before = config.read_bytes(), known.read_bytes()
        drafts = service.repository.directory / "config-transactions" / "remote-drafts"

        def fail_save():
            assert remotes.setup is not None and tuple(drafts.iterdir())
            raise OperationError(Issue.STATE_STORAGE)

        monkeypatch.setattr(remotes, "save_setup", fail_save)
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            trust_host_key(remotes, offer)
        assert (config.read_bytes(), known.read_bytes()) == before
        assert remotes.setup is None and service.repository.pending() is None
        assert not tuple(drafts.iterdir())


@pytest.mark.parametrize(
    "value",
    [
        "ssh-ed25519 invalid",
        "ssh-rsa !!!",
        "ssh-rsa key\n",
        "x " + "a" * 17000,
        "SHA256:abc",
        "ssh-ed25519-cert-v01@openssh.com AAAA",
    ],
)
def test_host_fingerprint_rejects_untrusted_or_incomplete_keys(value):
    with pytest.raises(OperationError):
        fingerprint(value)
