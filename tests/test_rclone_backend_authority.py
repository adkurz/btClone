"""Ordinary backend option errors originate from real rclone HTTP operations."""

from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready, selected

from btclone.application.remote_testing import test_connection as connection
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.config_rc import ConfigController


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_ftp_tls_combination_is_processed_by_rclone_not_manager_policy(
    configs, monkeypatch, mode
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    real_call = ConfigController.call
    routes = []

    def call(rc, route, values):
        routes.append(route)
        return real_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    remotes.begin(
        "ftp-options",
        "ftp",
        {
            "host": "127.0.0.1",
            "port": "1",
            "user": "disposable-fixture",
            "tls": "true",
            "explicit_tls": "true",
        },
    )
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    result = connection(remotes, selected(remotes, "ftp-options"))
    assert "config/create" in routes and "operations/list" in routes
    assert result.state == ConnectionState.FAILED
    assert original.read_bytes() == before
    assert service.repository.active().observation.protection == mode
    assert not service.repository.pending()
