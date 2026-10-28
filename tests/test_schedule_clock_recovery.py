"""Consumed time deadlines must advance after a clock correction, without replay."""

from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from test_schedule_atomicity import refuse_write
from test_scheduler_service import scheduler as scheduler
from test_scheduling import NOW, ZoneClock
from test_scheduling import schedule as schedule
from test_transfers import run

from btclone.application.scheduling import Scheduler
from btclone.domain.models import OperationError
from btclone.domain.scheduling import (
    Occurrence,
    OccurrenceState,
    ScheduleState,
    Trigger,
    utc,
)
from btclone.domain.transfers import TransferState
from btclone.infrastructure.schedule_store import ScheduleStore, encode


def consumed_time(
    workspace, schedule, trigger=Trigger.INTERVAL, state=OccurrenceState.SUCCEEDED
):
    """Model explicit re-enablement against a retained terminal occurrence."""
    store = ScheduleStore(workspace)
    before = replace(
        schedule,
        trigger=trigger,
        next_at=NOW.isoformat(),
        interval_s=60,
        automatic_run=True,
        approval_revision="a" * 64,
    )
    after = replace(before, next_at=before.following(NOW, ZoneClock("UTC")))
    pending = Occurrence(
        before.schedule_id,
        "time:" + before.next_at,
        NOW.isoformat(),
        OccurrenceState.PREVIEW,
    )
    store.save(before)
    assert store.claim(before, after, pending)
    store.record(replace(pending, state=state))
    store.save(before)
    return store, before, after, pending


@pytest.mark.parametrize("trigger", [Trigger.INTERVAL, Trigger.DAILY])
@pytest.mark.parametrize("late", [timedelta(0), timedelta(days=7)])
@pytest.mark.parametrize("restart_before", [False, True])
def test_reenable_after_clock_rollback_skips_consumed_time_and_resumes(
    scheduler, monkeypatch, trigger, late, restart_before
):
    clock = ZoneClock("UTC")
    monkeypatch.setattr("btclone.application.scheduling.WindowsClock", lambda: clock)
    original = scheduler.store.schedules()[0]
    scheduler.save(
        replace(
            original,
            automatic_run=True,
            interval_s=60,
            trigger=trigger,
            local_time="10:01",
        ),
        NOW,
    )
    scheduler.transfers.preview.side_effect = lambda identity: run(
        profile=original.profile
    )
    scheduler.transfers.execute.side_effect = lambda *args, **kwargs: run(
        profile=original.profile, preview=False, state=TransferState.RUNNING
    )
    due = NOW + timedelta(minutes=1)
    preview = scheduler.tick(due)
    assert preview is not None
    execution = scheduler.advance(replace(preview, state=TransferState.REVIEW))
    assert execution is not None
    scheduler.advance(replace(execution, state=TransferState.SUCCEEDED))
    history = scheduler.store.history()

    # Correct the previously fast OS clock, then deliberately enable/Save again.
    scheduler.save(scheduler.store.schedules()[0], NOW)
    saved = scheduler.store.schedules()[0]
    assert saved.next_at == due.isoformat()
    previews = scheduler.transfers.preview.call_count
    if restart_before:
        scheduler = Scheduler(scheduler.transfers)
    observed_at = due + late

    assert scheduler.tick(observed_at) is None

    repaired = scheduler.store.schedules()[0]
    assert repaired == replace(saved, next_at=saved.following(observed_at, clock))
    assert utc(repaired.next_at) > observed_at
    assert scheduler.transfers.preview.call_count == previews
    assert scheduler.current is None and scheduler.store.history() == history
    restarted = Scheduler(scheduler.transfers)
    assert restarted.store.schedules() == (repaired,)
    next_due = utc(repaired.next_at)
    next_preview = restarted.tick(next_due)
    assert next_preview is not None
    next_execution = restarted.advance(
        replace(next_preview, state=TransferState.REVIEW)
    )
    assert next_execution is not None
    restarted.advance(replace(next_execution, state=TransferState.SUCCEEDED))
    assert restarted.store.schedules()[0].state == ScheduleState.ENABLED
    assert len(restarted.store.history()) == 2
    assert all(
        item.state == OccurrenceState.SUCCEEDED for item in restarted.store.history()
    )
    assert restarted.tick(next_due) is None


@pytest.mark.parametrize("trigger", [Trigger.INTERVAL, Trigger.DAILY])
@pytest.mark.parametrize(
    "state",
    [
        OccurrenceState.SUCCEEDED,
        OccurrenceState.REVIEW,
        OccurrenceState.FAILED,
        OccurrenceState.INTERRUPTED,
    ],
)
def test_only_the_consumed_time_cursor_changes(workspace, schedule, trigger, state):
    store, before, after, pending = consumed_time(workspace, schedule, trigger, state)
    history = store.history()
    # Recovery may advance a deadline, never copy unrelated proposed authority.
    proposed = replace(
        after,
        approval_revision="b" * 64,
        automatic_run=False,
        state=ScheduleState.PAUSED,
    )

    assert not store.claim(before, proposed, pending)

    assert store.schedules() == (after,)
    assert store.history() == history
    store.recover()
    assert store.schedules() == (after,) and store.history() == history


