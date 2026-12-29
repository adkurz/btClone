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
from btclone.application.transfer_queue import TransferQueue
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, ScheduleState, Trigger
from btclone.domain.transfers import TransferKind, TransferState
from btclone.infrastructure.schedule_store import encode
from btclone.infrastructure.transfer_store import TransferStore


@pytest.fixture
def scheduler(workspace, schedule):
    transfers = MagicMock()
    transfers.store = TransferStore(workspace)
    transfers.queue = TransferQueue(transfers)
    transfers.configurations.repository.directory = workspace
    transfers.configurations.verified_active.return_value = SimpleNamespace(
        config_id=schedule.profile.config_id,
        path=schedule.path,
        cwd=schedule.cwd,
        source=schedule.source,
        location_context=schedule.location_context,
        observation=SimpleNamespace(sha256="a" * 64),
    )
    transfers.active.return_value = False
    transfers.failed_start_run_id.return_value = None
    transfers.running_mounts.return_value = False
    transfers.profile.return_value = schedule.profile
    transfers.profiles.return_value = (schedule.profile,)
    transfers.review = None
    transfers.start.return_value = run(
        profile=schedule.profile, preview=False, state=TransferState.RUNNING
    )
    result = Scheduler(transfers, login_key="logon-one")
    result.save(schedule, NOW)
    return result


@pytest.mark.parametrize("guard", ["suspended", "current", "active"])
def test_busy_does_not_claim(scheduler, schedule, guard):
    if guard == "active":
        scheduler.transfers.active.return_value = True
    elif guard == "current":
        scheduler.current = occurrence(schedule)
    else:
        scheduler.suspended = True
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    assert scheduler.store.history() == ()


@pytest.mark.parametrize("restart", [False, True])
def test_old_profile_snapshot_pauses_before_dispatch(scheduler, schedule, restart):
    # Obsolete state written before profile saves revoked schedule authority.
    edited = replace(schedule.profile, name="changed while schedule was enabled")
    scheduler.transfers.profiles.return_value = (edited,)
    scheduler.transfers.profile.return_value = edited
    scheduler.store.save(
        replace(scheduler.store.schedules()[0], event_run=str(uuid4()))
    )
    if restart:
        scheduler = Scheduler(scheduler.transfers)
        assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    saved = scheduler.store.schedules()[0]
    assert saved.state == ScheduleState.PAUSED
    assert saved.issue == Issue.SCHEDULE_PROFILE_CHANGED
    assert not saved.event_run and not saved.next_at
    assert scheduler.store.history() == ()
    scheduler.transfers.start.assert_not_called()
    scheduler.transfers.preview.assert_not_called()


def test_profile_snapshot_is_checked_again_after_claim(scheduler, schedule):
    # A profile change can appear between the idle scan and launch validation.
    scheduler.transfers.profile.return_value = replace(schedule.profile, name="changed")
    with pytest.raises(OperationError, match=Issue.SCHEDULE_PROFILE_CHANGED):
        scheduler.tick(NOW + timedelta(days=2))
    paused = scheduler.store.schedules()[0]
    assert paused.state == ScheduleState.PAUSED
    assert paused.issue == Issue.SCHEDULE_PROFILE_CHANGED
    assert not paused.next_at
    assert scheduler.store.history()[0].issue == Issue.SCHEDULE_PROFILE_CHANGED
    scheduler.transfers.start.assert_not_called()
    scheduler.transfers.preview.assert_not_called()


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
    scheduler.transfers.start.assert_not_called()
    assert not scheduler.store.history()
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED


def test_disabled_and_missing_deadline(scheduler, schedule):
    scheduler.store.save(replace(schedule, state=ScheduleState.DISABLED))
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    scheduler.store.save(replace(schedule, next_at=""))
    assert scheduler.tick(NOW + timedelta(days=2)) is None


def test_source_approval_requires_same_identity_and_fresh_selection(scheduler):
    saved = scheduler.store.schedules()[0]
    binding = scheduler.transfers.configurations.verified_active.return_value
    assert saved.activation_draft(binding) is None
    binding.config_id = str(uuid4())
    assert saved.activation_draft(binding) is None
    binding.config_id = saved.profile.config_id
    binding.path = r"C:\other.conf"
    assert saved.activation_draft(binding) is None
    binding.path = saved.path
    binding.location_context = (("HOME", r"C:\new"),)
    draft = saved.activation_draft(binding)
    assert draft is not None and draft.state == ScheduleState.DISABLED
    assert not draft.next_at and not draft.event_run
    binding.cwd = r"C:\changed-again"
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        scheduler.save(replace(draft, state=ScheduleState.ENABLED), NOW)
    assert scheduler.store.schedules() == (saved,)
    scheduler.transfers.start.assert_not_called()


