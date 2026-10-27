"""Fault injection at scheduler boundaries supplements the real CLI matrix."""

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_scheduling import NOW, occurrence
from test_scheduling import schedule as schedule
from test_transfers import run

from btclone.application.scheduling import Scheduler
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, ScheduleState, Trigger
from btclone.domain.transfers import TransferState


@pytest.fixture
def scheduler(workspace, schedule):
    transfers = MagicMock()
    transfers.configurations.repository.directory = workspace
    transfers.configurations.verified_active.return_value = SimpleNamespace(
        config_id=schedule.profile.config_id,
        path=schedule.path,
        cwd=schedule.cwd,
        source=schedule.source,
        location_context=schedule.location_context,
    )
    transfers.active.return_value = False
    transfers.running_mounts.return_value = False
    transfers.profile.return_value = schedule.profile
    transfers.profiles.return_value = (schedule.profile,)
    transfers.review = None
    transfers.preview.return_value = run(profile=schedule.profile)
    result = Scheduler(transfers, login_key="logon-one")
    result.save(schedule, NOW)
    return result


@pytest.mark.parametrize("guard", ["suspended", "current", "active", "review"])
def test_busy_does_not_claim(scheduler, schedule, guard):
    if guard == "active":
        scheduler.transfers.active.return_value = True
    elif guard == "current":
        scheduler.current = occurrence(schedule)
    elif guard == "review":
        scheduler.transfers.review = ("manual",)
    else:
        scheduler.suspended = True
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    assert scheduler.store.history() == ()


def test_disabled_missing_deadline_and_duplicate_occurrence(scheduler, schedule):
    scheduler.store.save(replace(schedule, state=ScheduleState.DISABLED))
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    scheduler.store.save(replace(schedule, next_at=""))
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    scheduler.save(replace(schedule, trigger=Trigger.LOGIN), NOW)
    first = scheduler.tick(NOW)
    assert first
    assert scheduler.advance(None) is None
    assert scheduler.advance(first) == first
    assert scheduler.advance(replace(first, run_id=str(uuid4()))) is not None
    scheduler.advance(replace(first, state=TransferState.SUCCEEDED, preview=False))
    assert scheduler.tick(NOW + timedelta(days=2)) is None


def test_event_success_only_and_current_run_key(scheduler, schedule):
    predecessor = replace(schedule.profile, profile_id=str(uuid4()))
    scheduler.transfers.profiles.return_value += (predecessor,)
    scheduler.save(
        replace(
            schedule, trigger=Trigger.SUCCESS, after_profile=predecessor.profile_id
        ),
        NOW,
    )
    event = run(profile=predecessor, preview=False, state=TransferState.SUCCEEDED)
    assert scheduler.tick(NOW) is None
    assert scheduler.tick(NOW, replace(event, state=TransferState.FAILED)) is None
    assert scheduler.tick(NOW, replace(event, preview=True)) is None
    started = scheduler.tick(NOW, event)
    assert started
    scheduler.advance(replace(started, state=TransferState.SUCCEEDED, preview=False))
    assert scheduler.tick(NOW, event) is None


@pytest.mark.parametrize("fault", ["source", "profile", "mount", "unexpected"])
def test_launch_fault_pauses_without_replay(scheduler, schedule, fault):
    if fault == "source":
        scheduler.transfers.configurations.verified_active.return_value.path = (
            r"C:\other.conf"
        )
    elif fault == "profile":
        scheduler.transfers.profile.return_value = replace(
            schedule.profile, name="other"
        )
    elif fault == "mount":
        scheduler.transfers.running_mounts.return_value = True
    else:
        scheduler.transfers.preview.side_effect = RuntimeError("private details")
    with pytest.raises((OperationError, RuntimeError)):
        scheduler.tick(NOW + timedelta(days=1))
    assert scheduler.current is None
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].state == OccurrenceState.FAILED
    assert "private details" not in repr(scheduler.store.history())
    assert scheduler.tick(NOW + timedelta(days=2)) is None


