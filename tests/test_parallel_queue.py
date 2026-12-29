"""Parallel ownership, conflict evidence, admission and durable recovery."""

import sqlite3
import threading
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_scheduling import NOW, occurrence
from test_scheduling import schedule as schedule
from test_transfer_failures import service_for
from test_transfer_safety import safety as safety
from test_transfers import run

from btclone.application.transfer_pool import TransferPool
from btclone.application.transfer_queue import TransferQueue
from btclone.application.transfer_safety import prepare
from btclone.domain.models import Issue, OperationError, TransferLimits
from btclone.domain.scheduling import OccurrenceState, ScheduleState, Trigger
from btclone.domain.transfer_paths import TransferAccess
from btclone.domain.transfer_queue import QueueEntry, QueueState
from btclone.domain.transfers import Endpoint, TransferKind, TransferState
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.transfer_store import TransferStore


@pytest.mark.parametrize(
    "jobs,rate", [(0, 1), (9, 0), (True, 0), (1, -1), (1, 2**63), (1, False)]
)
def test_invalid_limits(jobs, rate):
    with pytest.raises(ValueError):
        TransferLimits(jobs, rate)


def test_allocations_and_settings_upgrade(workspace):
    limits = TransferLimits(3, 10)
    assert limits.effective(None) == limits.effective(0) == limits.effective(5) == 3
    assert limits.effective(2) == 2
    assert TransferLimits(8, 3).slots == 3 and TransferLimits(8, 3).effective(0) == 1
    assert TransferLimits(8).effective(None) is None
    store = SqliteSettings(workspace)
    old = store.save(replace(store.load(), close_to_tray=True))
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("ALTER TABLE settings DROP COLUMN transfer_jobs")
        db.execute("ALTER TABLE settings DROP COLUMN transfer_bandwidth")
        db.execute("ALTER TABLE settings DROP COLUMN queue_pause_on_error")
        db.execute("ALTER TABLE settings DROP COLUMN queue_auto_resume")
        db.execute("PRAGMA user_version=8")
    store = SqliteSettings(workspace)
    assert store.load() == old
    assert len(list(workspace.glob("settings-v8-*"))) == 1
    saved = store.save(replace(old, transfer_limits=limits))
    assert SqliteSettings(workspace).load() == saved


@pytest.mark.parametrize("kind", list(TransferKind))
def test_reads_writes_backups_and_wrappers(safety, kind):
    remotes, p, definitions, rows, root = safety
    first = prepare(remotes, replace(p, kind=kind)).access
    copy = replace(p, destination=Endpoint(str(root / "other")))
    assert first.conflicts(prepare(remotes, copy).access) == (
        kind in {TransferKind.MOVE, TransferKind.BISYNC}
    )
    child = Endpoint("DESTINATION/a", rows[1].remote_id)
    assert first.conflicts(prepare(remotes, replace(copy, source=child)).access)
    assert first.conflicts(
        prepare(
            remotes,
            replace(copy, destination=Endpoint("out", rows[1].remote_id), backup=child),
        ).access
    )
    assert first.conflicts(
        prepare(
            remotes,
            replace(
                copy,
                source=Endpoint("in", rows[1].remote_id),
                kind=TransferKind.BISYNC,
                source_backup=child,
            ),
        ).access
    )
    source = Endpoint("empty", rows[2].remote_id)
    crypt = prepare(remotes, replace(copy, source=source)).access
    writer = replace(p, destination=Endpoint("encrypted/file", rows[0].remote_id))
    assert crypt.conflicts(prepare(remotes, writer).access)
    definitions["wrapped"] = {"type": "alias", "remote": "second:destination"}
    assert first.conflicts(prepare(remotes, replace(copy, source=source)).access)
    definitions["wrapped"] = {"type": "alias", "remote": str(root / "other")}
    assert prepare(remotes, copy).access.conflicts(
        prepare(remotes, replace(p, source=source)).access
    )
    definitions["wrapped"] = {"type": "custom", "upstreams": "unknown"}
    assert prepare(remotes, replace(copy, source=source)).access.uncertain
    definitions["wrapped"] = {"type": "webdav", "url": "ambiguous"}
    assert prepare(remotes, replace(copy, source=source)).access.uncertain


