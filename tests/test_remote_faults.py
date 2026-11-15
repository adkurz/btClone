"""Faults exercise real candidates and preserve the live config on uncertainty."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready as ready_config

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_testing import test_connection as connection
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState, RemoteDraftCleanupError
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
    else:
        with pytest.raises(OperationError) as error:
            remotes.begin("candidate", "local", {})
        assert "secret-error" not in str(error.value)
    assert original.read_bytes() == before
    assert not service.repository.pending()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_onedrive_drive_rejection_without_question_discards_draft(
    configs, monkeypatch, mode, source
):
    service, remotes, _ = ready_config(configs, mode, source, monkeypatch)
    original = Path(service.verified_active().path)
    before = original.read_bytes()
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "config/create":
            assert values["type"] == "onedrive"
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
    question = remotes.begin("candidate", "onedrive", {}, defer_save=True).question
    assert question is not None
    candidate = Path(remotes.setup.pending.candidate)
    assert candidate.is_file()
    with pytest.raises(OperationError) as error:
        remotes.answer(question, "fixture-drive")

    assert error.value.issue == Issue.REMOTE_SETUP
    assert "private-provider-detail" not in str(error.value)
    assert remotes.setup is None
    assert not candidate.exists()
    assert original.read_bytes() == before
    assert service.repository.pending() is None


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["question", "mismatch"])
def test_basic_candidate_failure_keeps_configuration_available(
    configs, monkeypatch, fault
):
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
    assert service.repository.pending() is None
    assert remotes.list() == (remote,)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "action,route",
    [
        ("duplicate", "config/create"),
        ("rename", "config/create"),
        ("delete", "config/delete"),
    ],
)
def test_basic_candidate_cleanup_failure_preserves_original_error(
    configs, monkeypatch, mode, action, route
):
    service, remotes, _ = ready_config(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    original = Path(service.verified_active().path)
    before = original.read_bytes()
    (remote,) = remotes.list()
    original_call = ConfigController.call
    blocker = None

    def call(rc, requested_route, values):
        nonlocal blocker
        if requested_route == route:
            candidate = Path(rc.context.binding.path)
            assert candidate != original
            blocker = candidate.with_name("unrecognized.txt")
            blocker.write_bytes(b"preserve this file")
            raise OperationError(Issue.RC)
        return original_call(rc, requested_route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    with pytest.raises(RemoteDraftCleanupError) as error:
        remotes.basic(action, remote, "" if action == "delete" else "new-name")

    assert error.value.issue == Issue.RC
    assert isinstance(error.value.__cause__, OperationError)
    assert error.value.__cause__.issue == Issue.CLEANUP
    assert blocker is not None and blocker.read_bytes() == b"preserve this file"
    assert original.read_bytes() == before
    assert service.repository.pending() is None
    assert remotes.list() == (remote,)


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
            "btclone.application.remotes.observe",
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
