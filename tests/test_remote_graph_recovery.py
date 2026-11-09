"""Graph changes retain same-mode recovery and never restore stale tokens."""

import threading
from pathlib import Path

import pytest
from remote_servers import sftp
from test_crypt_remotes_integration import ready, selected

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_oauth import reauthorize
from btclone.application.remote_testing import test_connection as connection
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.config_rc import ConfigController


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "fault", ["dependent_write", "external_write", "metadata_commit"]
)
def test_graph_rename_recovers_as_one_transaction(configs, monkeypatch, mode, fault):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("base", "local", {})
    remotes.begin("alias", "alias", {"remote": "base:subdir"})
    remotes.begin("chunk", "chunker", {"remote": "alias:"})
    identities = {r.name: r.remote_id for r in remotes.list()}
    binding = service.repository.active()
    original = Path(binding.path)
    before = expected = original.read_bytes()
    rc_call = ConfigController.call
    remote = selected(remotes, "base")
    save = service.repository.save

    def failed_save(binding, expected, *, clear_pending=False):
        if clear_pending:
            raise OperationError(Issue.STATE_STORAGE)
        return save(binding, expected, clear_pending=clear_pending)

    def call(rc, route, values):
        nonlocal expected
        if route == "config/update" and values.get("name") == "alias":
            if fault == "dependent_write":
                raise OperationError(Issue.REMOTE_SETUP)
            if fault == "external_write":
                with remotes.controller(binding).running() as writer:
                    rc_call(
                        writer,
                        "config/update",
                        {
                            "name": "base",
                            "parameters": {"description": "independent latest writer"},
                            "opt": {"nonInteractive": True},
                        },
                    )
                expected = original.read_bytes()
                assert expected != before
        return rc_call(rc, route, values)

    with monkeypatch.context() as patch:
        patch.setattr(ConfigController, "call", call)
        if fault == "metadata_commit":
            patch.setattr(service.repository, "save", failed_save)
        with pytest.raises(OperationError):
            remotes.basic("rename", remote, "renamed")
    if fault == "metadata_commit":
        assert original.read_bytes() != before
        ConfigTransactions(service).reconcile()
        assert selected(remotes, "renamed").remote_id == identities["base"]
        assert selected(remotes, "alias").remote_id == identities["alias"]
        assert (
            service.definitions(service.verified_active())["alias"]["remote"]
            == "renamed:subdir"
        )
    else:
        assert original.read_bytes() == expected
        pending = service.repository.pending()
        assert pending is None
        service.reload()
        assert selected(remotes, "base").remote_id == identities["base"]


@pytest.mark.integration
def test_cycles_and_missing_targets_never_contact_wrapped_backend(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    remotes.begin("base", "local", {})
    with pytest.raises(OperationError) as error:
        reauthorize(remotes, selected(remotes, "base"))
    assert error.value.issue == Issue.REMOTE_UNSUPPORTED
    remotes.begin("alias", "alias", {"remote": "base:"})
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    for parameters in ({"remote": "alias:"}, {"remote": "missing:"}):
        with pytest.raises(OperationError) as error:
            remotes.begin("alias", "alias", parameters, selected(remotes, "alias"))
        assert error.value.issue == Issue.REMOTE_DEPENDENCY
        assert original.read_bytes() == before and service.repository.pending() is None


@pytest.mark.integration
def test_nested_trust_and_inline_secrets_are_not_exposed(configs, monkeypatch):
    service, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    authenticated = threading.Event()
    with sftp(root, authenticated=authenticated) as (fields, known):
        remotes.begin("ssh-base", "sftp", fields)
        remotes.begin(
            "vault",
            "crypt",
            {"remote": "ssh-base:", "password": "Disposable-crypt-password!"},
            acknowledge_crypt=True,
        )
        # The selected rclone enforces configured trust through the wrapper.
        known.write_text("", encoding="ascii")
        config = Path(service.repository.active().path)
        before = config.read_bytes()
        assert (
            connection(remotes, selected(remotes, "vault")).state
            == ConnectionState.TRUST
        )
        assert not authenticated.is_set()
        assert config.read_bytes() == before
        assert not tuple((service.repository.directory / "remote-tests").iterdir())
    binding = service.verified_active()
    with remotes.controller(binding).running() as rc:
        rc.call(
            "config/create",
            {
                "name": "inline",
                "type": "alias",
                "parameters": {"remote": ":s3,access_key_id=secret-inline-key:bucket"},
                "opt": {"nonInteractive": True},
            },
        )
    service.reload()
    editor = remotes.editor(selected(remotes, "inline"))
    assert "remote" not in editor.values and "secret-inline-key" not in repr(editor)
    assert "remote" in editor.present


@pytest.mark.integration
def test_candidate_cannot_silently_retarget_wrapper(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    remotes.begin("base", "local", {})
    remotes.begin("other", "local", {})
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    original_call = ConfigController.call

    def call(rc, route, values):
        result = original_call(rc, route, values)
        if route == "config/create" and values.get("name") == "alias":
            original_call(
                rc,
                "config/update",
                {
                    "name": "alias",
                    "parameters": {"remote": "other:"},
                    "opt": {"nonInteractive": True},
                },
            )
        return result

    monkeypatch.setattr(ConfigController, "call", call)
    with pytest.raises(OperationError) as error:
        remotes.begin("alias", "alias", {"remote": "base:"})
    assert error.value.issue == Issue.CONFIG_INVALID
    assert original.read_bytes() == before and not service.repository.pending()