def test_new_source_cannot_inherit_a_pending_login(scheduler, schedule):
    scheduler.save(replace(schedule, trigger=Trigger.LOGIN), NOW)
    scheduler = Scheduler(scheduler.transfers, login_key="logon-two")
    binding = scheduler.transfers.configurations.verified_active.return_value
    binding.cwd = r"C:\new-working-directory"
    draft = scheduler.store.schedules()[0].activation_draft(binding)
    scheduler.save(replace(draft, state=ScheduleState.ENABLED), NOW)
    assert scheduler.tick(NOW) is None
    assert not scheduler.store.history()
    assert Scheduler(scheduler.transfers, login_key="logon-three").tick(NOW)


@pytest.mark.parametrize("existing", [False, True])
def test_enabling_login_waits_for_a_new_session(scheduler, schedule, existing):
    if not existing:
        scheduler.store.remove(schedule.schedule_id)
    assert scheduler.tick(NOW) is None
    later = NOW + timedelta(hours=6)
    login = replace(schedule, trigger=Trigger.LOGIN)
    scheduler.save(login, later)
    assert scheduler.tick(later) is None
    scheduler = Scheduler(scheduler.transfers, login_key="logon-one")
    scheduler.save(login, later)
    assert scheduler.tick(later) is None
    assert scheduler.store.history() == ()
    scheduler.transfers.start.assert_not_called()
    scheduler.transfers.preview.assert_not_called()
    assert Scheduler(scheduler.transfers, login_key="logon-two").tick(later)


@pytest.mark.parametrize("change", ["disable", "interval", "profile"])
def test_revoking_pending_login_prevents_same_session_reactivation(
    scheduler, schedule, change
):
    login = replace(schedule, trigger=Trigger.LOGIN)
    scheduler.save(login, NOW)
    scheduler = Scheduler(scheduler.transfers, login_key="logon-two")
    assert scheduler.tick(NOW, dispatch=False) is None
    if change == "disable":
        scheduler.save(replace(login, state=ScheduleState.DISABLED), NOW)
    elif change == "interval":
        scheduler.save(schedule, NOW)
    else:
        edited = replace(schedule.profile, name="edited")
        scheduler.store.pause_changed_profile(edited)
        scheduler.transfers.profiles.return_value = (edited,)
        scheduler.transfers.profile.return_value = edited
        login = replace(login, profile=edited)
    scheduler.save(login, NOW)
    assert scheduler.tick(NOW) is None
    assert scheduler.store.history() == ()
    scheduler.transfers.start.assert_not_called()
    assert Scheduler(scheduler.transfers, login_key="logon-three").tick(NOW)


def test_normal_start_cannot_grant_a_run_for_the_current_login(
    scheduler, schedule, monkeypatch
):
    normal = Scheduler(scheduler.transfers)
    login = replace(schedule, trigger=Trigger.LOGIN)
    original = normal.store.schedules()
    probe = MagicMock(side_effect=OperationError(Issue.LOGIN_STARTUP))
    monkeypatch.setattr("btclone.application.scheduling.logon_identity", probe)
    with pytest.raises(OperationError, match=Issue.LOGIN_STARTUP):
        normal.save(login, NOW)
    assert normal.store.schedules() == original
    probe.side_effect = None
    probe.return_value = "logon-one"
    normal.save(login, NOW)
    assert normal.tick(NOW) is None
    assert Scheduler(normal.transfers, login_key="logon-one").tick(NOW) is None
    normal.transfers.start.assert_not_called()
    assert Scheduler(normal.transfers, login_key="logon-two").tick(NOW)


def test_pending_login_survives_busy_worker_and_runs_once(scheduler, schedule):
    login = replace(schedule, trigger=Trigger.LOGIN)
    scheduler.save(login, NOW)
    scheduler = Scheduler(scheduler.transfers, login_key="logon-two")
    scheduler.transfers.active.return_value = True
    assert scheduler.tick(NOW) is None
    scheduler.transfers.active.return_value = False
    scheduler.save(scheduler.store.schedules()[0], NOW)
    first = scheduler.tick(NOW)
    assert first
    assert scheduler.advance(None) is None
    assert scheduler.advance(first) == first
    assert scheduler.advance(replace(first, run_id=str(uuid4()))) is not None
    scheduler.advance(replace(first, state=TransferState.SUCCEEDED, preview=False))
    assert scheduler.tick(NOW + timedelta(days=2)) is None
    assert Scheduler(scheduler.transfers, login_key="logon-two").tick(NOW) is None
    scheduler.transfers.start.assert_called_once()


def test_existing_login_without_activation_marker_runs_at_startup(scheduler, schedule):
    scheduler.store.save(replace(schedule, trigger=Trigger.LOGIN))
    assert Scheduler(scheduler.transfers).tick(NOW) is None
    assert Scheduler(scheduler.transfers, login_key="logon-two").tick(NOW)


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
    assert scheduler.tick(NOW, replace(event, temporary=True)) is None
    started = scheduler.tick(NOW, event)
    assert started
    scheduler.advance(replace(started, state=TransferState.SUCCEEDED, preview=False))
    assert scheduler.tick(NOW, event) is None


