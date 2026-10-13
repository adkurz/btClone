"""Real read-only rclone probes against disposable authenticated protocol servers."""

import pytest
from remote_servers import ftp, sftp, webdav

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.application.remote_testing import test_connection as connection
from rclone_manager.application.remotes import RemoteService
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.remotes import ConnectionState
from rclone_manager.infrastructure.config_files import write_private


@pytest.mark.integration
@pytest.mark.parametrize("backend", ["webdav", "ftp", "sftp", "sftp-key"])
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_empty_bad_credentials_and_host_trust(
    configs, monkeypatch, backend, mode, source
):
    service, root = configs
    tx = ConfigTransactions(service)
    if source == ConfigSourceMode.MANAGED_PRIVATE:
        tx.create(
            None,
            source,
            mode,
            "Phase4-connection-unlock-ä!"
            if mode == ConfigProtectionMode.ENCRYPTED
            else None,
        )
    else:
        path = root / "external original ü.conf"
        write_private(path, b"")
        if source == ConfigSourceMode.RCLONE_DEFAULT:
            monkeypatch.setenv("RCLONE_CONFIG", str(path))
        service.accept(service.inspect(path, source, root).binding)
        if mode == ConfigProtectionMode.ENCRYPTED:
            tx.change_protection(mode, "Phase4-connection-unlock-ä!")
    remotes = RemoteService(service)
    if backend == "webdav":
        server = webdav()
    elif backend == "ftp":
        directory = root / "ftp-content"
        directory.mkdir()
        server = ftp(directory)
    else:
        server = sftp(root, key_auth=backend == "sftp-key")
    with server as settings:
        fields, known = settings if backend.startswith("sftp") else (settings, None)
        kind = "sftp" if backend.startswith("sftp") else backend
        result = remotes.begin("fixture", kind, fields)
        assert result.question is None
        remote = result.remotes[0]
        path = service.repository.active().path
        from pathlib import Path

        before = Path(path).read_bytes()
        assert connection(remotes, remote).state == ConnectionState.SUCCESS
        assert Path(path).read_bytes() == before
        if backend == "sftp-key":
            wrong_key = root / "wrong-key.pem"
            import paramiko

            paramiko.RSAKey.generate(2048).write_private_key_file(str(wrong_key))
            changes = {"key_file": str(wrong_key)}
        else:
            changes = {"pass": "WrongBackendPassword123!"}
        result = remotes.begin(remote.name, remote.backend, changes, remote)
        assert (
            connection(remotes, result.remotes[0]).state
            == ConnectionState.AUTHENTICATION
        )
        if known:
            result = remotes.begin(
                remote.name, remote.backend, fields, result.remotes[0]
            )
            known.write_text("", encoding="ascii")
            assert connection(remotes, result.remotes[0]).state == ConnectionState.TRUST


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_untrusted_https_certificate_is_rejected(configs, mode):
    service, root = configs
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Phase4-TLS-unlock-ä!" if mode == ConfigProtectionMode.ENCRYPTED else None,
    )
    remotes = RemoteService(service)
    with webdav(root) as fields:
        remote = remotes.begin("httpsfixture", "webdav", fields).remotes[0]
        assert connection(remotes, remote).state == ConnectionState.TRUST
