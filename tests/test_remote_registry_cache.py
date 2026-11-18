"""Cache only verified executable schemas; keep configurations fresh and isolated."""

import threading
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_crypt_remotes_integration import external_remote_change, ready

from btclone.application import remotes as remote_module
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_rc import ConfigController


@pytest.fixture
def registry(monkeypatch):
    context = SimpleNamespace(executable="C:/selected.exe", executable_hash="a" * 64)
    target = RemoteService.__new__(RemoteService)
    target.service = SimpleNamespace(
        context=lambda binding: context, cancel=threading.Event()
    )
    target._registry_cache = None
    binding = SimpleNamespace(cwd="C:/fixtures", location_context=())
    queries, verifications = [], []
    response = {"providers": [{"Name": "local", "Options": []}]}

    @contextmanager
    def verified(value, cancel):
        verifications.append((value.executable, value.executable_hash))
        if cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        yield Path(value.executable)

    def call(route, values):
        assert route == "config/providers" and values == {}
        queries.append(route)
        return response

    @contextmanager
    def running():
        yield SimpleNamespace(call=call)

    monkeypatch.setattr(
        target, "controller", lambda binding: SimpleNamespace(running=running)
    )
    monkeypatch.setattr(remote_module, "verified_executable", verified)
    context.binding = binding
    return target, context, response, queries, verifications


def test_schema_reused_across_bindings_but_every_hit_checks_executable(registry):
    target, _, _, queries, verifications = registry
    first = target.registry(object())
    assert target.registry(object()) is first
    assert target.registry(object()) is first
    assert len(queries) == 1 and len(verifications) == 2


@pytest.mark.parametrize("changed", ["path", "hash", "cwd", "environment"])
def test_selection_change_evicts_the_only_entry(registry, changed):
    target, context, _, queries, _ = registry
    original = (
        context.executable,
        context.executable_hash,
        context.binding.cwd,
        context.binding.location_context,
    )
    first = target.registry(None)
    if changed == "path":
        context.executable = "C:/another.exe"
    elif changed == "hash":
        context.executable_hash = "b" * 64
    elif changed == "cwd":
        context.binding.cwd = "C:/elsewhere"
    else:
        context.binding.location_context = (("HOME", "C:/another-home"),)
    assert target.registry(None) == first
    assert len(queries) == 2
    (
        context.executable,
        context.executable_hash,
        context.binding.cwd,
        context.binding.location_context,
    ) = original
    target.registry(None)
    assert len(queries) == 3


def test_malformed_query_is_not_cached_and_can_be_retried(registry):
    target, _, response, queries, _ = registry
    response["providers"] = []
    with pytest.raises(OperationError) as failure:
        target.registry(None)
    assert failure.value.issue == Issue.REMOTE_METADATA
    response["providers"] = [{"Name": "local"}]
    assert target.registry(None)[0].name == "local"
    assert len(queries) == 2


def test_selection_change_during_query_cannot_publish_schema_for_old_executable(
    registry, monkeypatch
):
    target, context, _, queries, _ = registry
    controller = target.controller

    @contextmanager
    def changed():
        with controller(None).running() as active:
            yield active
        context.executable_hash = "b" * 64

    monkeypatch.setattr(
        target, "controller", lambda binding: SimpleNamespace(running=changed)
    )
    with pytest.raises(OperationError) as failure:
        target.registry(None)
    assert failure.value.issue == Issue.CHANGED
    monkeypatch.setattr(target, "controller", controller)
    target.registry(None)
    assert len(queries) == 2


def test_query_failure_evicts_previous_selection_and_is_retryable(
    registry, monkeypatch
):
    target, context, _, queries, _ = registry
    target.registry(None)
    controller = target.controller
    context.executable = "C:/another.exe"

    @contextmanager
    def failed():
        raise OperationError(Issue.RC)
        yield

    monkeypatch.setattr(
        target, "controller", lambda binding: SimpleNamespace(running=failed)
    )
    with pytest.raises(OperationError) as failure:
        target.registry(None)
    assert failure.value.issue == Issue.RC
    context.executable = "C:/selected.exe"
    monkeypatch.setattr(target, "controller", controller)
    target.registry(None)
    assert len(queries) == 2


@pytest.mark.parametrize("fault", ["cancel", "changed"])
def test_cache_hit_never_hides_failed_executable_validation(
    registry, monkeypatch, fault
):
    target, _, _, queries, _ = registry
    target.registry(None)
    real = remote_module.verified_executable
    if fault == "cancel":
        target.service.cancel.set()
    else:

        @contextmanager
        def changed(*args):
            raise OperationError(Issue.CHANGED)
            yield

        monkeypatch.setattr(remote_module, "verified_executable", changed)
    with pytest.raises(OperationError) as failure:
        target.registry(None)
    assert failure.value.issue == (
        Issue.CANCELLED if fault == "cancel" else Issue.CHANGED
    )
    target.service.cancel.clear()
    monkeypatch.setattr(remote_module, "verified_executable", real)
    target.registry(None)
    assert len(queries) == 2


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_schema_cache_keeps_source_revisions_and_credentials_authoritative(
    configs, monkeypatch, mode, source
):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    calls = []
    original = ConfigController.call

    def call(controller, route, values):
        calls.append(route)
        return original(controller, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    binding = service.verified_active()
    first = remotes.registry(binding)
    assert remotes.registry(binding) is first
    remotes.begin("new-local", "local", {})
    previous = remotes.catalog()
    assert previous.providers is first
    assert calls.count("config/providers") == 1
    active = service.repository.active()
    path = Path(active.path)
    before = path.read_bytes()
    edited = external_remote_change(
        remotes, "create", "external-local", {}, type="local"
    )
    assert edited != before
    assert service.repository.active() == active
    current = remotes.catalog()
    assert current.providers is first and current.config_id == active.config_id
    assert {row.name for row in current.remotes} == {
        *(row.name for row in previous.remotes),
        "external-local",
    }
    assert calls.count("config/providers") == 1
    refreshed = service.verified_active()
    assert refreshed.observation != active.observation
    assert refreshed.observation.protection == mode
    assert {row.revision for row in current.remotes} == {refreshed.observation.sha256}
    if mode == ConfigProtectionMode.ENCRYPTED:
        service.secrets.delete(refreshed.credential)
        with pytest.raises(OperationError) as failure:
            remotes.list()
        assert failure.value.issue == Issue.CONFIG_LOCKED
    assert path.read_bytes() == edited