def test_busy_global_reservation_keeps_the_consumed_cursor(workspace, schedule):
    store, before, after, pending = consumed_time(workspace, schedule)
    other = replace(before, profile=replace(before.profile, profile_id=str(uuid4())))
    store.save(other)
    active = replace(pending, schedule_id=other.schedule_id)
    assert store.claim(other, other, active)
    history = store.history()

    assert not store.claim(before, after, pending)

    assert before in store.schedules() and store.history() == history
    store.record(replace(active, state=OccurrenceState.SUCCEEDED))
    assert not store.claim(before, after, pending)
    assert after in store.schedules()


@pytest.mark.parametrize(
    "change",
    [
        {"approval_revision": "b" * 64},
        {"interval_s": 120},
        {"automatic_run": False},
        {"next_at": (NOW + timedelta(days=1)).isoformat()},
    ],
)
def test_stale_time_claim_cannot_replace_newer_schedule(workspace, schedule, change):
    store, before, after, pending = consumed_time(workspace, schedule)
    newer = replace(before, **change)
    store.save(newer)
    history = store.history()

    assert not store.claim(before, after, pending)

    assert store.schedules() == (newer,) and store.history() == history


@pytest.mark.parametrize("state", [ScheduleState.DISABLED, ScheduleState.PAUSED])
def test_revoked_time_schedule_is_not_advanced(workspace, schedule, state):
    store, before, after, pending = consumed_time(workspace, schedule)
    revoked = replace(before, state=state)
    store.save(revoked)

    assert not store.claim(revoked, after, pending)

    assert store.schedules() == (revoked,)


@pytest.mark.parametrize("trigger", [Trigger.LOGIN, Trigger.SUCCESS])
def test_duplicate_login_and_event_keys_do_not_change_the_cursor(
    workspace, schedule, trigger
):
    store = ScheduleStore(workspace)
    before = replace(schedule, trigger=trigger, after_profile=str(uuid4()))
    pending = Occurrence(
        before.schedule_id,
        "login:same-logon" if trigger == Trigger.LOGIN else "event:" + str(uuid4()),
        NOW.isoformat(),
        OccurrenceState.PREVIEW,
    )
    store.save(before)
    assert store.claim(before, before, pending)
    store.record(replace(pending, state=OccurrenceState.SUCCEEDED))
    history = store.history()

    assert not store.claim(before, replace(before, next_at=NOW.isoformat()), pending)

    assert store.schedules() == (before,) and store.history() == history


def test_unrelated_duplicate_key_does_not_move_a_time_deadline(workspace, schedule):
    store, before, after, pending = consumed_time(workspace, schedule)
    mismatched = replace(before, next_at=(NOW - timedelta(minutes=1)).isoformat())
    store.save(mismatched)

    assert not store.claim(mismatched, after, pending)

    assert store.schedules() == (mismatched,)


@pytest.mark.parametrize(
    "deadline", ["", NOW.isoformat(), (NOW - timedelta(seconds=1)).isoformat()]
)
def test_consumed_cursor_requires_a_future_deadline(workspace, schedule, deadline):
    store, before, after, pending = consumed_time(workspace, schedule)
    with pytest.raises(OperationError, match="state_storage"):
        store.claim(before, replace(after, next_at=deadline), pending)
    assert store.schedules() == (before,)


def test_a_future_consumed_deadline_is_not_skipped_early(workspace, schedule):
    store, before, after, pending = consumed_time(workspace, schedule)
    early = replace(pending, started_at=(NOW - timedelta(seconds=1)).isoformat())
    with pytest.raises(OperationError, match="state_storage"):
        store.claim(before, after, early)
    assert store.schedules() == (before,)


@pytest.mark.parametrize("boundary", ["schedule", "schedule-ignore", "commit"])
def test_cursor_write_or_commit_failure_preserves_history_and_can_retry(
    workspace, schedule, monkeypatch, boundary
):
    store, before, after, pending = consumed_time(workspace, schedule)
    history = store.history()
    with monkeypatch.context() as faults:
        refuse_write(store, faults, boundary)
        with pytest.raises(OperationError, match="state_storage"):
            store.claim(before, after, pending)
    assert store.schedules() == (before,) and store.history() == history
    assert not store.claim(before, after, pending)
    assert store.schedules() == (after,) and store.history() == history


@pytest.mark.parametrize("fault", ["schedule", "key", "active-state", "malformed"])
def test_corrupt_duplicate_occurrence_cannot_advance_a_cursor(
    workspace, schedule, fault
):
    store, before, after, pending = consumed_time(workspace, schedule)
    corrupt = replace(pending, state=OccurrenceState.SUCCEEDED)
    if fault == "schedule":
        corrupt = replace(corrupt, schedule_id=str(uuid4()))
    elif fault == "key":
        corrupt = replace(corrupt, key="time:another")
    elif fault == "active-state":
        corrupt = pending
    with store.connect() as db:
        db.execute(
            "UPDATE occurrences SET value=?",
            ("invalid" if fault == "malformed" else encode(corrupt),),
        )
    with pytest.raises(OperationError, match="state_storage"):
        store.claim(before, after, pending)
    assert store.schedules() == (before,)
