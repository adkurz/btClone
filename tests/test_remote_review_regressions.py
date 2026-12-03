"""Live remote operations, safe readback and actual upstream defaults."""

import json
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from test_crypt_remotes_integration import external_remote_change

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_testing import test_connection as connection
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState, Option
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.paths import prepare_private_directory
from btclone.infrastructure.provider_metadata import providers
from btclone.infrastructure.remote_repository import safe_backend


def ready(configs, mode=ConfigProtectionMode.PLAINTEXT):
    service, root = configs
    ConfigTransactions(service).create(
        None,
        ConfigSourceMode.MANAGED_PRIVATE,
        mode,
        "isolated-test-password" if mode == ConfigProtectionMode.ENCRYPTED else None,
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
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_connection_uses_external_edit_without_reloading(configs, mode):
    service, remotes, root, _ = ready(configs, mode)
    found = root / "reachable"
    found.mkdir()
    (remote,) = (
        row
        for row in remotes.begin("probe", "alias", {"remote": str(found)}).remotes
        if row.name == "probe"
    )
    assert connection(remotes, remote).state == ConnectionState.SUCCESS

    written = external_remote_change(
        remotes, "update", remote.name, {"remote": str(root / "missing")}
    )
    result = connection(remotes, remote)
    assert result.state == ConnectionState.PATH
    assert result.remote.remote_id == remote.remote_id
    assert result.remote.revision != remote.revision
    assert Path(service.repository.active().path).read_bytes() == written
    assert not (service.repository.directory / "remote-tests").exists()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_large_legacy_work_inventory_allows_live_setup_test_and_rewrite(configs, mode):
    service, remotes, root, remote = ready(configs, mode)
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    state = service.repository.directory
    drafts = state / "config-transactions" / "remote-drafts"
    snapshots = state / "remote-tests"
    receipts = state / "config-work"
    for directory in (drafts, snapshots):
        prepare_private_directory(directory)
        for index in range(101):
            (directory / str(index)).mkdir()
    for index in range(1001):
        (receipts / f"unknown-{index}").touch()
    retained = {
        directory: set(directory.iterdir())
        for directory in (drafts, snapshots, receipts)
    }

    assert service.reload().state == ConfigState.READY
    assert connection(remotes, remote, str(root)).state == ConnectionState.SUCCESS
    result = remotes.begin("newremote", "local", {}, ask_all=True)
    assert result.question
    written = path.read_bytes()
    assert written != before
    aborted = remotes.abort()
    assert aborted is not None
    assert {row.name for row in aborted.remotes} == {remote.name, "newremote"}
    assert path.read_bytes() == written
    assert remotes.setup is None
    view = ConfigTransactions(service).save()
    assert (
        view.state == ConfigState.READY and view.binding.observation.protection == mode
    )
    assert {row.name for row in remotes.list()} == {remote.name, "newremote"}
    assert {directory: set(directory.iterdir()) for directory in retained} == retained


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_readback_keeps_unset_written_before_a_failed_update(
    configs, monkeypatch, mode
):
    service, remotes, _, remote = ready(configs, mode)
    untouched = remotes.begin("untouched", "local", {"nounc": "true"})
    before = service.definitions(service.verified_active())
    original_call = ConfigController.call

    def call(rc, route, values):
        if route == "config/update":
            raise OperationError(Issue.REMOTE_SETUP)
        return original_call(rc, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    with pytest.raises(OperationError, match=Issue.REMOTE_SETUP):
        remotes.begin(
            remote.name, remote.backend, {"description": "change"}, remote, ("nounc",)
        )
    assert remotes.setup is None
    result = remotes.readback()
    assert result.config_view.state == ConfigState.READY
    assert {row.remote_id for row in result.remotes} == {
        row.remote_id for row in untouched.remotes
    }
    del before[remote.name]["nounc"]
    assert service.definitions(service.verified_active()) == before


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
    assert diagnostics.values == {"host": "127.0.0.1", "user": "private-user"}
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
def test_create_catalog_cannot_cross_configurations(configs):
    service, remotes, root, _ = ready(configs)
    catalog = remotes.catalog()
    assert len(catalog.providers) >= 60
    original = Path(service.verified_active().path)
    before = original.read_bytes()
    other = root / "other.conf"
    contents = b"[other]\ntype = local\n"
    write_private(other, contents)
    service.accept(service.inspect(other, ConfigSourceMode.EXPLICIT_PATH).binding)
    assert service.verified_active().config_id != catalog.config_id

    with pytest.raises(OperationError, match=Issue.REMOTE_STALE):
        remotes.begin("not-created", "local", {}, expected_config_id=catalog.config_id)
    assert original.read_bytes() == before
    assert other.read_bytes() == contents
