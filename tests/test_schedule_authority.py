"""Durable revision gates never bootstrap consent from changed remote settings."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_live_configuration import live as live
from test_live_configuration import token
from test_scheduler_service import scheduler as scheduler
from test_scheduling import NOW, occurrence
from test_scheduling import schedule as schedule

from btclone.application.schedule_authority import ScheduleAuthority
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import Schedule, ScheduleState
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.schedule_store import ScheduleStore, schedule_from


@pytest.fixture
def approved(live):
    evidence, definitions = live
    binding = evidence.binding
    profile = TransferProfile.new(
        binding.config_id, "approved", Endpoint("C:/source"), Endpoint("C:/target")
    )
    schedule = Schedule(
        profile,
        binding.source,
        binding.path,
        binding.cwd,
        (),
        automatic_run=True,
        state=ScheduleState.ENABLED,
        approval_revision=binding.observation.sha256,
    )
    transfers = MagicMock()
    transfers.configurations.definitions.return_value = definitions
    authority = ScheduleAuthority(transfers)
    authority.remember(schedule.schedule_id, evidence)
    return authority, schedule, binding, definitions, evidence


@pytest.mark.parametrize("change", ["target", "key", "account", "grant", "missing"])
def test_changed_dependency_never_renews_authority(approved, change):
    authority, schedule, binding, definitions, _ = approved
    if change == "target":
        definitions["wrapped"]["remote"] = "cloud:another-target"
    elif change == "key":
        definitions["wrapped"]["password"] = "different-key"
    elif change == "account":
        definitions["cloud"]["client_id"] = "different-account"
    elif change == "grant":
        definitions["cloud"]["token"] = token(refresh_token="different-grant")
    else:
        del definitions["cloud"]
    changed = replace(
        binding, observation=replace(binding.observation, sha256="b" * 64)
    )
    with pytest.raises(OperationError, match="schedule_changed"):
        authority.check(schedule, changed)


def test_token_renewal_and_unrelated_edits_preserve_authority_without_secret_state(
    approved,
):
    authority, schedule, binding, definitions, evidence = approved
    definitions["cloud"]["token"] = token(
        access_token="renewed", expiry="2026-10-29T10:00:00Z"
    )
    definitions["unrelated"]["type"] = "memory"
    changed = replace(
        binding, observation=replace(binding.observation, sha256="b" * 64)
    )
    assert authority.check(schedule, changed) == "b" * 64
    assert authority._evidence[schedule.schedule_id] is evidence
    assert "canary" not in repr(evidence)
    assert (
        authority.check(replace(schedule, approval_revision="b" * 64), changed)
        == "b" * 64
    )
    authority.transfers.configurations.definitions.assert_called_once_with(changed)


@pytest.mark.parametrize("changed", [False, True])
def test_restart_bootstraps_only_the_exact_approved_revision(
    approved, monkeypatch, changed
):
    authority, schedule, binding, _, evidence = approved
    authority.forget(schedule.schedule_id)
    prepared = MagicMock(
        return_value=SimpleNamespace(
            context=SimpleNamespace(binding=binding),
            configuration=evidence,
        )
    )
    monkeypatch.setattr("btclone.application.schedule_authority.prepare", prepared)
    if changed:
        binding = replace(
            binding, observation=replace(binding.observation, sha256="b" * 64)
        )
        with pytest.raises(OperationError, match="schedule_changed"):
            authority.check(schedule, binding)
        prepared.assert_not_called()
    else:
        assert authority.check(schedule, binding) == schedule.approval_revision
        prepared.assert_called_once()


@pytest.mark.parametrize("fault", ["binding", "evidence"])
def test_capture_cannot_approve_a_changed_snapshot(approved, monkeypatch, fault):
    authority, schedule, binding, _, evidence = approved
    monkeypatch.setattr(
        "btclone.application.schedule_authority.prepare",
        lambda *args, **kwargs: SimpleNamespace(
            context=SimpleNamespace(
                binding=replace(binding, cwd="C:/different")
                if fault == "binding"
                else binding
            ),
            configuration=None if fault == "evidence" else evidence,
        ),
    )
    with pytest.raises(OperationError, match="config_conflict"):
        authority.capture(schedule, binding)


def test_legacy_automation_requires_explicit_reapproval_on_startup(scheduler):
    schedule = scheduler.store.schedules()[0]
    scheduler.store.save(replace(schedule, automatic_run=True))
    scheduler.reconcile_profiles()
    saved = scheduler.store.schedules()[0]
    assert saved.state == ScheduleState.PAUSED and saved.issue == Issue.SCHEDULE_CHANGED
    assert saved.automatic_run and not saved.approval_revision
    scheduler.save(replace(saved, state=ScheduleState.ENABLED), NOW)
    assert scheduler.store.schedules()[0].approval_revision == "a" * 64


def test_missing_revision_cannot_be_reconstructed_from_current_definitions(approved):
    authority, schedule, binding, _, _ = approved
    with pytest.raises(OperationError, match="schedule_changed"):
        authority.check(replace(schedule, approval_revision=""), binding)


def test_failed_save_keeps_original_session_authority(scheduler, monkeypatch):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_run=True), NOW)
    previous = scheduler.authority._evidence[original.schedule_id]
    monkeypatch.setattr(
        scheduler.store,
        "save",
        MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
    )
    with pytest.raises(OperationError, match="state_storage"):
        scheduler.save(replace(original, automatic_run=True), NOW)
    assert scheduler.authority._evidence[original.schedule_id] is previous


def test_revision_refresh_preserves_active_claim_and_rejects_stale_rows(
    workspace, schedule
):
    store = ScheduleStore(workspace)
    store.save(schedule)
    claim = occurrence(schedule)
    assert store.claim(schedule, schedule, claim)
    updated = store.refresh_approval(schedule, "a" * 64)
    assert store.schedules() == (updated,)
    assert store.history() == (claim,)
    with pytest.raises(OperationError, match="config_conflict"):
        store.refresh_approval(schedule, "b" * 64)
    assert store.schedules() == (updated,)
    with store.connect() as db:
        assert db.execute("SELECT active FROM occurrences").fetchone()[0] == 1


def test_missing_row_and_bad_revision_cannot_gain_authority(workspace, schedule):
    store = ScheduleStore(workspace)
    with pytest.raises(OperationError, match="config_conflict"):
        store.refresh_approval(schedule, "a" * 64)
    store.save(schedule)
    with pytest.raises(ValueError):
        store.refresh_approval(schedule, "bad")
    with pytest.raises(OperationError, match="state_storage"):
        schedule_from('{"approval_revision":"bad"}')
    assert store.schedules() == (schedule,)


def test_revocation_and_reconciliation_bound_session_evidence(scheduler):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_run=True), NOW)
    evidence = scheduler.authority._evidence[original.schedule_id]
    obsolete = str(uuid4())
    scheduler.authority.remember(obsolete, evidence)
    scheduler.reconcile_profiles()
    assert set(scheduler.authority._evidence) == {original.schedule_id}
    scheduler.save(replace(original, state=ScheduleState.DISABLED), NOW)
    assert not scheduler.authority._evidence
