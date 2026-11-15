"""Terminal schedule results must never outlive their required durable pause."""

import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta

import pytest
from test_scheduler_service import scheduler as scheduler
from test_scheduling import NOW, occurrence
from test_scheduling import schedule as schedule
from test_transfers import run

from btclone.application.scheduling import Scheduler
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, ScheduleState
from btclone.domain.transfers import TransferState
from btclone.infrastructure.schedule_store import ScheduleStore


def refuse_write(store, monkeypatch, boundary):
    """Use actual SQLite errors, including refusal after both writes at COMMIT."""
    connect = store.connect

    @contextmanager
    def failing():
        with connect() as db:
            if boundary in {"occurrence", "schedule", "schedule-ignore"}:
                table = "occurrences" if boundary == "occurrence" else "schedules"
                failure = (
                    "IGNORE"
                    if boundary == "schedule-ignore"
                    else "ABORT, 'injected write failure'"
                )
                db.execute(
                    f"CREATE TEMP TRIGGER refuse_write BEFORE UPDATE ON {table} "
                    f"BEGIN SELECT RAISE({failure}); END"
                )
            else:

                def authorize(action, first, second, database, trigger):
                    refused = (
                        boundary == "prune"
                        and action == sqlite3.SQLITE_DELETE
                        and first == "occurrences"
                    ) or (
                        boundary == "commit"
                        and action == sqlite3.SQLITE_TRANSACTION
                        and first == "COMMIT"
                    )
                    return sqlite3.SQLITE_DENY if refused else sqlite3.SQLITE_OK

                db.set_authorizer(authorize)
            yield db

    monkeypatch.setattr(store, "connect", failing)


@pytest.mark.parametrize(
    "state",
    [OccurrenceState.REVIEW, OccurrenceState.FAILED, OccurrenceState.INTERRUPTED],
)
@pytest.mark.parametrize("issue", [Issue.NONE, Issue.CREDENTIAL])
def test_terminal_pause_preserves_current_authority_and_rules(
    workspace, schedule, state, issue
):
    store = ScheduleStore(workspace)
    schedule = replace(schedule, approval_revision="a" * 64)
    store.save(schedule)
    pending = occurrence(schedule)
    after = replace(schedule, next_at=schedule.following(NOW))
    assert store.claim(schedule, after, pending)
    refreshed = store.refresh_approval(after, "b" * 64)
    terminal = replace(pending, state=state, issue=issue)

    store.record(terminal)

    expected_issue = issue if issue != Issue.NONE else Issue.TRANSFER_REVIEW
    assert store.history() == (terminal,)
    assert store.schedules() == (
        replace(refreshed, state=ScheduleState.PAUSED, issue=expected_issue),
    )
    store.recover()
    assert store.history() == (terminal,)


@pytest.mark.parametrize("suspended", [False, True])
def test_success_releases_claim_with_optional_storage_pause(
    workspace, schedule, suspended
):
    store = ScheduleStore(workspace)
    store.save(schedule)
    pending = occurrence(schedule)
    assert store.claim(schedule, schedule, pending)
    terminal = replace(pending, state=OccurrenceState.SUCCEEDED)
    store.record(terminal, pause_issue=Issue.STATE_STORAGE if suspended else None)
    assert store.history() == (terminal,)
    assert store.schedules() == (
        replace(schedule, state=ScheduleState.PAUSED, issue=Issue.STATE_STORAGE)
        if suspended
        else schedule,
    )


@pytest.mark.parametrize(
    "boundary", ["occurrence", "schedule", "schedule-ignore", "prune", "commit"]
)
def test_failed_terminal_transaction_retains_claim_for_restart(
    workspace, schedule, monkeypatch, boundary
):
    store = ScheduleStore(workspace)
    store.save(schedule)
    pending = occurrence(schedule)
    assert store.claim(schedule, schedule, pending)
    refuse_write(store, monkeypatch, boundary)
    with pytest.raises(OperationError, match="state_storage"):
        store.record(
            replace(pending, state=OccurrenceState.FAILED, issue=Issue.TRANSFER_FAILED)
        )
    assert store.history() == (pending,)
    assert store.schedules() == (schedule,)

    restarted = ScheduleStore(workspace)
    restarted.recover()
    assert restarted.history()[0].state == OccurrenceState.INTERRUPTED
    assert restarted.schedules()[0].state == ScheduleState.PAUSED
    assert restarted.schedules()[0].issue == Issue.OUTCOME_UNKNOWN


