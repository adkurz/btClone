"""Consumed time deadlines must advance after a clock correction, without replay."""

import sqlite3
from contextlib import closing, contextmanager, nullcontext
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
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
from btclone.infrastructure import schedule_migration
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


def prune_occurrence(store, terminal):
    """Exercise production retention with disposable newer terminal rows."""
    retired_profile_id = str(uuid4())
    with store.connect() as db:
        for _ in range(500):
            entry = replace(
                terminal,
                schedule_id=retired_profile_id,
                key="event:" + str(uuid4()),
                run_id="",
            )
            db.execute(
                "INSERT INTO occurrences VALUES (?,?,?,0)",
                (entry.schedule_id, entry.key, encode(entry)),
            )
    store.record(terminal)
    with store.connect() as db:
        assert (
            db.execute(
                "SELECT 1 FROM occurrences WHERE schedule=? AND key=?",
                (terminal.schedule_id, terminal.key),
            ).fetchone()
            is None
        )


def restore_v1_schema(store):
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DROP INDEX active_schedule")
        db.execute(
            "CREATE UNIQUE INDEX single_active ON occurrences(active) WHERE active=1"
        )
        db.execute("DROP TABLE time_claims")
        db.execute("PRAGMA user_version=1")


def test_migration_preserves_existing_time_claim_after_history_pruning(
    workspace, schedule
):
    store, before, after, pending = consumed_time(workspace, schedule)
    terminal = replace(pending, state=OccurrenceState.SUCCEEDED)
    restore_v1_schema(store)

    migrated = ScheduleStore(workspace)
    assert migrated.schedules() == (before,)
    assert migrated.history() == (terminal,)
    (backup,) = workspace.glob("schedules-v1-*.sqlite3.backup")
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("SELECT value FROM occurrences").fetchone() == (
            encode(terminal),
        )

    prune_occurrence(migrated, terminal)
    restarted = ScheduleStore(workspace)
    assert not restarted.claim(before, after, pending)
    assert restarted.schedules() == (after,)
    assert tuple(workspace.glob("schedules-v1-*.sqlite3.backup")) == (backup,)
    restarted.remove(before.schedule_id)
    with restarted.connect() as db:
        assert db.execute("SELECT 1 FROM time_claims").fetchone() is None


def test_failed_migration_keeps_v1_data_and_can_retry(workspace, schedule, monkeypatch):
    store, before, _, pending = consumed_time(workspace, schedule)
    terminal = replace(pending, state=OccurrenceState.SUCCEEDED)
    restore_v1_schema(store)
    connect = ScheduleStore.connect

    def authorize(action, first, second, database, trigger):
        if action == sqlite3.SQLITE_INSERT and first == "time_claims":
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    @contextmanager
    def failing(self):
        with connect(self) as db:
            db.set_authorizer(authorize)
            yield db

    with monkeypatch.context() as faults:
        faults.setattr(ScheduleStore, "connect", failing)
        with pytest.raises(OperationError, match="state_storage"):
            ScheduleStore(workspace)

    with store.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert (
            db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='time_claims'"
            ).fetchone()
            is None
        )
    assert store.schedules() == (before,) and store.history() == (terminal,)
    migrated = ScheduleStore(workspace)
    assert migrated.schedules() == (before,) and migrated.history() == (terminal,)


def test_migration_backup_deadline_leaves_v1_unchanged(
    workspace, schedule, monkeypatch
):
    store, before, _, _ = consumed_time(workspace, schedule)
    restore_v1_schema(store)
    original = store.path.read_bytes()
    ticks = iter((0.0, 11.0))

    with monkeypatch.context() as faults:
        faults.setattr(
            schedule_migration, "time", SimpleNamespace(monotonic=ticks.__next__)
        )
        with pytest.raises(OperationError, match="state_storage"):
            ScheduleStore(workspace)

    assert store.path.read_bytes() == original
    assert ScheduleStore(workspace).schedules() == (before,)