@pytest.mark.parametrize("kind", [TransferKind.COPY, TransferKind.SYNC])
@pytest.mark.parametrize("tag", [":writeback", ":ro", ":nc", ""])
def test_union_source_reserves_only_the_writeback_branch(safety, kind, tag):
    remotes, p, definitions, rows, root = safety
    definitions["wrapped"] = {
        "type": "union",
        "upstreams": f'first:{tag} "second:shared:ro"',
    }
    definitions["first"] = {"type": "alias", "remote": "second:cached"}
    job = replace(p, kind=kind, source=Endpoint("files", rows[2].remote_id))
    access = prepare(remotes, job).access

    def reader(path):
        other = replace(
            p,
            source=Endpoint(path, rows[1].remote_id),
            destination=Endpoint(str(root / "out")),
        )
        return prepare(remotes, other).access

    for path in ("cached", "cached/files", "cached/files/child"):
        other = reader(path)
        assert access.conflicts(other) == (tag == ":writeback")
        assert other.conflicts(access) == (tag == ":writeback")
    assert not access.conflicts(reader("cached/other"))
    assert not access.conflicts(reader("shared/files"))


def test_unresolved_writeback_branch_keeps_union_exclusive(safety):
    remotes, p, definitions, rows, _ = safety
    definitions["wrapped"] = {
        "type": "union",
        "upstreams": "first::writeback second:shared",
    }
    definitions["first"] = {"type": "alias", "remote": ""}
    job = replace(p, source=Endpoint("", rows[2].remote_id))
    assert prepare(remotes, job).access.uncertain


def test_union_writeback_directory_name_is_not_a_tag(safety):
    remotes, p, definitions, rows, root = safety
    definitions["wrapped"] = {
        "type": "union",
        "upstreams": "first:writeback second:src",
    }
    job = replace(p, source=Endpoint("", rows[2].remote_id))
    reader = replace(
        p,
        source=Endpoint("writeback", rows[0].remote_id),
        destination=Endpoint(str(root / "out")),
    )
    access = prepare(remotes, job).access
    assert not access.conflicts(prepare(remotes, reader).access)
    assert access.conflicts(
        prepare(remotes, replace(reader, kind=TransferKind.MOVE)).access
    )


def test_pool_skips_conflicts_and_retains_independent_cancellations(safety):
    remotes, p, _, _, root = safety
    pool = TransferPool()
    child = Mock(run=run(profile=p))
    pool.add(child, prepare(remotes, p).access)
    other = replace(p, profile_id=str(uuid4()), destination=Endpoint(str(root / "out")))

    def entry(profile):
        return QueueEntry(str(uuid4()), profile, "a" * 64, False)

    rows = entry(p), entry(replace(p, profile_id=str(uuid4()))), entry(other)
    cancel = threading.Event()
    choice, blocked = pool.choose(remotes, cancel, rows, ())
    assert choice == rows[-1]
    assert blocked == tuple((e.entry_id, child.run.run_id) for e in rows[:2])
    assert pool.choose(remotes, cancel, rows[:2], blocked) == (None, blocked)
    second = Mock(run=run(profile=other))
    pool.add(second, TransferAccess())
    for item in (child, second):
        pool.request(item.run.run_id)
        assert pool.cancelling(item.run.run_id)
    pool.apply_cancellations(False)
    for item in (child, second):
        item.request_cancel.assert_called_once()
        pool.release(item.run.run_id)
    pool.request(child.run.run_id)
    assert not pool.requests
    cancel.set()
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        pool.choose(remotes, cancel, rows, ())


