"""Real read-only rclone probes against disposable authenticated protocol servers."""

from pathlib import Path

import pytest
from remote_servers import ftp, sftp, webdav

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_testing import test_connection as connection
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.rclone_diagnostics import RcloneCause
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.config_files import write_private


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
            "Remote-connection-unlock-ä!"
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
            tx.change_protection(mode, "Remote-connection-unlock-ä!")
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
        binding = service.verified_active()
        path = Path(binding.path)
        before = path.read_bytes()
        definitions = service.definitions(binding) if known else None
        assert connection(remotes, remote).state == ConnectionState.SUCCESS
        if definitions is None:
            assert path.read_bytes() == before
        else:
            # Rclone persists its shell detection in the selected SFTP config.
            definitions[remote.name]["shell_type"] = "unix"
            updated = service.verified_active()
            assert updated.observation.protection == mode
            assert service.definitions(updated) == definitions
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
def test_webdav_reports_provider_status_without_exposing_response(configs, mode):
    service, _ = configs
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Remote-status-unlock-ä!" if mode == ConfigProtectionMode.ENCRYPTED else None,
    )
    remotes = RemoteService(service)
    with webdav(
        failure=(403, b"secret-canary: 401 Unauthorized"),
        unauthorized_reason="Sign-in refused",
    ) as fields:
        remote = remotes.begin("webdavfixture", "webdav", fields).remotes[0]
        result = connection(remotes, remote)
        assert result.state == ConnectionState.PERMISSION
        assert result.provider_status == 403 and result.control_status == 500
        assert result.rclone_version == service.executable.version
        assert "secret-canary" in result.rclone_message
        assert "secret-canary" not in repr(result)

        updated = remotes.begin(
            remote.name, remote.backend, {"pass": "WrongBackendPassword!"}, remote
        ).remotes[0]
        result = connection(remotes, updated)
        assert result.state == ConnectionState.AUTHENTICATION
        assert result.cause == RcloneCause.AUTHENTICATION
        assert result.provider_status == 401 and result.control_status == 500


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_untrusted_https_certificate_is_rejected(configs, mode):
    service, root = configs
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "Remote-TLS-unlock-ä!" if mode == ConfigProtectionMode.ENCRYPTED else None,
    )
    remotes = RemoteService(service)
    with webdav(root) as fields:
        remote = remotes.begin("httpsfixture", "webdav", fields).remotes[0]
        assert connection(remotes, remote).state == ConnectionState.TLS
