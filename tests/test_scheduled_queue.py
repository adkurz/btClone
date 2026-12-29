"""Single-dispatch order, durable trigger ownership and manual queue boundaries."""

import re
from dataclasses import replace
from datetime import timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_scheduler_service import scheduler as scheduler
from test_scheduling import NOW
from test_scheduling import schedule as schedule
from test_transfers import run

from btclone.application.scheduling import Scheduler
from btclone.application.transfer_queue import TransferQueue
from btclone.application.transfers import TransferService
from btclone.domain.models import (
    Issue,
    NotificationMode,
    OperationError,
    QueuePreferences,
    Settings,
)
from btclone.domain.scheduling import ScheduleState, Trigger
from btclone.domain.transfer_queue import MAX_ENTRIES, QueueResults, QueueState
from btclone.domain.transfers import TransferKind, TransferState
from btclone.ui.transfer_history import TransferHistory

DUE = NOW + timedelta(hours=5)


@pytest.mark.parametrize(
    "changes",
    [
        {"includes": ("*.txt",)},
        {"kind": TransferKind.SYNC},
        {"config_id": str(uuid4())},
        {"bandwidth": 1024},
    ],
)
def test_stale_success_during_pause_cannot_trigger_on_resume(
    scheduler, schedule, changes
):
    predecessor = replace(schedule.profile, profile_id=str(uuid4()))
    scheduler.transfers.profiles.return_value += (predecessor,)
    scheduler.save(
        replace(
            schedule, trigger=Trigger.SUCCESS, after_profile=predecessor.profile_id
        ),
        NOW,
    )
    queue = scheduler.transfers.queue
    queue.change("pause", enabled=True)
    stale = run(
        profile=replace(predecessor, **changes),
        preview=False,
        state=TransferState.SUCCEEDED,
    )
    assert scheduler.tick(NOW, stale, dispatch=False) is None
    assert not scheduler.store.schedules()[0].event_run
    assert not queue.snapshot.entries
    queue.change("pause", enabled=False)
    assert scheduler.tick(NOW) is None
    assert not scheduler.store.history()
    scheduler.transfers.start.assert_not_called()


def test_coalesced_schedule_shares_order_but_never_manual_authority(
    scheduler, schedule
):
    service = scheduler.transfers
    queue = service.queue
    binding = service.configurations.verified_active()
    queue.change("pause", enabled=True)
    first = queue.add(schedule.profile, binding).entries[0]
    assert scheduler.tick(DUE) is None
    automatic = queue.snapshot.entries[1]
    assert automatic.trigger == Trigger.INTERVAL
    last = queue.add(schedule.profile, binding).entries[-1]
    assert scheduler.tick(DUE + timedelta(hours=6)) is None
    assert queue.snapshot.entries == (first, automatic, last)
    assert queue.store.load().entries == (first, last)
    assert not scheduler.store.history()
    for action in ("hold", "remove", "release"):
        with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
            queue.change(action, automatic)
    queue.change("pause", enabled=False)
    assert scheduler.tick(DUE) is None
    queue.change("first", automatic)
    assert queue.dispatch() is None
    execution = scheduler.tick(DUE)
    assert queue.snapshot.running.entry_id == execution.run_id
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        TransferService.start_queued(service, queue.snapshot.running)
    assert scheduler.tick(DUE) is None
    assert queue.change("clear").entries == (queue.snapshot.running,)
    assert not queue.store.load().entries
    scheduler.advance(replace(execution, state=TransferState.SUCCEEDED))
    assert not queue.snapshot.entries
    assert scheduler.tick(DUE) is None
    assert len(scheduler.store.history()) == 1
    assert (
        scheduler.store.schedules()[0].next_at == (DUE + timedelta(hours=1)).isoformat()
    )


def test_revoke_schedule_while_paused_preserves_manual_copy(scheduler, schedule):
    service = scheduler.transfers
    queue = service.queue
    queue.change("pause", enabled=True)
    scheduler.tick(DUE)
    manual = queue.add(
        schedule.profile, service.configurations.verified_active()
    ).manual[0]
    scheduler.save(replace(schedule, state=ScheduleState.DISABLED))
    queue.change("pause", enabled=False)
    assert scheduler.tick(DUE) is None
    assert queue.snapshot.entries == (manual,)
    assert not scheduler.store.history()
    service.start.assert_not_called()