@pytest.mark.parametrize("fault", ["missing", "mismatched"])
def test_invalid_schedule_rolls_back_terminal_history(workspace, schedule, fault):
    store = ScheduleStore(workspace)
    store.save(schedule)
    pending = occurrence(schedule)
    assert store.claim(schedule, schedule, pending)
    with store.connect() as db:
        if fault == "missing":
            db.execute("DELETE FROM schedules")
        else:
            db.execute(
                "UPDATE schedules SET value=json_set(value, '$.profile.profile_id', ?)",
                ("00000000-0000-4000-8000-000000000099",),
            )
    with pytest.raises(OperationError, match="state_storage"):
        store.record(replace(pending, state=OccurrenceState.FAILED))
    assert store.history() == (pending,)


@pytest.mark.parametrize("state", [OccurrenceState.PREVIEW, OccurrenceState.RUNNING])
def test_active_claim_cannot_be_paused_by_record(workspace, schedule, state):
    store = ScheduleStore(workspace)
    store.save(schedule)
    pending = occurrence(schedule)
    assert store.claim(schedule, schedule, pending)
    with pytest.raises(OperationError, match="state_storage"):
        store.record(replace(pending, state=state), pause_issue=Issue.STATE_STORAGE)
    assert store.history() == (pending,) and store.schedules() == (schedule,)


@pytest.mark.parametrize("phase", ["preview", "actual"])
@pytest.mark.parametrize("boundary", ["schedule", "commit"])
def test_scheduler_suspends_on_failed_completion_and_restart_never_dispatches(
    scheduler, monkeypatch, phase, boundary
):
    saved = scheduler.store.schedules()[0]
    scheduler.save(replace(saved, automatic_run=True), NOW)
    observed = scheduler.tick(NOW + timedelta(hours=2))
    if phase == "actual":
        scheduler.transfers.execute.return_value = run(
            profile=saved.profile, state=TransferState.RUNNING, preview=False
        )
        observed = scheduler.advance(replace(observed, state=TransferState.REVIEW))
    pending = scheduler.store.history()[0]
    refuse_write(scheduler.store, monkeypatch, boundary)
    with pytest.raises(OperationError, match="state_storage"):
        scheduler.advance(
            replace(observed, state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED)
        )
    assert scheduler.suspended and scheduler.current is not None
    assert scheduler.store.history() == (pending,)
    scheduler.transfers.preview.reset_mock()
    assert scheduler.tick(NOW + timedelta(days=1)) is None
    scheduler.transfers.preview.assert_not_called()

    restarted = Scheduler(scheduler.transfers)
    assert restarted.store.schedules()[0].state == ScheduleState.PAUSED
    assert restarted.store.history()[0].state == OccurrenceState.INTERRUPTED
    assert restarted.tick(NOW + timedelta(days=2)) is None
    scheduler.transfers.preview.assert_not_called()


def test_preparation_failure_uses_atomic_pause_and_retains_uncommitted_intent(
    scheduler, monkeypatch
):
    def failed_preview(identity):
        refuse_write(scheduler.store, monkeypatch, "schedule")
        raise OperationError(Issue.CREDENTIAL)

    scheduler.transfers.preview.side_effect = failed_preview
    with pytest.raises(OperationError, match="state_storage"):
        scheduler.tick(NOW + timedelta(hours=2))
    assert scheduler.suspended
    assert scheduler.store.history()[0].state == OccurrenceState.PREVIEW
    restarted = Scheduler(scheduler.transfers)
    assert restarted.store.schedules()[0].state == ScheduleState.PAUSED
    assert restarted.tick(NOW + timedelta(days=2)) is None