def test_migration_rejects_backup_from_changed_schema(workspace, schedule, monkeypatch):
    store, before, _, _ = consumed_time(workspace, schedule)
    restore_v1_schema(store)
    create_file = schedule_migration.create_state_file

    def create_backup(path):
        create_file(path)
        with store.connect() as db:
            db.execute("PRAGMA user_version=99")

    monkeypatch.setattr(schedule_migration, "create_state_file", create_backup)
    with pytest.raises(OperationError, match="state_storage"):
        ScheduleStore(workspace)

    (backup,) = workspace.glob("schedules-v1-*.sqlite3.backup")
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (99,)
    assert store.schedules() == (before,)


@pytest.mark.parametrize("competing_version", [3, 99], ids=["migrated", "unsupported"])
def test_migration_rechecks_schema_after_backup(workspace, schedule, competing_version):
    store, before, _, pending = consumed_time(workspace, schedule)
    restore_v1_schema(store)

    def update_before_write(sql):
        if sql == "BEGIN IMMEDIATE":
            if competing_version == 3:
                ScheduleStore(workspace)
            else:
                with store.connect() as other:
                    other.execute("PRAGMA user_version=99")

    result = (
        nullcontext()
        if competing_version == 3
        else pytest.raises(OperationError, match="state_storage")
    )
    with result, store.connect() as db:
        db.set_trace_callback(update_before_write)
        schedule_migration.prepare_schema(db, store.path)

    with store.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (competing_version,)
        if competing_version == 3:
            assert db.execute("SELECT schedule,key FROM time_claims").fetchall() == [
                (before.schedule_id, pending.key)
            ]
        else:
            assert not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='time_claims'"
            ).fetchone()
    assert store.schedules() == (before,)
    assert store.history() == (replace(pending, state=OccurrenceState.SUCCEEDED),)


@pytest.mark.parametrize("boundary", ["schedule-ignore", "commit"])
def test_failed_initial_claim_rolls_back_time_key(
    workspace, schedule, monkeypatch, boundary
):
    store = ScheduleStore(workspace)
    before = replace(schedule, next_at=NOW.isoformat(), interval_s=60)
    after = replace(before, next_at=before.following(NOW))
    pending = Occurrence(
        before.schedule_id,
        "time:" + before.next_at,
        NOW.isoformat(),
        OccurrenceState.RUNNING,
    )
    store.save(before)

    with monkeypatch.context() as faults:
        refuse_write(store, faults, boundary)
        with pytest.raises(OperationError, match="state_storage"):
            store.claim(before, after, pending)

    assert store.schedules() == (before,) and store.history() == ()
    assert store.claim(before, after, pending)
    assert store.history() == (pending,)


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
            interval_s=60,
            trigger=trigger,
            local_time="10:01",
        ),
        NOW,
    )
    scheduler.transfers.start.side_effect = lambda identity, *, reset_cancel: run(
        profile=original.profile, preview=False, state=TransferState.RUNNING
    )
    due = NOW + timedelta(minutes=1)
    execution = scheduler.tick(due)
    assert execution is not None
    scheduler.advance(replace(execution, state=TransferState.SUCCEEDED))
    history = scheduler.store.history()

    # Correct the previously fast OS clock, then deliberately enable/Save again.
    scheduler.save(scheduler.store.schedules()[0], NOW)
    saved = scheduler.store.schedules()[0]
    assert saved.next_at == due.isoformat()
    starts = scheduler.transfers.start.call_count
    if restart_before:
        scheduler = Scheduler(scheduler.transfers)
    observed_at = due + late

    assert scheduler.tick(observed_at) is None

    repaired = scheduler.store.schedules()[0]
    assert repaired == replace(saved, next_at=saved.following(observed_at, clock))
    assert utc(repaired.next_at) > observed_at
    assert scheduler.transfers.start.call_count == starts
    assert scheduler.current is None and scheduler.store.history() == history
    restarted = Scheduler(scheduler.transfers)
    assert restarted.store.schedules() == (repaired,)
    next_due = utc(repaired.next_at)
    next_execution = restarted.tick(next_due)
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
        {"state": ScheduleState.DISABLED},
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
