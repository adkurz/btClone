"""Final review: source races, mode/readback checks and actual upstream defaults."""

import json
import subprocess
import threading
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_testing import test_connection as connection
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Option
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.provider_metadata import providers
from btclone.infrastructure.remote_repository import safe_backend


def ready(configs):
    service, root = configs
    ConfigTransactions(service).create(
        None, ConfigSourceMode.MANAGED_PRIVATE, ConfigProtectionMode.PLAINTEXT
    )
    remotes = RemoteService(service)
    remote = remotes.begin("localfixture", "local", {"nounc": "true"}).remotes[0]
    return service, remotes, root, remote


@pytest.mark.integration
def test_actual_scalar_defaults_and_case_distinct_names(configs, external_rclone):
    raw = json.loads(
        subprocess.check_output(
            [
                external_rclone,
                "config",
                "providers",
                "--config",
                "NUL",
                "--ask-password=false",
            ]
        )
    )
    parsed = providers({"providers": raw})
    kinds = {"bool", "int", "uint", "SizeSuffix", "Duration", "Tristate", "float64"}
    for provider in parsed:
        for option in provider.options:
            if option.password:
                assert option.secret
            if option.kind in kinds and option.default:
                assert option.validate(option.default) == option.default
    service, remotes, _, remote = ready(configs)
    result = remotes.begin("LocalFixture", "local", {})
    assert {r.name for r in result.remotes} == {"LocalFixture", remote.name}
    assert len({r.remote_id for r in result.remotes}) == 2
    assert RemoteService(service).list() == result.remotes
    assert safe_backend("google cloud storage") == "google cloud storage"
    assert safe_backend("secret\nvalue") == ""


def test_provider_variant_type_and_secret_policy():
    assert Option("variant", "", provider="first,second").applies_to("second")
    assert not Option("variant", "", provider="!first,second").applies_to("first")
    assert Option("variant", "", provider="!first,second").applies_to("third")


@pytest.mark.integration
def test_snapshot_rejects_external_write_before_backend_contact(configs, monkeypatch):
    service, remotes, root, remote = ready(configs)
    original = Path(service.repository.active().path)
    external = b"[localfixture]\ntype = local\nchanged = independent-writer\n"
    from btclone.application import remote_testing

    read = remote_testing.read
    calls = []
    original_call = ConfigController.call

    def racing_read(path):
        if path == original:
            original.write_bytes(external)
        return read(path)

    def call(rc, route, values):
        calls.append(route)
        return original_call(rc, route, values)

    monkeypatch.setattr(remote_testing, "read", racing_read)
    monkeypatch.setattr(ConfigController, "call", call)
    with pytest.raises(OperationError) as error:
        connection(remotes, remote, str(root))
    assert error.value.issue == Issue.CONFIG_CONFLICT
    assert "operations/list" not in calls
    assert original.read_bytes() == external
    assert not list((service.repository.directory / "remote-tests").rglob("*.conf"))


@pytest.mark.integration
def test_snapshot_cleanup_and_crash_artifact_bound(configs):
    service, remotes, root, remote = ready(configs)
    assert connection(remotes, remote, str(root)).state == "success"
    directory = service.repository.directory / "remote-tests"
    assert not list(directory.iterdir())
    for index in range(100):
        (directory / str(index)).mkdir()
    with pytest.raises(OperationError) as error:
        connection(remotes, remote, str(root))
    assert error.value.issue == Issue.WORK_FILES_FULL
    assert len(list(directory.iterdir())) == 100


@pytest.mark.integration
def test_remote_draft_limit_preserves_live_config_and_retained_entries(configs):
    service, remotes, _, _ = ready(configs)
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    directory = service.repository.directory / "config-transactions" / "remote-drafts"
    directory.mkdir(parents=True, exist_ok=True)
    for index in range(100):
        (directory / str(index)).mkdir()

    with pytest.raises(OperationError, match=Issue.WORK_FILES_FULL):
        remotes.begin("blocked", "local", {})

    assert len(list(directory.iterdir())) == 100
    assert path.read_bytes() == before
    assert service.repository.pending() is None and remotes.setup is None


