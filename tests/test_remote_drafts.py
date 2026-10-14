"""Real deferred setup, final save guards and pre-publication recovery."""

import time
from pathlib import Path

import pytest
from test_phase5_remotes import ready

from rclone_manager.application.config_transactions import ConfigTransactions
from rclone_manager.application.remote_oauth import request_cancel
from rclone_manager.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from rclone_manager.domain.models import Issue, OperationError


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_draft_needs_explicit_save(configs, monkeypatch, mode, source):
    service, remotes, _ = ready(configs, mode, source, monkeypatch)
    path = Path(service.repository.active().path)
    before = path.read_bytes()
    result = remotes.begin("draft-local", "local", {}, defer_save=True)
    assert result.ready_to_save and result.question is None and not result.remotes
    assert path.read_bytes() == before and remotes.setup.validated_hash
    assert not remotes.auth_committing.is_set()
    assert "draft-local" not in service.definitions(service.repository.active())
    # The active journal also blocks unrelated manager operations during review.
    with pytest.raises(OperationError) as guarded:
        remotes.list()
    assert guarded.value.issue == Issue.CONFIG_RECOVERY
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
    assert remotes.begin("draft-local", "local", {}, defer_save=True).ready_to_save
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
        # Lose only the transient continuation, as after a process exit. The
        # durable pre-intent journal must retire this draft, never publish it.
        remotes.setup = None
        ConfigTransactions(service).reconcile()
        assert path.read_bytes() == before and service.repository.pending() is None
        return
    with pytest.raises(OperationError) as error:
        remotes.save_setup()
    expected = {
        "cancel": Issue.CANCELLED,
        "expiry": Issue.TIMEOUT,
        "candidate": Issue.CONFIG_CONFLICT,
        "external_write": Issue.CONFIG_CONFLICT,
        "missing_credential": Issue.CONFIG_LOCKED,
    }
    assert error.value.issue == expected[fault]
    assert path.read_bytes() == before and remotes.setup is None
    assert not service.repository.pending() or fault == "external_write"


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