@pytest.mark.parametrize("deferred", ["dispatch", "suspended", "active"])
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
    event = run(profile=predecessor, preview=False, state=TransferState.SUCCEEDED)
    assert scheduler.tick(NOW, event, dispatch=deferred != "dispatch") is None
    scheduler.transfers.start.assert_not_called()
    assert scheduler.store.schedules()[0].event_run == event.run_id
    scheduler.suspended = False
    scheduler.transfers.active.return_value = False
    scheduler.transfers.review = None
    assert scheduler.tick(NOW) is not None
    assert scheduler.store.schedules()[0].event_run == ""


@pytest.mark.parametrize("fault", ["source", "unexpected"])
def test_launch_fault_pauses_without_replay(scheduler, schedule, fault):
    if fault == "source":
        scheduler.transfers.configurations.verified_active.return_value.path = (
            r"C:\other.conf"
        )
    else:
        scheduler.transfers.start.side_effect = RuntimeError("private details")
    with pytest.raises((OperationError, RuntimeError)):
        scheduler.tick(NOW + timedelta(days=1))
    assert scheduler.current is None
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.store.history()[0].state == OccurrenceState.FAILED
    assert "private details" not in repr(scheduler.store.history())
    assert scheduler.tick(NOW + timedelta(days=2)) is None


def test_unexpected_child_retains_ownership_and_suspends(scheduler, schedule):
    scheduler.transfers.start.side_effect = RuntimeError("failure after child")
    scheduler.transfers.active.side_effect = [False, True]
    with pytest.raises(RuntimeError):
        scheduler.tick(NOW + timedelta(days=1))
    assert scheduler.suspended and scheduler.current is not None
    assert scheduler.store.history()[0].state == OccurrenceState.RUNNING


@pytest.mark.parametrize(
    "flags", [{}, {"automatic_copy": True}, {"automatic_run": False}]
)
def test_legacy_schedule_requires_explicit_enable_before_execution(scheduler, flags):
    original = scheduler.store.schedules()[0]
    previous = occurrence(original, "time:" + NOW.isoformat())
    assert scheduler.store.claim(original, original, previous)
    scheduler.store.record(replace(previous, state=OccurrenceState.SUCCEEDED))
    history = scheduler.store.history()
    with scheduler.store.connect() as db:
        raw = json.loads(db.execute("SELECT value FROM schedules").fetchone()[0])
        del raw["automatic_run"]
        raw.update(flags, event_run=str(uuid4()))
        db.execute("UPDATE schedules SET value=?", (json.dumps(raw),))
    restarted = Scheduler(scheduler.transfers)
    paused = replace(
        original,
        state=ScheduleState.PAUSED,
        issue=Issue.SCHEDULE_PREVIEW_ONLY,
        next_at="",
    )
    assert restarted.store.schedules() == (paused,)
    with restarted.store.connect() as db:
        saved = json.loads(db.execute("SELECT value FROM schedules").fetchone()[0])
        assert saved["state"] == ScheduleState.PAUSED and not saved["automatic_run"]
    later = NOW + timedelta(days=1)
    assert restarted.tick(later) is None
    assert restarted.store.history() == history
    restarted.transfers.start.assert_not_called()
    restarted.transfers.preview.assert_not_called()
    restarted.save(replace(paused, state=ScheduleState.ENABLED), later)
    assert restarted.tick(later) is None
    assert restarted.store.history() == history
    assert not restarted.tick(later + timedelta(hours=1)).preview
    restarted.transfers.start.assert_called_once_with(
        original.profile, reset_cancel=True
    )


@pytest.mark.parametrize("kind", list(TransferKind))
@pytest.mark.parametrize("mounts", [False, True])
def test_automatic_transfer_and_completion(scheduler, kind, mounts):
    original = scheduler.store.schedules()[0]
    profile = replace(original.profile, kind=kind)
    original = replace(original, profile=profile)
    scheduler.transfers.profile.return_value = profile
    scheduler.transfers.profiles.return_value = (profile,)
    scheduler.transfers.running_mounts.return_value = mounts
    scheduler.save(original, NOW)
    execution = run(profile=profile, state=TransferState.RUNNING, preview=False)
    scheduler.transfers.start.return_value = execution
    assert scheduler.tick(NOW + timedelta(days=1)) == execution
    scheduler.transfers.start.assert_called_once_with(profile, reset_cancel=True)
    scheduler.transfers.preview.assert_not_called()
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
@pytest.mark.parametrize("suspended", [False, True])
def test_terminal_non_success_pauses(scheduler, state, suspended):
    started = scheduler.tick(NOW + timedelta(days=1))
    scheduler.suspended = suspended
    scheduler.advance(replace(started, state=state))
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED
    assert scheduler.transfers.review is None
    scheduler.transfers.execute.assert_not_called()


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
    scheduler.transfers.start.side_effect = lambda profile, *, reset_cancel: run(
        profile=profile, preview=False, state=TransferState.RUNNING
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
    scheduler.transfers.start.side_effect = lambda profile, *, reset_cancel: run(
        profile=profile, preview=False, state=TransferState.RUNNING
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