def test_no_launch_on_uncertain_parallel_preflight(safety):
    remotes, p, _, _, _ = safety
    pool = TransferPool()
    child = Mock(run=run(profile=p))
    pool.add(child, prepare(remotes, p).access)
    row = QueueEntry(str(uuid4()), replace(p, profile_id=str(uuid4())), "f" * 64, False)
    remotes.snapshot = Mock(side_effect=OperationError(Issue.CONFIG_ACCESS))
    assert pool.choose(remotes, threading.Event(), (row,), ()) == (
        None,
        ((row.entry_id, child.run.run_id),),
    )
    remotes.snapshot.side_effect = OperationError(Issue.STATE_STORAGE)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        pool.choose(remotes, threading.Event(), (row,), ())


def test_direct_menu_permission_cannot_outlive_a_retargeted_alias(safety, monkeypatch):
    remotes, profile, definitions, rows, workspace = safety
    service = service_for(workspace, monkeypatch)
    service.remotes = remotes
    service.queue.configure(TransferLimits(2))
    active = run(profile=profile, preview=False, state=TransferState.RUNNING)
    service.pool.add(Mock(run=active), prepare(remotes, profile).access)
    candidate = replace(
        profile,
        profile_id=str(uuid4()),
        destination=Endpoint("child", rows[2].remote_id),
    )
    definitions["wrapped"] = {"type": "alias", "remote": "second:other"}
    assert service.can_run_now(candidate)
    definitions["wrapped"]["remote"] = "second:destination"
    with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
        service.start(candidate)
    assert service.pool.runs() == (active,)
    assert not service.queue.snapshot.entries and not service.history()

    definitions["wrapped"]["remote"] = "second:other"
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        service.start(candidate, launch_cancel=cancelled)
    assert not service.cancel.is_set() and not service.pool.cancelling(active.run_id)
    assert service.pool.runs() == (active,)


def test_parallel_manual_recovery_never_replays_claims(workspace, schedule):
    service = Mock(
        store=TransferStore(workspace),
        completed=None,
        review=None,
        cancel=threading.Event(),
    )
    service.active.return_value = False
    q = TransferQueue(service)
    q.configure(TransferLimits(3))
    profiles = tuple(
        replace(schedule.profile, profile_id=str(uuid4())) for _ in range(4)
    )
    service.profiles.return_value = profiles
    binding = SimpleNamespace(
        config_id=profiles[0].config_id,
        source=schedule.source,
        path=schedule.path,
        cwd=schedule.cwd,
        location_context=(),
    )
    q.add_profiles(profiles, binding)
    for _ in range(3):
        q.dispatch()
    assert q.dispatch() is None
    first, second, third, last = q.snapshot.entries
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        q.change("up", last)
    service.store.record(
        run(
            profile=second.profile,
            run_id=second.entry_id,
            preview=False,
            state=TransferState.SUCCEEDED,
        )
    )
    restarted = TransferQueue(service)
    assert restarted.snapshot.paused
    assert {
        e.entry_id
        for e in restarted.snapshot.entries
        if e.state == QueueState.INTERRUPTED
    } == {first.entry_id, third.entry_id}
    assert restarted.snapshot.entries[-1] == last and restarted.dispatch() is None


def test_parallel_schedule_v2_upgrade_recovery_and_pending_success(workspace, schedule):
    store = ScheduleStore(workspace)
    with store.connect() as db:
        db.execute("DROP INDEX active_schedule")
        db.execute(
            "CREATE UNIQUE INDEX single_active ON occurrences(active) WHERE active=1"
        )
        db.execute("PRAGMA user_version=2")
    store = ScheduleStore(workspace)
    assert len(list(workspace.glob("schedules-v2-to-v3-*.sqlite3.backup"))) == 1
    for _ in range(2):
        item = replace(
            schedule,
            profile=replace(schedule.profile, profile_id=str(uuid4())),
            trigger=Trigger.SUCCESS,
            after_profile=str(uuid4()),
        )
        store.save(item)
        assert store.claim(item, item, occurrence(item), capacity=2)
        assert not store.claim(
            item, item, occurrence(item, "time:" + NOW.isoformat()), capacity=3
        )
    store.pending_event(item, str(uuid4()))
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.pending_event(item, str(uuid4()))
    store.recover()
    assert len(store.history()) == 2 and all(
        o.state == OccurrenceState.INTERRUPTED for o in store.history()
    )
    assert all(s.state == ScheduleState.PAUSED for s in store.schedules())


