"""Rclone's ephemeral choice copies saved OAuth tokens without authorization."""

import pytest
from test_crypt_remotes_integration import ready, selected

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_oauth_duplicate_rename_keeps_exact_stored_credentials(
    configs, monkeypatch, mode
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    fields = {
        "client_id": "fixture-client",
        "client_secret": "fixture-secret",
        "token": '{"access_token":"fixture-only-token","token_type":"Bearer"}',
        "unknown_field": "preserve",
    }
    with remotes.controller(service.verified_active()).running() as rc:
        result = rc.call(
            "config/create",
            {
                "name": "account",
                "type": "dropbox",
                "parameters": {**fields, "config_refresh_token": "false"},
                "opt": {"nonInteractive": True, "noObscure": True},
            },
        )
        assert not result.get("State") and not result.get("Error")
    service.reload()
    account = selected(remotes, "account")
    identity = account.remote_id
    definition = service.definitions(service.verified_active())["account"]
    remotes.basic("duplicate", account, "copy")
    assert service.definitions(service.verified_active())["copy"] == definition
    remotes.basic("rename", selected(remotes, "account"), "renamed")
    assert service.definitions(service.verified_active())["renamed"] == definition
    assert selected(remotes, "renamed").remote_id == identity
    assert "config_refresh_token" not in definition
    assert service.repository.active().observation.protection == mode
