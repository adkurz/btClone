"""Real deferred setup, final save guards and pre-publication recovery."""

import time
from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import external_remote_change, ready, selected

from btclone.application import config_commit
from btclone.application.config_transactions import ConfigTransactions
from btclone.application.remote_oauth import request_cancel
from btclone.application.remote_operations import apply_definition
from btclone.application.transfers import TransferService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import RemoteDraftCleanupError
from btclone.infrastructure.config_files import digest
from btclone.infrastructure.config_work import release


def test_reapplying_reviewed_definition_handles_removal_and_provider_refusal():
    from unittest.mock import Mock

    rc = Mock()
    apply_definition(rc, "disk", {"type": "local", "nounc": "true"}, {"type": "local"})
    rc.call.assert_called_once_with("config/unset", {"name": "disk", "keys": ["nounc"]})
    rc.call.return_value = {"State": "new question"}
    with pytest.raises(OperationError, match=Issue.REMOTE_UNSUPPORTED):
        apply_definition(rc, "disk", None, {"type": "local"})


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
            "name_collision",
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
    elif fault == "name_collision":
        before = external_remote_change(
            remotes,
            "create",
            "draft-local",
            {"description": "created elsewhere"},
            type="local",
        )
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
        "name_collision": Issue.CONFIG_CONFLICT,
        "missing_credential": Issue.CONFIG_LOCKED,
        "transfer": Issue.REMOTE_CREATE_TRANSFER,
    }
    assert error.value.issue == expected[fault]
    assert path.read_bytes() == before and remotes.setup is None
    assert service.repository.pending() is None and not draft.parent.exists()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("editing", [False, True])
def test_draft_preserves_unrelated_rclone_writes(
    configs, monkeypatch, mode, source, editing
):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    unrelated = remotes.begin("elsewhere", "local", {}).remotes
    unrelated_id = next(row.remote_id for row in unrelated if row.name == "elsewhere")
    remote = None
    if editing:
        remotes.begin("draft", "local", {"nounc": "false"})
        remote = selected(remotes, "draft")
    result = remotes.begin("draft", "local", {"nounc": "true"}, remote, defer_save=True)
    assert result.ready_to_save
    original_draft = Path(remotes.setup.pending.candidate)
    external_remote_change(remotes, "update", "elsewhere", {"token": "new-token"})
    latest = external_remote_change(
        remotes, "create", "added-outside", {}, type="local"
    )
    if editing:
        assert service.reload().state == ConfigState.READY
    result = remotes.save_setup()
    rows = {row.name: row for row in result.remotes}
    definitions = service.definitions(service.verified_active())
    assert definitions["elsewhere"]["token"] == "new-token"
    assert rows["elsewhere"].remote_id == unrelated_id
    assert definitions["added-outside"] == {"type": "local"}
    assert definitions["draft"] == {"type": "local", "nounc": "true"}
    if remote is not None:
        assert rows["draft"].remote_id == remote.remote_id
    backup = next(
        b for b in service.repository.backups() if Path(b.path).read_bytes() == latest
    )
    assert backup.binding.observation.protection == mode
    assert not original_draft.parent.exists()
    assert not service.repository.pending() and remotes.setup is None


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("changed", ["base", "draft"])
def test_draft_rejects_changed_remote_or_dependency(
    configs, monkeypatch, mode, changed
):
    service, remotes, _ = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("base", "local", {})
    remotes.begin("draft", "alias", {"remote": "base:old"})
    remote = selected(remotes, "draft")
    assert remotes.begin(
        "draft", "alias", {"remote": "base:new"}, remote, defer_save=True
    ).ready_to_save
    latest = external_remote_change(
        remotes, "update", changed, {"description": "external"}
    )
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        remotes.save_setup()
    assert Path(service.repository.active().path).read_bytes() == latest
    assert not service.repository.pending() and remotes.setup is None