def test_implicit_manual_restart_pause_leaves_approved_schedules_available(
    scheduler, schedule
):
    service = scheduler.transfers
    manual = service.queue.add(
        schedule.profile, service.configurations.verified_active()
    ).next_entry
    service.queue = TransferQueue(service)
    scheduler = Scheduler(service)
    assert service.queue.snapshot.restored
    assert service.queue.dispatch() is None
    started = scheduler.tick(DUE)
    assert started.profile == schedule.profile
    scheduler.advance(replace(started, state=TransferState.SUCCEEDED))
    assert service.queue.snapshot.entries == (manual,)
    assert service.queue.snapshot.next_entry is None
    service.queue.change("clear")
    assert not service.queue.snapshot.paused


@pytest.mark.parametrize("at_start", [False, True])
def test_scheduled_failure_pauses_both_when_requested(scheduler, at_start):
    service = scheduler.transfers
    queue = service.queue
    queue.configure(queue.limits, QueuePreferences(pause_on_error=True))
    if at_start:
        service.start.side_effect = OperationError(Issue.TRANSFER_FAILED)
        with pytest.raises(OperationError, match=Issue.TRANSFER_FAILED):
            scheduler.tick(DUE)
    else:
        started = scheduler.tick(DUE)
        scheduler.advance(replace(started, state=TransferState.FAILED))
    assert not queue.snapshot.entries and queue.store.load().paused
    assert queue.snapshot.results == QueueResults(failed=1)
    assert scheduler.store.schedules()[0].state == ScheduleState.PAUSED


def test_batch_validation_is_atomic_and_uses_list_order(scheduler, schedule):
    service = scheduler.transfers
    queue = service.queue
    binding = service.configurations.verified_active()
    a = schedule.profile
    b = replace(a, profile_id=str(uuid4()), name="another")
    service.profiles.return_value = (a, b)
    for invalid, issue in (
        ((a, replace(b, name="changed")), Issue.QUEUE_CHANGED),
        ((a, replace(b, config_id=str(uuid4()))), Issue.CONFIG_CONFLICT),
        ((a,) * (MAX_ENTRIES + 1), Issue.QUEUE_FULL),
    ):
        with pytest.raises(OperationError, match=issue):
            queue.add_profiles(invalid, binding)
        assert not queue.snapshot.entries and not queue.store.load().entries
    snapshot = queue.add_profiles((b, a), binding)
    assert snapshot.revision == 1
    assert [e.profile for e in queue.store.load().entries] == [b, a]


@pytest.mark.parametrize("temporary", [True, False])
def test_repeat_rechecks_history_and_never_uses_an_old_preview(
    scheduler, schedule, temporary
):
    service = scheduler.transfers
    queue = service.queue
    binding = service.configurations.verified_active()
    previous = run(
        profile=schedule.profile,
        preview=False,
        state=TransferState.FAILED,
        temporary=temporary,
        config_path=binding.path,
    )
    service.store.record(previous)
    for invalid in (
        replace(previous, run_id=str(uuid4())),
        replace(previous, preview=True),
        replace(previous, state=TransferState.RUNNING),
        replace(previous, additions_only=True),
        replace(
            previous,
            profile=replace(previous.profile, kind=TransferKind.BISYNC),
            temporary=False,
            bisync_resync="newer",
        ),
    ):
        with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
            queue.repeat(invalid, binding)
    other = replace(previous, config_path=binding.path + "2")
    service.store.record(other)
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        queue.repeat(previous, binding)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        queue.repeat(other, binding)
    service.store.record(previous)
    (job,) = queue.repeat(previous, binding).entries
    assert job.entry_id != previous.run_id and job.trigger is None
    if temporary:
        assert job.profile.profile_id != previous.profile.profile_id
        assert job.state == QueueState.REVIEW and queue.dispatch() is None
    else:
        assert job.profile == previous.profile and queue.snapshot.next_entry == job