def test_failed_success_and_pause_write_keeps_original_claim(scheduler, monkeypatch):
    saved = replace(scheduler.store.schedules()[0], automatic_run=True)
    scheduler.save(saved, NOW)
    preview = scheduler.tick(NOW + timedelta(hours=2))
    scheduler.transfers.execute.return_value = run(
        profile=saved.profile, state=TransferState.RUNNING, preview=False
    )
    started = scheduler.advance(replace(preview, state=TransferState.REVIEW))
    pending = scheduler.store.history()[0]

    def changed(_schedule):
        raise OperationError(Issue.SCHEDULE_CHANGED)

    monkeypatch.setattr(scheduler, "validate", changed)
    record = scheduler.store.record

    def record_with_fault(occurrence, **kwargs):
        # Restore writes after the first failure so a fallback write would succeed.
        monkeypatch.setattr(scheduler.store, "record", record)
        with monkeypatch.context() as fault:
            refuse_write(scheduler.store, fault, "schedule")
            record(occurrence, **kwargs)

    monkeypatch.setattr(scheduler.store, "record", record_with_fault)
    with pytest.raises(OperationError, match="state_storage"):
        scheduler.advance(replace(started, state=TransferState.SUCCEEDED))
    assert scheduler.suspended and scheduler.current == pending
    assert scheduler.store.history() == (pending,)
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED


def test_storage_failure_keeps_live_child_owned_until_terminal_pause(
    scheduler, monkeypatch
):
    with monkeypatch.context() as fault:

        def started(identity):
            scheduler.transfers.active.return_value = True
            refuse_write(scheduler.store, fault, "occurrence")
            return run(profile=scheduler.transfers.profile(identity))

        scheduler.transfers.preview.side_effect = started
        with pytest.raises(OperationError, match="state_storage"):
            scheduler.tick(NOW + timedelta(hours=2))
        assert scheduler.suspended and scheduler.transfers.active()
        assert scheduler.current is not None and scheduler.current.run_id
        pending = scheduler.current
    scheduler.transfers.active.return_value = False
    scheduler.advance(
        run(
            run_id=pending.run_id,
            profile=scheduler.transfers.profile.return_value,
            state=TransferState.CANCELLED,
            issue=Issue.CANCELLED,
        )
    )
    assert scheduler.current is None and scheduler.suspended
    assert scheduler.store.schedules()[0].issue == Issue.STATE_STORAGE
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED


def test_process_exit_between_result_and_pause_recovers_original_intent(
    workspace, schedule
):
    store = ScheduleStore(workspace)
    store.save(schedule)
    pending = occurrence(schedule)
    assert store.claim(schedule, schedule, pending)
    # Exit the disposable child after its occurrence UPDATE, before the pause
    # UPDATE. No Python cleanup runs: SQLite must recover the on-disk journal.
    code = """
import os, sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.domain.scheduling import OccurrenceState
from btclone.domain.models import Issue
store = ScheduleStore(Path(sys.argv[1]))
pending = store.history()[0]
connect = store.connect
@contextmanager
def interrupted():
    with connect() as db:
        db.create_function('crash', 0, lambda: os._exit(77))
        db.execute('CREATE TEMP TRIGGER stop_before_pause BEFORE UPDATE ON schedules BEGIN SELECT crash(); END')
        yield db
store.connect = interrupted
store.record(replace(pending, state=OccurrenceState.FAILED, issue=Issue.TRANSFER_FAILED))
raise AssertionError('Crash point was not reached')
"""
    child = subprocess.run(
        [sys.executable, "-c", code, str(workspace)],
        capture_output=True,
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert child.returncode == 77, child.stderr.decode(errors="replace")
    restarted = ScheduleStore(workspace)
    assert restarted.history() == (pending,)
    restarted.recover()
    assert restarted.history()[0].state == OccurrenceState.INTERRUPTED
    assert restarted.schedules()[0].state == ScheduleState.PAUSED