@pytest.mark.integration
def test_transaction_checks_receipt_space_before_recording_intent(configs, monkeypatch):
    from test_config_work import artifact

    service, _, _, _ = ready(configs)
    artifact(service)
    monkeypatch.setattr("btclone.infrastructure.config_work.RECEIPT_LIMIT", 2)
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    stages = service.repository.directory / "config-transactions"
    retained = set(stages.iterdir())

    with pytest.raises(OperationError, match=Issue.WORK_FILES_FULL):
        ConfigTransactions(service).save()

    assert path.read_bytes() == before
    assert service.repository.pending() is None
    assert set(stages.iterdir()) == retained

    monkeypatch.setattr("btclone.infrastructure.config_work.RECEIPT_LIMIT", 1)
    view = service.reload()
    assert view.state == ConfigState.UNAVAILABLE and view.work_files_full
    assert view.binding == service.repository.active()


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["mode", "permissions", "abort_changed"])
def test_invalid_candidate_and_changed_journal_preserve_original(configs, fault):
    service, remotes, _, remote = ready(configs)
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    result = remotes.begin("waiting", "local", {}, ask_all=True)
    assert result.question
    setup = remotes.setup
    candidate = remotes.candidate(setup)
    if fault == "abort_changed":
        binding = service.repository.active()
        pending, _ = remotes.transactions.commit.prepare(
            binding, original, binding.observation.protection, None, "replace"
        )
        remotes.abort()
        assert not Path(candidate.path).exists()
        assert service.repository.pending() == pending
        assert Path(pending.candidate).is_file()
    else:
        candidate = replace(
            candidate,
            observation=replace(
                candidate.observation,
                protection=ConfigProtectionMode.ENCRYPTED
                if fault == "mode"
                else ConfigProtectionMode.PLAINTEXT,
                private=fault != "permissions",
            ),
        )
        with pytest.raises(OperationError) as error:
            remotes.publish(setup.pending, candidate, {}, ())
        assert error.value.issue == Issue.CONFIG_INVALID
        remotes.abort()
    assert original.read_bytes() == before


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["remove_ignored", "untouched_changed"])
def test_false_mutation_success_never_commits(configs, monkeypatch, fault):
    service, remotes, _, remote = ready(configs)
    original = Path(service.repository.active().path)
    before = original.read_bytes()
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "config/unset" and fault == "remove_ignored":
            return {"removed": ["nounc"]}
        result = original_call(rc, route, values)
        if route == "config/update" and fault == "untouched_changed":
            original_call(
                rc,
                "config/update",
                {"name": remote.name, "parameters": {"nounc": "false"}},
            )
        return result

    monkeypatch.setattr(ConfigController, "call", call)
    with pytest.raises(OperationError):
        remotes.begin(
            remote.name,
            remote.backend,
            {"description": "change"},
            remote,
            ("nounc",) if fault == "remove_ignored" else (),
        )
    assert original.read_bytes() == before and not service.repository.pending()


@pytest.mark.parametrize(
    "route,issue",
    [
        ("config/providers", Issue.REMOTE_METADATA),
        ("config/update", Issue.REMOTE_SETUP),
        ("config/create", Issue.REMOTE_SETUP),
    ],
)
def test_backend_rejection_is_not_master_password_failure(monkeypatch, route, issue):
    rc = ConfigController(
        SimpleNamespace(binding=SimpleNamespace(credential=object())),
        None,
        threading.Event(),
    )
    rc.url = "http://127.0.0.1:1"
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            400, content=b'{"error":"secret backend failure"}'
        )
    )
    with httpx.Client(transport=transport, trust_env=False) as client:
        monkeypatch.setattr(rc, "_client", client)
        with pytest.raises(OperationError) as error:
            rc.call(route, {} if route == "config/providers" else {"name": "fixture"})
    assert error.value.issue == issue and "secret" not in str(error.value)


