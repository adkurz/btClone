"""Fault injection at scheduler boundaries supplements the real CLI matrix."""

import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_scheduling import NOW, ZoneClock, occurrence
from test_scheduling import schedule as schedule
from test_transfers import run

from btclone.application.scheduling import Scheduler
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, ScheduleState, Trigger
from btclone.domain.transfers import TransferKind, TransferState
from btclone.infrastructure.schedule_store import encode


@pytest.fixture
def scheduler(workspace, schedule, monkeypatch):
    transfers = MagicMock()
    transfers.configurations.repository.directory = workspace
    transfers.configurations.verified_active.return_value = SimpleNamespace(
        config_id=schedule.profile.config_id,
        path=schedule.path,
        cwd=schedule.cwd,
        source=schedule.source,
        location_context=schedule.location_context,
        observation=SimpleNamespace(sha256="a" * 64),
    )
    binding = transfers.configurations.verified_active.return_value
    transfers.configurations.definitions.return_value = {}

    def prepared(*args):
        return SimpleNamespace(
            context=SimpleNamespace(binding=binding),
            configuration=LiveConfiguration.capture(binding, {}, ()),
        )

    monkeypatch.setattr("btclone.application.schedule_authority.prepare", prepared)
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


def test_daily_windows_zone_change_rebases_without_old_deadline_or_replay(
    scheduler, schedule, monkeypatch
):
    clock = ZoneClock("UTC")
    monkeypatch.setattr("btclone.application.scheduling.WindowsClock", lambda: clock)
    scheduler.save(replace(schedule, trigger=Trigger.DAILY, local_time="12:00"), NOW)
    assert scheduler.store.schedules()[0].next_at == "2026-10-27T12:00:00+00:00"
    clock = ZoneClock("Europe/Berlin")
    # Even an overdue old deadline cannot launch on a changed Windows clock.
    later = NOW.replace(hour=13)
    assert scheduler.tick(later) is None
    saved = scheduler.store.schedules()[0]
    assert saved.clock_key == clock.key
    assert saved.next_at == "2026-10-28T11:00:00+00:00"
    restarted = Scheduler(scheduler.transfers)
    assert restarted.tick(later) is None
    started = restarted.tick(NOW + timedelta(days=1, hours=1))
    assert started
    restarted.advance(replace(started, state=TransferState.SUCCEEDED, preview=False))
    assert restarted.tick(NOW + timedelta(days=1, hours=1)) is None


def test_legacy_daily_rebases_once_and_writes_new_format(
    scheduler, schedule, monkeypatch
):
    monkeypatch.setattr("btclone.application.scheduling.WindowsClock", ZoneClock)
    raw = json.loads(
        encode(replace(schedule, trigger=Trigger.DAILY, next_at=NOW.isoformat()))
    )
    del raw["clock_key"]
    raw["timezone"] = "UTC"
    with scheduler.store.connect() as db:
        db.execute("UPDATE schedules SET value=?", (json.dumps(raw),))
    assert scheduler.tick(NOW) is None
    saved = scheduler.store.schedules()[0]
    assert saved.next_at == "2026-10-28T08:00:00+00:00"
    assert saved.clock_key == "Europe/Berlin"
    with scheduler.store.connect() as db:
        assert "timezone" not in json.loads(
            db.execute("SELECT value FROM schedules").fetchone()[0]
        )


def test_windows_clock_failure_never_launches_or_uses_utc(
    scheduler, schedule, monkeypatch
):
    scheduler.store.save(
        replace(schedule, trigger=Trigger.DAILY, next_at=NOW.isoformat())
    )

    def failed():
        raise OperationError(Issue.SCHEDULE_CLOCK)

    monkeypatch.setattr("btclone.application.scheduling.WindowsClock", failed)
    with pytest.raises(OperationError, match="schedule_clock"):
        scheduler.tick(NOW)
    scheduler.transfers.preview.assert_not_called()
    assert not scheduler.store.history()
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED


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


@pytest.mark.parametrize("deferred", ["dispatch", "suspended", "active", "review"])
def test_success_event_is_retained_before_dispatch_guards(
    scheduler, schedule, deferred
):
    predecessor = replace(schedule.profile, profile_id=str(uuid4()))
    scheduler.transfers.profiles.return_value += (predecessor,)
    scheduler.save(
        replace(
            schedule, trigger=Trigger.SUCCESS, after_profile=predecessor.profile_id
        ),
        NOW,
    )
    if deferred == "suspended":
        scheduler.suspended = True
    elif deferred == "active":
        scheduler.transfers.active.return_value = True
    elif deferred == "review":
        scheduler.transfers.review = object()
    event = run(profile=predecessor, preview=False, state=TransferState.SUCCEEDED)
    assert scheduler.tick(NOW, event, dispatch=deferred != "dispatch") is None
    scheduler.transfers.preview.assert_not_called()
    assert scheduler.store.schedules()[0].event_run == event.run_id
    scheduler.suspended = False
    scheduler.transfers.active.return_value = False
    scheduler.transfers.review = None
    assert scheduler.tick(NOW) is not None
    assert scheduler.store.schedules()[0].event_run == ""