def test_unexpected_child_retains_ownership_and_suspends(scheduler, schedule):
    scheduler.transfers.preview.side_effect = RuntimeError("failure after child")
    scheduler.transfers.active.side_effect = [False, True]
    with pytest.raises(RuntimeError):
        scheduler.tick(NOW + timedelta(days=1))
    assert scheduler.suspended and scheduler.current is not None
    assert scheduler.store.history()[0].state == OccurrenceState.PREVIEW


def test_automatic_addition_and_completion(scheduler):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_copy=True), NOW)
    preview = scheduler.tick(NOW + timedelta(days=1))
    execution = run(
        profile=original.profile,
        state=TransferState.RUNNING,
        preview=False,
        additions_only=True,
    )
    scheduler.transfers.execute.return_value = execution
    assert scheduler.advance(replace(preview, state=TransferState.REVIEW)) == execution
    scheduler.transfers.execute.assert_called_once_with(
        preview.run_id, confirmed=True, additions_only=True
    )
    assert scheduler.store.history()[0].state == OccurrenceState.RUNNING
    assert (
        scheduler.advance(replace(execution, state=TransferState.SUCCEEDED)).state
        == TransferState.SUCCEEDED
    )
    assert (
        scheduler.current is None
        and scheduler.store.schedules()[0].state == ScheduleState.ENABLED
    )


@pytest.mark.parametrize(
    "state",
    [
        TransferState.FAILED,
        TransferState.CANCELLED,
        TransferState.INTERRUPTED,
        TransferState.REVIEW,
    ],
)
def test_terminal_non_success_pauses(scheduler, state):
    preview = scheduler.tick(NOW + timedelta(days=1))
    scheduler.advance(replace(preview, state=state))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.transfers.review is None


def test_failed_execute_and_missing_schedule_are_retained(scheduler):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_copy=True), NOW)
    preview = scheduler.tick(NOW + timedelta(days=1))
    scheduler.transfers.execute.side_effect = OperationError(Issue.CREDENTIAL)
    with pytest.raises(OperationError, match="credential"):
        scheduler.advance(replace(preview, state=TransferState.REVIEW))
    assert scheduler.store.history()[0].issue == Issue.CREDENTIAL
    scheduler.save(original, NOW + timedelta(days=1))
    preview = scheduler.tick(NOW + timedelta(days=2))
    with scheduler.store.connect() as db:
        db.execute("DELETE FROM schedules")
    with pytest.raises(OperationError, match="state_storage"):
        scheduler.advance(replace(preview, state=TransferState.REVIEW))


def test_save_refuses_stale_binding_missing_predecessor_and_cycles(scheduler, schedule):
    with pytest.raises(OperationError, match="config_conflict"):
        scheduler.save(replace(schedule, path=r"C:\another.conf"), NOW)
    absent = str(uuid4())
    with pytest.raises(OperationError, match="schedule_input"):
        scheduler.save(
            replace(schedule, trigger=Trigger.SUCCESS, after_profile=absent), NOW
        )


def test_event_fanout_is_bounded_serialized_and_not_replayed(scheduler, schedule):
    predecessor = replace(schedule.profile, profile_id=str(uuid4()))
    second = replace(
        schedule, profile=replace(schedule.profile, profile_id=str(uuid4()))
    )
    profiles = {
        p.profile_id: p for p in (schedule.profile, predecessor, second.profile)
    }
    scheduler.transfers.profiles.return_value = tuple(profiles.values())
    scheduler.transfers.profile.side_effect = profiles.__getitem__
    scheduler.transfers.preview.side_effect = lambda identity: run(
        profile=profiles[identity]
    )
    for item in (schedule, second):
        scheduler.save(
            replace(
                item, trigger=Trigger.SUCCESS, after_profile=predecessor.profile_id
            ),
            NOW,
        )
    event = run(profile=predecessor, preview=False, state=TransferState.SUCCEEDED)
    first = scheduler.tick(NOW, event)
    assert sum(bool(s.event_run) for s in scheduler.store.schedules()) == 1
    scheduler.advance(replace(first, state=TransferState.SUCCEEDED, preview=False))
    second_run = scheduler.tick(NOW)
    assert first.profile.profile_id != second_run.profile.profile_id
    scheduler.advance(replace(second_run, state=TransferState.SUCCEEDED, preview=False))
    assert scheduler.tick(NOW, event) is None
    assert len(scheduler.store.history()) == 2


