"""Real deferred setup, final save guards and pre-publication recovery."""

import time
from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready

from btclone.application.remote_oauth import request_cancel
from btclone.application.transfers import TransferService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_work import release


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_draft_needs_explicit_save(configs, monkeypatch, mode, source):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    rows = remotes.list()
    backups = service.repository.backups()
    result = remotes.begin("draft-local", "local", {}, defer_save=True)
    assert result.ready_to_save and result.question is None and not result.remotes
    assert path.read_bytes() == before and remotes.setup.validated_hash
    assert not remotes.auth_committing.is_set()
    assert "draft-local" not in service.definitions(service.repository.active())
    assert service.repository.pending() is None
    assert service.repository.backups() == backups
    assert service.reload().remote_rows == remotes.list() == rows
    with pytest.raises(OperationError, match=Issue.REMOTE_SETUP):
        remotes.begin("another-draft", "local", {}, defer_save=True)
    result = remotes.save_setup()
    assert not result.ready_to_save and result.question is None
    assert any(remote.name == "draft-local" for remote in result.remotes)
    assert service.repository.active().path == str(path)
    assert service.repository.active().observation.protection == mode
    assert service.repository.pending() is None and remotes.setup is None
    assert not request_cancel(remotes)


@pytest.mark.integration
@pytest.mark.parametrize(
    ("mode", "fault"),
    [
        (mode, fault)
        for mode in ConfigProtectionMode
        for fault in (
            "cancel",
            "expiry",
            "candidate",
            "external_write",
            "missing_credential",
            "restart",
            "transfer",
        )
        if fault != "missing_credential" or mode == ConfigProtectionMode.ENCRYPTED
    ],
)
def test_draft_save_refuses_stale_or_unavailable_authority(
    configs, monkeypatch, mode, fault
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    rows = remotes.list()
    assert remotes.begin("draft-local", "local", {}, defer_save=True).ready_to_save
    draft = Path(remotes.setup.pending.candidate)
    if fault == "cancel":
        assert request_cancel(remotes)
    elif fault == "expiry":
        remotes.setup.started = time.monotonic() - 601
    elif fault == "candidate":
        candidate = Path(remotes.setup.pending.candidate)
        candidate.write_bytes(
            candidate.read_bytes() + b"\n# draft altered after review\n"
        )
    elif fault == "external_write":
        before += b"\n# original changed after authorization\n"
        path.write_bytes(before)
    elif fault == "missing_credential":
        service.secrets.delete(service.repository.active().credential)
    elif fault == "restart":
        # Replacing a service in this process cannot close the native ownership
        # handle as process exit would. Keep the draft, release its old owner.
        release(service.repository.directory, draft)
        remotes = type(remotes)(service)
        reloaded = service.reload(startup=True)
        assert reloaded.state == ConfigState.READY and reloaded.remote_rows == rows
        assert path.read_bytes() == before and service.repository.pending() is None
        assert draft.exists() and remotes.setup is None
        with pytest.raises(OperationError, match=Issue.REMOTE_SETUP):
            remotes.save_setup()
        return
    elif fault == "transfer":
        TransferService(service).launching = True
    with pytest.raises(OperationError) as error:
        remotes.save_setup()
    expected = {
        "cancel": Issue.CANCELLED,
        "expiry": Issue.TIMEOUT,
        "candidate": Issue.CONFIG_CONFLICT,
        "external_write": Issue.CONFIG_CONFLICT,
        "missing_credential": Issue.CONFIG_LOCKED,
        "transfer": Issue.REMOTE_CREATE_TRANSFER,
    }
    assert error.value.issue == expected[fault]
    assert path.read_bytes() == before and remotes.setup is None
    assert service.repository.pending() is None and not draft.parent.exists()


@pytest.mark.integration
def test_save_without_validated_draft_is_rejected(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    before = Path(service.repository.active().path).read_bytes()
    with pytest.raises(OperationError) as error:
        remotes.save_setup()
    assert error.value.issue == Issue.REMOTE_SETUP
    result = remotes.begin("draft-local", "local", {}, ask_all=True, defer_save=True)
    assert result.question is not None and not result.ready_to_save
    with pytest.raises(OperationError) as error:
        remotes.save_setup()
    assert error.value.issue == Issue.REMOTE_SETUP
    remotes.abort()
    assert Path(service.repository.active().path).read_bytes() == before


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "phase", ["prepared", "validated", "commit_intent", "written", "external"]
)
def test_startup_retires_only_unchanged_legacy_pre_intent_edits(
    configs, monkeypatch, mode, phase
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    rows = remotes.list()
    binding = service.repository.active()
    path = Path(binding.path)
    before = path.read_bytes()
    pending, _ = remotes.transactions.commit.prepare(
        binding, path, mode, None, "replace"
    )
    if phase == "external":
        before += b"\n# external writer during legacy edit\n"
        path.write_bytes(before)
    else:
        pending = replace(pending, phase=phase)
        service.repository.update(pending)

    view = service.reload(startup=True)
    if phase in {"prepared", "validated"}:
        assert view.state == ConfigState.READY and view.remote_rows == rows
        assert service.repository.pending() is None
        with service.repository.connect() as db:
            assert db.execute(
                "SELECT id FROM history WHERE id=?", (pending.operation_id,)
            ).fetchone()
    else:
        assert view.state == ConfigState.RECOVERY and view.remote_rows is None
        assert service.repository.pending() == pending
    assert path.read_bytes() == before
    assert Path(pending.candidate).is_file()


@pytest.mark.integration
def test_other_remote_write_keeps_draft_but_invalidates_its_revision(
    configs, monkeypatch
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    original = remotes.list()[0]
    assert remotes.begin("draft-local", "local", {}, defer_save=True).ready_to_save
    draft = Path(remotes.setup.pending.candidate)
    remotes.basic("duplicate", original, "another-remote")
    assert remotes.setup is not None and draft.is_file()

    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        remotes.save_setup()
    assert service.repository.pending() is None and not draft.parent.exists()
    assert {row.name for row in remotes.list()} == {original.name, "another-remote"}