@pytest.mark.parametrize("fault", ["source", "profile", "unexpected"])
def test_launch_fault_pauses_without_replay(scheduler, schedule, fault):
    if fault == "source":
        scheduler.transfers.configurations.verified_active.return_value.path = (
            r"C:\other.conf"
        )
    elif fault == "profile":
        scheduler.transfers.profile.return_value = replace(
            schedule.profile, name="other"
        )
    else:
        scheduler.transfers.preview.side_effect = RuntimeError("private details")
    with pytest.raises((OperationError, RuntimeError)):
        scheduler.tick(NOW + timedelta(days=1))
    assert scheduler.current is None
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].state == OccurrenceState.FAILED
    assert "private details" not in repr(scheduler.store.history())
    assert scheduler.tick(NOW + timedelta(days=2)) is None


def test_scheduled_preview_remains_available_with_running_mounts(scheduler):
    scheduler.transfers.running_mounts.return_value = True
    preview = scheduler.tick(NOW + timedelta(days=1))
    assert preview is not None
    scheduler.advance(replace(preview, state=TransferState.REVIEW))
    assert scheduler.store.history()[0].state == OccurrenceState.REVIEW
    scheduler.transfers.execute.assert_not_called()


def test_unexpected_child_retains_ownership_and_suspends(scheduler, schedule):
    scheduler.transfers.preview.side_effect = RuntimeError("failure after child")
    scheduler.transfers.active.side_effect = [False, True]
    with pytest.raises(RuntimeError):
        scheduler.tick(NOW + timedelta(days=1))
    assert scheduler.suspended and scheduler.current is not None
    assert scheduler.store.history()[0].state == OccurrenceState.PREVIEW


def test_legacy_schedule_keeps_trigger_but_cannot_execute(scheduler):
    original = scheduler.store.schedules()[0]
    with scheduler.store.connect() as db:
        raw = json.loads(db.execute("SELECT value FROM schedules").fetchone()[0])
        del raw["automatic_run"]
        raw["automatic_copy"] = True
        db.execute("UPDATE schedules SET value=?", (json.dumps(raw),))
    restarted = Scheduler(scheduler.transfers)
    assert restarted.store.schedules() == (original,)
    preview = restarted.tick(NOW + timedelta(days=1))
    assert preview
    restarted.advance(replace(preview, state=TransferState.REVIEW))
    assert restarted.store.schedules()[0].state == ScheduleState.PAUSED
    assert restarted.store.history()[0].state == OccurrenceState.REVIEW
    restarted.transfers.execute.assert_not_called()


@pytest.mark.parametrize("kind", list(TransferKind))
@pytest.mark.parametrize("mounts", [False, True])
def test_automatic_transfer_and_completion(scheduler, kind, mounts):
    original = scheduler.store.schedules()[0]
    profile = replace(original.profile, kind=kind)
    original = replace(original, profile=profile)
    scheduler.transfers.profile.return_value = profile
    scheduler.transfers.profiles.return_value = (profile,)
    scheduler.transfers.preview.return_value = run(profile=profile)
    scheduler.transfers.running_mounts.return_value = mounts
    scheduler.save(replace(original, automatic_run=True), NOW)
    preview = scheduler.tick(NOW + timedelta(days=1))
    execution = run(
        profile=original.profile,
        state=TransferState.RUNNING,
        preview=False,
    )
    scheduler.transfers.execute.return_value = execution
    assert (
        scheduler.advance(
            replace(preview, state=TransferState.REVIEW, changed=1, removed=1)
        )
        == execution
    )
    scheduler.transfers.execute.assert_called_once_with(
        preview.run_id, confirmed=True, mounts_confirmed=True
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
@pytest.mark.parametrize("automatic", [False, True])
def test_terminal_non_success_pauses(scheduler, state, automatic):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_run=automatic), NOW)
    preview = scheduler.tick(NOW + timedelta(days=1))
    if state == TransferState.REVIEW and automatic:
        # Storage suspension still revokes launch authority.
        scheduler.suspended = True
        scheduler.advance(replace(preview, state=state))
    else:
        scheduler.advance(replace(preview, state=state))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.transfers.review is None
    scheduler.transfers.execute.assert_not_called()


def test_modal_workflow_defers_automatic_run_without_pausing(scheduler):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_run=True), NOW)
    preview = scheduler.tick(NOW + timedelta(days=1))
    reviewed = replace(preview, state=TransferState.REVIEW)
    assert scheduler.advance(reviewed, allow_launch=False) is None
    assert scheduler.advance(None, allow_launch=False) is None
    scheduler.transfers.execute.assert_not_called()
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED
    assert scheduler.current is not None and scheduler.pending_preview == reviewed
    execution = run(
        profile=original.profile, preview=False, state=TransferState.RUNNING
    )
    scheduler.transfers.execute.return_value = execution
    assert scheduler.advance(None) == execution
    assert scheduler.pending_preview is None
    scheduler.transfers.execute.assert_called_once_with(
        reviewed.run_id, confirmed=True, mounts_confirmed=True
    )


def test_failed_execute_and_missing_schedule_are_retained(scheduler):
    original = scheduler.store.schedules()[0]
    scheduler.save(replace(original, automatic_run=True), NOW)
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