@pytest.mark.integration
@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_rebased_draft_keeps_a_later_writer_and_recovery_candidate(
    configs, monkeypatch, cleanup_failure
):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    assert remotes.begin("draft", "local", {}, defer_save=True).ready_to_save
    draft = Path(remotes.setup.pending.candidate)
    child = draft.parent / "keep.txt"
    if cleanup_failure:
        child.write_bytes(b"unrecognized file")
    first = external_remote_change(remotes, "create", "first", {}, type="local")
    write = config_commit.commit_bytes
    latest = b""

    def late_writer(path, expected, data):
        nonlocal latest
        assert expected == digest(first)
        latest = external_remote_change(remotes, "create", "second", {}, type="local")
        return write(path, expected, data)

    monkeypatch.setattr(config_commit, "commit_bytes", late_writer)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT) as error:
        remotes.save_setup()
    assert isinstance(error.value, RemoteDraftCleanupError) == cleanup_failure
    pending = service.repository.pending()
    assert (
        pending.phase == "commit_intent"
        and pending.before.observation.sha256 == digest(first)
    )
    assert Path(pending.candidate).is_file() and not draft.exists()
    if cleanup_failure:
        assert child.read_bytes() == b"unrecognized file"
    else:
        assert not draft.parent.exists()
    assert Path(service.repository.active().path).read_bytes() == latest


@pytest.mark.integration
def test_catalog_can_open_from_fresh_source(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    original = service.repository.active()
    unrelated = selected(remotes, "unrelated")
    external_remote_change(remotes, "delete", "unrelated", {})
    latest = external_remote_change(remotes, "create", "elsewhere", {}, type="local")
    catalog = remotes.catalog()
    assert service.repository.active() == original
    assert {row.name for row in catalog.remotes} == {"elsewhere"}
    assert remotes.begin(
        "draft",
        "local",
        {},
        expected_scope=(catalog.config_id, catalog.revision),
        defer_save=True,
    ).ready_to_save
    candidate = Path(remotes.setup.pending.candidate)
    assert remotes.identities.contains(unrelated)
    assert Path(original.path).read_bytes() == latest
    result = remotes.save_setup()
    assert {row.name for row in result.remotes} == {"draft", "elsewhere"}
    assert not remotes.identities.contains(unrelated)
    assert not candidate.parent.exists()


@pytest.mark.integration
def test_draft_does_not_follow_new_config_protection(configs, monkeypatch):
    with monkeypatch.context() as plaintext:
        service, remotes, _ = ready(
            configs,
            ConfigProtectionMode.PLAINTEXT,
            ConfigSourceMode.EXPLICIT_PATH,
            plaintext,
        )
        assert remotes.begin("draft", "local", {}, defer_save=True).ready_to_save
    converted = ConfigTransactions(service).change_protection(
        ConfigProtectionMode.ENCRYPTED, "Disposable-config-unlock!"
    )
    path = Path(converted.binding.path)
    before = path.read_bytes()
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        remotes.save_setup()
    assert path.read_bytes() == before
    assert service.repository.active() == converted.binding
    assert not service.repository.pending() and remotes.setup is None


@pytest.mark.integration
def test_independent_setup_and_duplicate_with_unknown_backend(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    path = Path(service.repository.active().path)
    with path.open("ab") as config:
        config.write(b"\n[future]\ntype = future_backend\n")
    assert service.reload().state == ConfigState.READY
    remotes.begin("alias", "alias", {"remote": "unrelated:"})
    result = remotes.basic("duplicate", selected(remotes, "alias"), "copy")
    assert {"future", "alias", "copy"} <= {row.name for row in result.remotes}
    definitions = service.definitions(service.verified_active())
    assert definitions["future"] == {"type": "future_backend"}
    assert definitions["alias"] == definitions["copy"]
    with pytest.raises(OperationError, match=Issue.REMOTE_DEPENDENCY):
        remotes.basic("delete", selected(remotes, "unrelated"))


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
def test_other_remote_write_keeps_draft_and_is_preserved_on_save(configs, monkeypatch):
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

    remotes.save_setup()
    assert service.repository.pending() is None and not draft.parent.exists()
    rows = {row.name: row for row in remotes.list()}
    assert rows.keys() == {original.name, "another-remote", "draft-local"}
    assert rows[original.name].remote_id == original.remote_id


@pytest.mark.integration
def test_rebased_save_reports_failed_cleanup_of_original_draft(configs, monkeypatch):
    service, remotes, _ = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    assert remotes.begin("reviewed", "local", {}, defer_save=True).ready_to_save
    draft = Path(remotes.setup.pending.candidate)
    unrelated = draft.with_name("unknown.txt")
    unrelated.write_bytes(b"retain this file")
    external_remote_change(remotes, "create", "elsewhere", {}, type="local")

    result = remotes.save_setup()

    assert result.config_view.cleanup_failed
    assert {row.name for row in result.remotes} >= {"reviewed", "elsewhere"}
    assert not draft.exists() and unrelated.read_bytes() == b"retain this file"
    assert not service.repository.pending()