@pytest.mark.parametrize("route", ["job/status", "config/oauthstatus", "core/obscure"])
def test_unavailable_oauth_api_is_explicit(monkeypatch, route):
    rc = ConfigController(
        SimpleNamespace(binding=SimpleNamespace(credential=object())),
        None,
        threading.Event(),
    )
    rc.url = "http://127.0.0.1:1"
    transport = httpx.MockTransport(
        lambda _: httpx.Response(404, json={"error": "unsupported"})
    )
    with httpx.Client(transport=transport, trust_env=False) as client:
        monkeypatch.setattr(rc, "_client", client)
        with pytest.raises(OperationError) as error:
            rc.call(route, {})
    assert error.value.issue == Issue.REMOTE_UNSUPPORTED


@pytest.mark.integration
def test_unknown_backend_diagnostics_are_redacted(configs):
    service, remotes, _, _ = ready(configs)
    original = Path(service.repository.active().path)
    with original.open("ab") as stream:
        stream.write(b"\n[unknown]\ntype = future_backend\nsecret_field = never-show\n")
    service.reload()
    remote = next(r for r in remotes.list() if r.name == "unknown")
    editor = remotes.editor(remote, diagnostics=True)
    assert not editor.values and "secret_field" in editor.present
    assert "never-show" not in repr(editor)


@pytest.mark.integration
def test_sensitive_identifiers_populate_editor_but_key_bodies_stay_private(configs):
    service, remotes, _, _ = ready(configs)
    server = remotes.begin(
        "sensitive",
        "sftp",
        {
            "host": "127.0.0.1",
            "user": "private-user",
            "key_pem": "private-key-body",
        },
    ).remotes
    remote = next(r for r in server if r.name == "sensitive")
    editor = remotes.editor(remote)
    assert editor.values["host"] == "127.0.0.1"
    assert editor.values["user"] == "private-user"
    assert "key_pem" not in editor.values
    assert {"host", "user", "key_pem"} <= editor.present
    assert "private-user" not in repr(editor)
    assert "private-key-body" not in repr(editor)
    diagnostics = remotes.editor(remote, diagnostics=True)
    assert not diagnostics.values
    assert "private-user" not in repr(diagnostics)


@pytest.mark.integration
def test_legacy_credential_urls_are_hidden_and_can_be_corrected(configs):
    service, remotes, _, _ = ready(configs)
    original = Path(service.repository.active().path)
    with original.open("ab") as stream:
        stream.write(
            b"\n[legacy]\ntype = webdav\nurl = https://user:private-password@example.invalid/?sig=private-signature\n"
        )
    service.reload()
    remote = next(r for r in remotes.list() if r.name == "legacy")
    editor = remotes.editor(remote)
    assert "url" not in editor.values and "url" in editor.present
    assert "private-password" not in repr(editor)
    result = remotes.begin(
        remote.name, remote.backend, {"url": "https://example.invalid/"}, remote
    )
    assert any(r.remote_id == remote.remote_id for r in result.remotes)
    assert (
        service.definitions(service.verified_active())[remote.name]["url"]
        == "https://example.invalid/"
    )


@pytest.mark.integration
def test_create_catalog_cannot_cross_source_or_revision(configs, monkeypatch):
    service, remotes, _, _ = ready(configs)
    catalog = remotes.catalog()
    assert len(catalog.providers) >= 60
    scope = catalog.config_id, catalog.revision
    for stale in [(str(uuid4()), scope[1]), (scope[0], "0" * 64)]:
        with pytest.raises(OperationError) as error:
            remotes.begin("not-created", "local", {}, expected_scope=stale)
        assert error.value.issue == Issue.REMOTE_STALE
        assert not service.repository.pending()
    result = remotes.begin("scoped", "local", {}, expected_scope=scope)
    assert "scoped" in {r.name for r in result.remotes}
    original = remotes.registry

    def changed(binding):
        found = original(binding)
        with Path(binding.path).open("ab") as stream:
            stream.write(b"\n# independent metadata-time writer\n")
        return found

    monkeypatch.setattr(remotes, "registry", changed)
    with pytest.raises(OperationError) as error:
        remotes.catalog()
    assert error.value.issue == Issue.CONFIG_CONFLICT
