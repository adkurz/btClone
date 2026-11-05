"""One fresh RC read supplies both views; later actions retain live authority."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready

from btclone.application.configurations import ConfigBindingService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_rc import ConfigController
from btclone.infrastructure.remote_repository import RemoteRepository


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_one_read_overview_and_saved_result_keep_live_authority(
    configs, monkeypatch, mode, source
):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    created = remotes.begin("selected", "local", {"nounc": "true"})
    selected = next(r for r in created.remotes if r.name == "selected")
    calls = []
    original = ConfigController.call

    def call(controller, route, values):
        calls.append(route)
        return original(controller, route, values)

    monkeypatch.setattr(ConfigController, "call", call)
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    view = service.reload()
    assert view.state == ConfigState.READY
    assert view.remote_rows == created.remotes
    assert calls == ["core/version", "config/dump"]
    assert path.read_bytes() == before
    assert all(
        row.config_id == view.binding.config_id
        and row.revision == view.binding.observation.sha256
        for row in view.remote_rows
    )
    assert "freshest-unrelated-token" not in repr(view)

    draft = remotes.begin(
        selected.name, selected.backend, {"nounc": "false"}, selected, defer_save=True
    )
    assert draft.ready_to_save and draft.config_view is None
    assert path.read_bytes() == before
    saved = remotes.save_setup()
    assert saved.config_view.state == ConfigState.READY
    assert saved.config_view.remote_rows == saved.remotes
    current = next(r for r in saved.remotes if r.remote_id == selected.remote_id)
    assert current.revision != selected.revision
    assert not service.repository.pending()

    # An independent real rclone writer changes the file after the returned view.
    with remotes.controller(service.verified_active()).running() as rc:
        rc.call(
            "config/create", {"name": "external", "type": "local", "parameters": {}}
        )
    external_bytes = path.read_bytes()
    with pytest.raises(OperationError) as stale:
        remotes.editor(current)
    assert stale.value.issue == Issue.CONFIG_CONFLICT
    calls.clear()
    changed = service.reload()
    assert changed.state == ConfigState.READY
    assert {row.name for row in changed.remote_rows} >= {"external", "selected"}
    assert (
        next(r for r in changed.remote_rows if r.name == "selected").remote_id
        == current.remote_id
    )
    assert calls == ["core/version", "config/dump"]
    assert path.read_bytes() == external_bytes
    with pytest.raises(OperationError) as stale:
        remotes.editor(current)
    assert stale.value.issue == Issue.REMOTE_STALE

    if mode == ConfigProtectionMode.ENCRYPTED:
        service.secrets.delete(changed.binding.credential)
        calls.clear()
        locked = service.reload()
        assert locked.state == ConfigState.LOCKED and locked.remote_rows is None
        assert not calls
    else:
        monkeypatch.setenv("HOME", str(path.parent / "changed-context"))
        unavailable = service.reload()
        assert unavailable.state == ConfigState.CHANGED
        assert unavailable.remote_rows is None


@pytest.mark.integration
@pytest.mark.parametrize("fault", ["after_read", "after_rows", "identity_store"])
def test_overview_never_delivers_rows_after_conflict_or_reconciliation_failure(
    configs, monkeypatch, fault
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    view = service.reload()
    path = Path(view.binding.path)
    before = path.read_bytes()
    if fault == "after_read":
        original = service.definitions

        def read(binding):
            result = original(binding)
            path.write_bytes(before + b"\n# external change\n")
            return result

        monkeypatch.setattr(service, "definitions", read)
    else:
        original = RemoteRepository.refresh_metadata

        def reconcile(self, *args):
            if fault == "identity_store":
                raise OperationError(Issue.STATE_STORAGE)
            rows = original(self, *args)
            path.write_bytes(before + b"\n# external change\n")
            return rows

        monkeypatch.setattr(RemoteRepository, "refresh_metadata", reconcile)
    failed = service.reload()
    assert failed.state == (
        ConfigState.UNAVAILABLE if fault == "identity_store" else ConfigState.CHANGED
    )
    assert failed.remote_rows is None and failed.remotes == ()
    assert path.read_bytes() == (
        before if fault == "identity_store" else before + b"\n# external change\n"
    )


@pytest.mark.integration
def test_overview_rejects_wrong_binding_and_cancellation(configs, monkeypatch):
    service, _, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    view = service.reload()
    with pytest.raises(OperationError) as conflict:
        service.with_remote_rows(
            replace(
                view,
                binding=replace(view.binding, cwd=str(Path(view.binding.cwd).parent)),
            )
        )
    assert conflict.value.issue == Issue.CONFIG_CONFLICT
    service.cancel.set()
    try:
        with pytest.raises(OperationError) as cancelled:
            service.with_remote_rows(view)
        assert cancelled.value.issue == Issue.CANCELLED
    finally:
        service.cancel.clear()


@pytest.mark.parametrize("state", [s for s in ConfigState if s != ConfigState.READY])
def test_unready_overview_does_not_probe_or_create_remote_rows(state):
    service = ConfigBindingService.__new__(ConfigBindingService)
    view = ConfigView(None, state)
    assert service.with_remote_rows(view) is view
    assert view.remote_rows is None
