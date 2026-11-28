"""Faults exercise real candidates and preserve the live config on uncertainty."""

from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready as ready_config

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_testing import test_connection as connection
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionStage, ConnectionState
from btclone.infrastructure.config_rc import ConfigController


def ready(configs):
    service, root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    )
    remotes = RemoteService(service)
    remote = remotes.begin("untouched", "local", {"nounc": "true"}).remotes[0]
    return service, remotes, root, remote


@pytest.mark.integration
@pytest.mark.parametrize(
    "fault",
    [
        "oauth",
        "malformed",
        "terminal_error",
        "secret_question",
        "unrelated",
        "missing_remote",
    ],
)
def test_setup_responses_fail_closed(configs, monkeypatch, fault):
    service, remotes, _, remote = ready(configs)
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "config/create":
            if fault == "oauth":
                return {
                    "State": "*oauth",
                    "Option": {"Name": "config_is_local", "Default": True},
                }
            if fault == "malformed":
                return {"State": "next"}
            if fault == "terminal_error":
                return {"Error": "secret-error-never-show"}
            if fault == "secret_question":
                return {
                    "State": "next",
                    "Error": "secret-error-never-show",
                    "Option": {
                        "Name": "pass",
                        "IsPassword": True,
                        "Default": "secret-default-never-show",
                    },
                }
            if fault == "missing_remote":
                return {}
            result = original_call(rc, route, values)
            original_call(
                rc,
                "config/update",
                {"name": remote.name, "parameters": {"nounc": "false"}},
            )
            return result
        return original_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    if fault == "oauth":
        result = remotes.begin("candidate", "local", {})
        assert result.question.option.name == "config_is_local"
        assert (
            original.read_bytes() == before
        )  # No browser or live write before consent.
        remotes.abort()
    elif fault == "secret_question":
        result = remotes.begin("candidate", "local", {})
        assert result.question.retry and result.question.option.default == ""
        assert "secret-default" not in repr(result)
        assert "secret-error" not in repr(result)
        remotes.abort()
    elif fault == "unrelated":
        assert remotes.begin("candidate", "local", {}).config_view is not None
    else:
        with pytest.raises(OperationError) as error:
            remotes.begin("candidate", "local", {})
        assert "secret-error" not in str(error.value)
    assert (original.read_bytes() != before) == (fault == "unrelated")


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_onedrive_drive_rejection_leaves_partial_remote(
    configs, monkeypatch, mode, source
):
    service, remotes, _ = ready_config(configs, mode, source, monkeypatch)
    original = Path(service.verified_active().path)
    before = original.read_bytes()
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "config/create":
            assert values["type"] == "onedrive"
            original_call(rc, route, values)
            return {
                "State": "driveid_final",
                "Option": {
                    "Name": "config_driveid",
                    "Default": "fixture-drive",
                    "Examples": [{"Value": "fixture-drive", "Help": "Fixture drive"}],
                    "Required": True,
                },
                "Error": "",
                "Result": "",
            }
        if route == "config/update":
            assert values["opt"]["state"] == "driveid_final"
            assert values["opt"]["result"] == "fixture-drive"
            return {
                "State": "choose_type",
                "Option": None,
                "Error": "Failed to query root for drive: private-provider-detail",
                "Result": "",
            }
        return original_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    question = remotes.begin("candidate", "onedrive", {}).question
    assert question is not None
    with pytest.raises(OperationError) as error:
        remotes.answer(question, "fixture-drive")

    assert error.value.issue == Issue.REMOTE_SETUP
    assert "private-provider-detail" not in str(error.value)
    assert remotes.setup is None
    assert original.read_bytes() != before
    assert "candidate" in {r.name for r in remotes.list()}


@pytest.mark.integration
def test_removed_secret_empty_input_and_snapshot_faults(configs, monkeypatch):
    service, remotes, root, remote = ready(configs)
    result = remotes.begin(remote.name, remote.backend, {}, remote, ("nounc",))
    remote = result.remotes[0]
    assert "nounc" not in service.definitions(service.verified_active())[remote.name]
    with pytest.raises(OperationError):
        remotes.begin(
            "emptysecret", "webdav", {"url": "http://127.0.0.1:1", "pass": ""}
        )
    with pytest.raises(OperationError):
        remotes.begin("cryptremote", "crypt", {})
    with pytest.raises(OperationError):
        connection(remotes, remote, "bad\0path")
    assert (
        connection(remotes, remote, str(root / "missing-directory")).state
        == ConnectionState.PATH
    )
    result = remotes.begin(
        "context",
        "sftp",
        {"host": "127.0.0.1", "known_hosts_file": "${RCLONE_CONFIG_DIR}/known_hosts"},
    )
    selected = next(r for r in result.remotes if r.name == "context")
    assert connection(remotes, selected).state != ConnectionState.SUCCESS


@pytest.mark.integration
@pytest.mark.parametrize(
    "fault", ["malformed", "timeout", "configuration", "cancelled", "changed"]
)
def test_connection_failures_cleanup(configs, monkeypatch, fault):
    service, remotes, root, remote = ready(configs)
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "config/dump" and fault == "configuration":
            raise OperationError(Issue.RC)
        if route == "operations/list":
            if fault == "malformed":
                return {"list": "invalid"}
            if fault == "timeout":
                raise OperationError(Issue.TIMEOUT)
            if fault == "cancelled":
                raise OperationError(Issue.CANCELLED)
            Path(service.repository.active().path).write_bytes(
                b"[untouched]\ntype = local\nchanged = external\n"
            )
            return {"list": []}
        return original_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    if fault == "cancelled":
        with pytest.raises(OperationError):
            connection(remotes, remote, str(root))
    elif fault == "changed":
        assert connection(remotes, remote, str(root)).state == ConnectionState.SUCCESS
    else:
        result = connection(remotes, remote, str(root))
        assert result.state == (
            ConnectionState.LOCAL_CONTROL_TIMEOUT
            if fault == "timeout"
            else ConnectionState.LOCAL_CONTROL
        )
        assert result.stage == (
            ConnectionStage.READ_CONFIGURATION
            if fault == "configuration"
            else ConnectionStage.LIST_DIRECTORY
        )
        assert result.provider_status is None
    assert not list((service.repository.directory / "remote-tests").rglob("*.conf"))