def test_cycle_is_rejected(scheduler, schedule):
    absent = str(uuid4())
    second = replace(
        schedule,
        profile=replace(schedule.profile, profile_id=absent),
        trigger=Trigger.SUCCESS,
        after_profile=schedule.schedule_id,
    )
    scheduler.store.save(second)
    scheduler.transfers.profiles.return_value += (second.profile,)
    with pytest.raises(OperationError, match="schedule_input"):
        scheduler.save(
            replace(schedule, trigger=Trigger.SUCCESS, after_profile=absent), NOW
        )


def test_disable_remains_available_without_original_source_or_credential(scheduler):
    original = scheduler.store.schedules()[0]
    verified = scheduler.transfers.configurations.verified_active
    verified.reset_mock()
    verified.side_effect = OperationError(Issue.CREDENTIAL)
    scheduler.save(replace(original, state=ScheduleState.DISABLED), NOW)
    verified.assert_not_called()
    saved = scheduler.store.schedules()[0]
    assert saved.state == ScheduleState.DISABLED and not saved.next_at
    with pytest.raises(OperationError, match="credential"):
        scheduler.save(replace(saved, state=ScheduleState.ENABLED), NOW)
    assert scheduler.store.schedules() == (saved,)


def test_earliest_due_schedule_prevents_uuid_starvation(scheduler, schedule):
    second = replace(
        schedule,
        profile=replace(
            schedule.profile, profile_id="ffffffff-ffff-4fff-8fff-ffffffffffff"
        ),
        next_at=(NOW + timedelta(hours=1)).isoformat(),
    )
    scheduler.store.save(
        replace(schedule, next_at=(NOW + timedelta(hours=2)).isoformat())
    )
    scheduler.store.save(second)
    profiles = {p.profile_id: p for p in (schedule.profile, second.profile)}
    scheduler.transfers.profiles.return_value = tuple(profiles.values())
    scheduler.transfers.profile.side_effect = profiles.__getitem__
    scheduler.transfers.preview.side_effect = lambda identity: run(
        profile=profiles[identity]
    )
    first = scheduler.tick(NOW + timedelta(hours=4))
    assert first.profile == second.profile
    scheduler.advance(replace(first, state=TransferState.SUCCEEDED, preview=False))
    assert scheduler.tick(NOW + timedelta(hours=4)).profile == schedule.profile


def test_pending_event_is_skipped_after_restart(scheduler, schedule):
    event = str(uuid4())
    scheduler.store.save(
        replace(
            schedule,
            trigger=Trigger.SUCCESS,
            after_profile=str(uuid4()),
            event_run=event,
        )
    )
    restarted = Scheduler(scheduler.transfers)
    assert restarted.store.schedules()[0].event_run == ""
    assert restarted.tick(NOW + timedelta(days=3)) is None
    assert not restarted.store.history()


def test_deleted_profile_reclaims_trigger_but_keeps_history(scheduler, schedule):
    started = scheduler.tick(NOW + timedelta(days=1))
    scheduler.advance(replace(started, state=TransferState.SUCCEEDED, preview=False))
    retained = scheduler.store.history()
    scheduler.transfers.profiles.return_value = ()
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    assert not scheduler.store.schedules()
    assert scheduler.store.history() == retained


def test_deleted_event_predecessor_pauses_instead_of_selecting_another(
    scheduler, schedule
):
    scheduler.store.save(
        replace(schedule, trigger=Trigger.SUCCESS, after_profile=str(uuid4()))
    )
    scheduler.reconcile_profiles()
    saved = scheduler.store.schedules()[0]
    assert saved.state == ScheduleState.PAUSED and saved.issue == Issue.SCHEDULE_INPUT