def test_reader_does_not_overtake_a_blocked_producer(safety):
    remotes, p, _, _, root = safety
    pool = TransferPool()
    child = Mock(run=run(profile=p))
    pool.add(child, prepare(remotes, p).access)

    def job(source, name):
        profile = replace(
            p,
            profile_id=str(uuid4()),
            source=source,
            destination=Endpoint(str(root / name)),
        )
        return QueueEntry(str(uuid4()), profile, "d" * 64, False)

    producer = job(p.destination, "produced")
    reader = job(producer.profile.destination, "archive")
    unrelated = job(p.source, "another")
    chosen, blocked = pool.choose(
        remotes, threading.Event(), (producer, reader, unrelated), ()
    )
    assert chosen == unrelated
    assert blocked == (
        (producer.entry_id, child.run.run_id),
        (reader.entry_id, child.run.run_id),
    )
    # Holding the producer removes that ordering constraint.
    assert pool.choose(remotes, threading.Event(), (reader,), blocked)[0] == reader


def test_long_temporary_run_keeps_ownership_across_history_pruning(workspace):
    from history_helpers import seed_history

    store = TransferStore(workspace)
    active = run(preview=False, temporary=True, state=TransferState.RUNNING)
    store.record(active)
    seed_history(
        store, (run(preview=False, state=TransferState.SUCCEEDED) for _ in range(200))
    )
    store.record(run(preview=False, state=TransferState.SUCCEEDED))
    assert active not in store.history()
    assert store.history_run(active.run_id) == active
    store.recover()
    assert store.history_run(active.run_id) is None
    assert len(store.history()) == 200 and all(
        not r.state.active for r in store.history()
    )


def test_overlapping_event_coalesces_without_replacing_active_claim(
    workspace, schedule
):
    from btclone.application.scheduling import Scheduler

    service = Mock(store=TransferStore(workspace))
    service.configurations.repository.directory = workspace
    service.active.return_value = False
    service.queue = TransferQueue(service)
    predecessor = replace(schedule.profile, profile_id=str(uuid4()))
    service.profiles.return_value = (predecessor, schedule.profile)
    service.profile.return_value = schedule.profile
    service.configurations.verified_active.return_value = SimpleNamespace(
        config_id=schedule.profile.config_id,
        source=schedule.source,
        path=schedule.path,
        cwd=schedule.cwd,
        location_context=(),
    )
    manager = Scheduler(service)
    item = replace(
        schedule, trigger=Trigger.SUCCESS, after_profile=predecessor.profile_id
    )
    manager.store.save(item)
    active = run(profile=item.profile, preview=False, state=TransferState.RUNNING)
    service.start.return_value = active

    def success():
        return run(profile=predecessor, preview=False, state=TransferState.SUCCEEDED)

    assert manager.tick(NOW, success()) == active
    later = success()
    assert manager.tick(NOW, later) is None
    stale = replace(success(), profile=replace(predecessor, checksum=True))
    assert manager.tick(NOW, stale) is None
    assert manager.current.run_id == active.run_id
    assert manager.store.schedules()[0].event_run == later.run_id
    manager.advance(replace(active, state=TransferState.SUCCEEDED))
    assert not manager.claims
    assert manager.store.schedules()[0].event_run == later.run_id


def test_recovery_rejects_mismatched_active_occurrence(workspace, schedule):
    store = ScheduleStore(workspace)
    store.save(schedule)
    assert store.claim(schedule, schedule, occurrence(schedule))
    with store.connect() as db:
        db.execute("UPDATE occurrences SET key='other'")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.recover()
