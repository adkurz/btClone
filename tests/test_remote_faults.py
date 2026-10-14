"""Faults exercise real candidates and preserve the live config on uncertainty."""

from dataclasses import replace
from pathlib import Path

import pytest

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.application.remote_testing import test_connection as connection
from rclone_manager.application.remotes import RemoteService
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import ConnectionState
from rclone_manager.infrastructure.config_rc import ConfigController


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
    else:
        with pytest.raises(OperationError) as error:
            remotes.begin("candidate", "local", {})
        assert "secret-error" not in str(error.value)
    assert original.read_bytes() == before
    assert not service.repository.pending()


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["question", "mismatch"])
def test_basic_failure_retains_recovery_not_live_change(configs, monkeypatch, fault):
    service, remotes, _, remote = ready(configs)
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "config/create" and fault == "question":
            return {"State": "unexpected-question"}
        result = original_call(rc, route, values)
        if route == "config/dump" and "duplicate" in result and fault == "mismatch":
            result["duplicate"]["nounc"] = "unexpected"
        return result

    monkeypatch.setattr(ConfigController, "call", call)
    with pytest.raises(OperationError):
        remotes.basic("duplicate", remote, "duplicate")
    assert original.read_bytes() == before
    assert service.repository.pending().phase == "validated"
    ConfigTransactions(service).reconcile()
    assert not service.repository.pending()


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
    with monkeypatch.context() as patch:
        binding = service.verified_active()
        patch.setattr(
            "rclone_manager.application.remotes.observe",
            lambda path: replace(binding.observation, sha256="0" * 64),
        )
        with pytest.raises(OperationError):
            remotes.snapshot()
    with pytest.raises(OperationError):
        remotes._step("config/update")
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
    with pytest.raises(OperationError) as error:
        connection(remotes, selected)
    assert error.value.issue == Issue.REMOTE_CONTEXT


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["malformed", "network", "cancelled", "changed"])
def test_connection_failures_cleanup(configs, monkeypatch, fault):
    service, remotes, root, remote = ready(configs)
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "operations/list":
            if fault == "malformed":
                return {"list": "invalid"}
            if fault == "network":
                raise OperationError(Issue.TIMEOUT)
            if fault == "cancelled":
                raise OperationError(Issue.CANCELLED)
            Path(service.repository.active().path).write_bytes(
                b"[untouched]\ntype = local\nchanged = external\n"
            )
            return {"list": []}
        return original_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    if fault in {"cancelled", "changed"}:
        with pytest.raises(OperationError):
            connection(remotes, remote, str(root))
    else:
        assert connection(remotes, remote, str(root)).state == ConnectionState.NETWORK
    assert not list((service.repository.directory / "remote-tests").rglob("*.conf"))
