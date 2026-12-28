"""Project due triggers into the serial queue without copying their authority."""

from dataclasses import replace
from datetime import datetime
from uuid import uuid4

from btclone.application.transfer_queue import TransferQueue
from btclone.domain.scheduling import Schedule, ScheduleState, Trigger, utc
from btclone.domain.transfer_queue import QueueEntry, QueueState, source_key


def occurrence_key(schedule: Schedule, now: datetime, login_key: str) -> str:
    """Identify one coalesced occurrence without advancing its deadline."""
    if schedule.trigger in {Trigger.INTERVAL, Trigger.DAILY}:
        if schedule.next_at and utc(schedule.next_at) <= now:
            return "time:" + schedule.next_at
    elif schedule.trigger == Trigger.LOGIN:
        if login_key and login_key != schedule.deferred_login:
            return "login:" + login_key
    elif schedule.trigger == Trigger.SUCCESS and schedule.event_run:
        return "event:" + schedule.event_run
    return ""


def project_due(
    queue: TransferQueue,
    schedules: tuple[Schedule, ...],
    now: datetime,
    login_key: str,
    consumed: set[str],
    clock_key: str | None,
) -> dict[str, tuple[Schedule, str]]:
    """Keep waiting positions stable and drop revoked or superseded triggers.

    The scheduler still owns the claim, including the final database comparison.
    The queue stores no second executable copy of an automatic job.
    """
    snapshot = queue.snapshot
    active = snapshot.running
    due: dict[str, tuple[Schedule, str]] = {}
    for schedule in sorted(schedules, key=lambda s: (s.next_at, s.schedule_id)):
        if schedule.state != ScheduleState.ENABLED:
            continue
        if schedule.trigger == Trigger.LOGIN and schedule.schedule_id in consumed:
            continue
        if (
            schedule.trigger == Trigger.DAILY
            and clock_key is not None
            and schedule.clock_key != clock_key
        ):
            continue
        if (
            active
            and active.trigger
            and active.profile.profile_id == schedule.schedule_id
        ):
            continue
        key = occurrence_key(schedule, now, login_key)
        if key:
            due[schedule.schedule_id] = schedule, key

    pending = dict(due)
    rows: list[QueueEntry] = []
    for entry in snapshot.entries:
        if not entry.trigger or entry.state == QueueState.RUNNING:
            rows.append(entry)
        elif item := pending.pop(entry.profile.profile_id, None):
            schedule = item[0]
            rows.append(
                replace(
                    entry,
                    profile=schedule.profile,
                    trigger=schedule.trigger,
                    source_key=source_key(schedule),
                )
            )
    for schedule, _ in pending.values():
        rows.append(
            QueueEntry(
                str(uuid4()),
                schedule.profile,
                source_key(schedule),
                False,
                trigger=schedule.trigger,
            )
        )
    queue.snapshot = replace(snapshot, entries=tuple(rows))
    return due


def link_run(queue: TransferQueue, entry: QueueEntry, run_id: str) -> None:
    """Use the actual child identity for cancellation and terminal delivery."""
    active = replace(entry, state=QueueState.RUNNING, entry_id=run_id)
    queue.snapshot = queue.snapshot.update(entry, active, 0)