@pytest.mark.parametrize("mode", list(NotificationMode))
@pytest.mark.parametrize("failed", [True, False])
def test_queue_summary_uses_measured_results_once_without_paths(
    scheduler, schedule, mode, failed
):
    ui = MagicMock()
    ui._ = lambda text: text
    owner = ui.owner
    owner.service.settings = Settings(notifications=mode)
    history = TransferHistory(ui)
    service = scheduler.transfers
    service.completed = None
    service.cancel.is_set.return_value = False
    queue = service.queue
    a, b = queue.add_profiles(
        (schedule.profile, schedule.profile), service.configurations.verified_active()
    ).entries
    first = run(
        profile=a.profile,
        run_id=a.entry_id,
        state=TransferState.FAILED if failed else TransferState.SUCCEEDED,
        preview=False,
    )
    second = run(
        profile=b.profile,
        run_id=b.entry_id,
        state=TransferState.SUCCEEDED,
        preview=False,
    )
    queue.dispatch()
    for _ in range(2):
        queue.finish(first)
        history.notify_queue(first, queue.snapshot)
    balloon = owner.desktop.tray.ShowBalloon
    balloon.assert_not_called()
    queue.dispatch()
    for _ in range(2):
        queue.finish(second)
        history.notify_queue(second, queue.snapshot)
        history.finish_batch(queue.snapshot)
    assert queue.snapshot.results == QueueResults(2 - int(failed), int(failed))
    if mode == NotificationMode.ALL or (failed and mode == NotificationMode.ERRORS):
        balloon.assert_called_once()
        message = balloon.call_args.args[1]
        assert (
            first.profile.name not in message
            and first.profile.source.path not in message
        )
        assert re.findall(r"\d+", message) == [
            str(2 - int(failed)),
            str(int(failed)),
            "0",
        ]
    else:
        balloon.assert_not_called()


def test_blocked_attempt_and_cancelled_retry_are_separate_batches(scheduler, schedule):
    ui = MagicMock()
    ui._ = lambda text: text
    ui.owner.service.settings = Settings(notifications=NotificationMode.ERRORS)
    history = TransferHistory(ui)
    service = scheduler.transfers
    service.completed = None
    service.cancel.is_set.return_value = False
    queue = service.queue
    queue.add(schedule.profile, service.configurations.verified_active())
    for issue in (Issue.CONFIG_CONFLICT, Issue.CANCELLED):
        service.start_queued.side_effect = OperationError(issue)
        with pytest.raises(OperationError, match=issue):
            queue.dispatch()
        history.finish_batch(queue.snapshot)
        history.finish_batch(queue.snapshot)
        queue.change("release", queue.snapshot.entries[0])
    assert queue.snapshot.results == QueueResults(failed=1, cancelled=1)
    ui.owner.desktop.tray.ShowBalloon.assert_called_once()
    messages = ui.owner.frame.SetStatusText.call_args_list
    assert [re.findall(r"\d+", call.args[0]) for call in messages] == [
        ["0", "1", "0"],
        ["0", "0", "1"],
    ]


def test_scheduled_start_failure_waits_for_owned_child(scheduler):
    service = scheduler.transfers
    started = service.start.return_value
    service.failed_start_run_id.return_value = started.run_id
    service.start.side_effect = OperationError(Issue.TRANSFER_FAILED)
    with pytest.raises(OperationError, match=Issue.TRANSFER_FAILED):
        scheduler.tick(DUE)
    assert service.queue.snapshot.results == QueueResults()
    failed = replace(started, state=TransferState.FAILED)
    scheduler.advance(failed)
    service.queue.finish(failed)
    assert service.queue.snapshot.results == QueueResults(failed=1)
    assert service.queue.snapshot.last_completed_id == failed.run_id


def test_login_is_visible_once_and_explicit_pause_overrides_restart(
    scheduler, schedule
):
    service = scheduler.transfers
    queue = service.queue
    queue.add(schedule.profile, service.configurations.verified_active())
    service.queue = queue = TransferQueue(service)
    scheduler.store.save(replace(schedule, trigger=Trigger.LOGIN))
    scheduler.tick(DUE, dispatch=False)
    assert (
        queue.snapshot.restored and queue.snapshot.next_entry.trigger == Trigger.LOGIN
    )
    queue.change("pause", enabled=True)
    assert not queue.snapshot.restored
    assert scheduler.tick(DUE) is None
    queue.change("clear")
    queue.change("pause", enabled=False)
    started = scheduler.tick(DUE)
    scheduler.advance(replace(started, state=TransferState.SUCCEEDED))
    scheduler.tick(DUE, dispatch=False)
    assert not queue.snapshot.entries
    assert not scheduler.tick(DUE)
    service.start.assert_called_once()


def test_history_lookup_rejects_mismatched_run_id(scheduler, schedule):
    store = scheduler.transfers.store
    previous = run(profile=schedule.profile, preview=False, state=TransferState.FAILED)
    store.record(previous)
    replacement = str(uuid4())
    with store.connect() as db:
        db.execute("UPDATE history SET id=? WHERE id=?", (replacement, previous.run_id))
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.history_run(replacement)
