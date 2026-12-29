"""Observe independent, owned rclone processes using only disposable local data."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from test_scheduling import NOW
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError, TransferLimits
from btclone.domain.scheduling import OccurrenceState
from btclone.domain.transfer_queue import QueueState
from btclone.domain.transfers import Endpoint, TransferState


@pytest.fixture(params=["manual", "scheduled"])
def alias_queue(configs, monkeypatch, request):
    """Keep one slot occupied and a writer waiting for that slot's output."""
    scheduler, service, schedule, src, dst, config = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    root = src.parent
    produced, other, archive = root / "produced", root / "other", root / "archive"
    produced.mkdir()
    other.mkdir()
    (produced / "new.txt").write_bytes(b"old")
    remotes = service.remotes
    remotes.begin("readsource", "alias", {"remote": str(other)})
    remote = next(r for r in remotes.list() if r.name == "readsource")
    writer = replace(
        schedule.profile,
        profile_id=str(uuid4()),
        name="Writer",
        source=Endpoint(str(dst)),
        destination=Endpoint(str(produced)),
    )
    reader = replace(
        schedule.profile,
        name="Reader",
        source=Endpoint("", remote.remote_id),
        destination=Endpoint(str(archive)),
    )
    active = replace(schedule.profile, profile_id=str(uuid4()), name="Active")
    for profile in (active, writer, reader):
        service.save(profile)
    queue = service.queue
    queue.configure(TransferLimits(2))
    binding = config.verified_active()
    queue.add(writer, binding)
    due = NOW + timedelta(hours=2)
    if request.param == "scheduled":
        scheduler.save(replace(schedule, profile=reader), NOW)
        scheduler.tick(due, dispatch=False)
    else:
        queue.add(reader, binding)
    path = Path(binding.path)

    def retarget():
        data = path.read_bytes()
        assert data.count(str(other).encode()) == 1
        path.write_bytes(data.replace(str(other).encode(), str(produced).encode()))

    try:
        running = service.start(active.profile_id)
        yield scheduler, due, running, archive, retarget
    finally:
        service.cancel.set()
        while service.active():
            wait(service)


@pytest.mark.integration
def test_alias_change_cannot_bypass_a_waiting_writer(alias_queue, monkeypatch):
    scheduler, due, running, archive, retarget = alias_queue
    service = scheduler.transfers
    queue = service.queue
    pending = queue.snapshot
    writer, reader = pending.entries
    schedules = scheduler.store.schedules()
    snapshot = service.remotes.snapshot

    def retarget_after_scan():
        result = snapshot()
        monkeypatch.setattr(service.remotes, "snapshot", snapshot)
        retarget()
        return result

    monkeypatch.setattr(service.remotes, "snapshot", retarget_after_scan)
    assert scheduler.tick(due, include_manual=True) is None
    assert queue.snapshot.entries == pending.entries
    assert queue.snapshot.revision == pending.revision
    assert queue.snapshot.blockers == tuple(
        (entry.entry_id, running.run_id) for entry in pending.entries
    )
    assert scheduler.store.schedules() == schedules and not scheduler.store.history()
    assert not archive.exists() and len(service.history()) == 1
    assert wait(service).state == TransferState.SUCCEEDED
    assert scheduler.tick(due, include_manual=True).profile == writer.profile
    assert scheduler.tick(due, include_manual=True) is None
    written = wait(service)
    assert written.state == TransferState.SUCCEEDED
    queue.finish(written)
    assert scheduler.tick(due, include_manual=True).profile == reader.profile
    done = wait(service)
    scheduler.advance(done)
    queue.finish(done)
    assert done.state == TransferState.SUCCEEDED
    src = Path(running.profile.source.path)
    assert (archive / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert not queue.snapshot.entries
    assert len(scheduler.store.history()) == int(reader.trigger is not None)


@pytest.mark.integration
def test_alias_change_after_claim_stops_launch(alias_queue, monkeypatch):
    scheduler, due, running, archive, retarget = alias_queue
    service = scheduler.transfers
    queue = service.queue
    writer, reader = queue.snapshot.entries
    store, method = (
        (scheduler.store, "claim") if reader.trigger else (queue.store, "save")
    )
    claim = getattr(store, method)

    def retarget_after_claim(*args, **kwargs):
        result = claim(*args, **kwargs)
        monkeypatch.setattr(store, method, claim)
        retarget()
        return result

    monkeypatch.setattr(store, method, retarget_after_claim)
    with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
        scheduler.tick(due, include_manual=True)
    assert not queue.snapshot.active_entries and not scheduler.claims
    assert writer in queue.snapshot.entries
    if reader.trigger:
        (failed,) = scheduler.store.history()
        assert (
            failed.state == OccurrenceState.FAILED
            and failed.issue == Issue.TRANSFER_BUSY
        )
    else:
        blocked = next(
            e for e in queue.snapshot.entries if e.entry_id == reader.entry_id
        )
        assert (
            blocked.state == QueueState.BLOCKED and blocked.issue == Issue.TRANSFER_BUSY
        )
        assert queue.change("release", blocked).entries == (writer, reader)
    assert wait(service).run_id == running.run_id
    assert not service.active() and not archive.exists()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_union_read_blocks_direct_and_queued_readers_of_writeback(
    configs, monkeypatch, mode
):
    _, service, schedule, src, _, config = configured(
        configs, monkeypatch, ConfigSourceMode.EXPLICIT_PATH, mode
    )
    cache = src.parent / "writeback files"
    cache.mkdir()
    remotes = service.remotes
    remotes.begin(
        "combined",
        "union",
        {"upstreams": f'"{cache.as_posix()}:writeback" "{src.as_posix()}:ro"'},
    )
    remote = next(r for r in remotes.list() if r.name == "combined")
    union = replace(
        schedule.profile,
        profile_id=str(uuid4()),
        name="Union",
        source=Endpoint("", remote.remote_id),
        destination=Endpoint(str(src.parent / "union-copy")),
    )
    reader = replace(
        schedule.profile,
        profile_id=str(uuid4()),
        name="Read back",
        source=Endpoint(str(cache)),
        destination=Endpoint(str(src.parent / "read-back")),
    )
    for profile in (union, reader):
        service.save(profile)
    queue = service.queue
    queue.configure(TransferLimits(2))
    pending = queue.add(reader, config.verified_active()).next_entry
    assert not list(cache.iterdir())
    try:
        active = service.start(union.profile_id)
        assert service.can_run_now(schedule.profile)
        assert not service.can_run_now(reader)
        with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
            service.start(reader.profile_id)
        assert queue.dispatch() is None
        assert queue.snapshot.blockers == ((pending.entry_id, active.run_id),)
        assert wait(service).state == TransferState.SUCCEEDED
        payload = (src / "new.txt").read_bytes()
        assert (cache / "new.txt").read_bytes() == payload
        assert queue.dispatch().run_id == pending.entry_id
        result = wait(service)
        queue.finish(result)
        assert result.state == TransferState.SUCCEEDED
        assert (src.parent / "read-back" / "new.txt").read_bytes() == payload
        assert not queue.snapshot.entries
    finally:
        service.cancel.set()
        while service.active():
            wait(service)


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_direct_starts_use_free_slots_without_creating_queue_claims(
    configs, monkeypatch, source, mode
):
    _, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    queue = service.queue
    queue.configure(TransferLimits(2))
    queue.change("pause", enabled=True)
    first = schedule.profile
    second = replace(
        first,
        name="second",
        profile_id=str(uuid4()),
        destination=Endpoint(str(dst.parent / "second")),
    )
    conflict = replace(
        first,
        name="overlap",
        profile_id=str(uuid4()),
        destination=Endpoint(str(dst / "child")),
    )
    for profile in (second, conflict):
        service.save(profile)
    queue.add(conflict, config.verified_active())
    try:
        a = service.start(first.profile_id)
        assert service.can_run_now(second)
        for profile in (first, conflict):
            assert not service.can_run_now(profile)
            with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
                service.start(profile.profile_id)
        with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
            service.preview(second.profile_id)
        queue.configure(TransferLimits(3))
        assert not service.can_run_now(second)
        with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
            service.start(second.profile_id)
        queue.configure(TransferLimits(2))
        b = service.start(second.profile_id)
        assert not service.can_run_now(second)
        assert not queue.dispatch()
        assert not queue.store.load().active_entries
        assert set(service.pool.children) == {a.run_id, b.run_id}
        results = [wait(service), wait(service)]
        assert all(r.state == TransferState.SUCCEEDED for r in results)
        for target in (dst, dst.parent / "second"):
            assert (target / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
        assert len(service.history()) == 2
        restarted = TransferService(config).queue
        assert restarted.snapshot.paused
        assert restarted.snapshot.entries == queue.snapshot.entries
        assert not (dst / "child").exists()
    finally:
        service.cancel.set()
        while service.active():
            wait(service)


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_parallel_cancel_skips_conflict_and_drains_old_budget(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    queue = service.queue
    queue.configure(TransferLimits(2, 262144))
    binding = config.verified_active()
    large = src.parent / "large"
    large.mkdir()
    (large / "data").write_bytes(b"x" * 8_000_000)
    first = replace(
        schedule.profile,
        profile_id=str(uuid4()),
        name="large",
        source=Endpoint(str(large)),
    )
    second = replace(
        schedule.profile,
        profile_id=str(uuid4()),
        name="small",
        destination=Endpoint(str(src.parent / "small")),
        bandwidth=65536,
    )
    for p in (first, second):
        service.save(p)
    queue.add_profiles((first, schedule.profile, second), binding)
    try:
        a = queue.dispatch()
        b = queue.dispatch()
        assert a.profile == first and b.profile == second
        assert queue.snapshot.blockers == (
            (queue.snapshot.entries[-1].entry_id, a.run_id),
        )
        assert not queue.dispatch() and not scheduler.tick(NOW + timedelta(hours=2))
        assert not scheduler.store.history()
        assert len(queue.store.load().active_entries) == 2
        for index, (job, limit) in enumerate(((a, 131072), (b, 65536))):
            process = service.pool.children[job.run_id].process
            args = process.args
            assert args[args.index("--bwlimit") + 1] == f"{limit}B"
            assert job.profile == [first, second][index]
        service.cancel_run_id = a.run_id
        assert service.pool.cancelling(a.run_id)
        queue.configure(TransferLimits(3, 0))
        results = {}
        for _ in range(2):
            done = wait(service)
            queue.finish(done)
            results[done.run_id] = done.state
            if service.active():
                assert not queue.dispatch()
        assert results == {
            a.run_id: TransferState.CANCELLED,
            b.run_id: TransferState.SUCCEEDED,
        }
        assert (
            src.parent / "small" / "new.txt"
        ).read_bytes() == b"scheduled exact payload"
        assert not (dst / "new.txt").exists()
        service.cancel_run_id = a.run_id
        assert (
            queue.dispatch().profile == schedule.profile
            and queue.limits == TransferLimits(3)
        )
        done = wait(service)
        queue.finish(done)
        assert done.state == TransferState.SUCCEEDED
        assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
    finally:
        service.cancel.set()
        while service.active():
            wait(service)


@pytest.mark.integration
def test_two_live_schedule_claims_finish_independently(configs, monkeypatch):
    scheduler, service, schedule, src, dst, _ = configured(
        configs,
        monkeypatch,
        ConfigSourceMode.EXPLICIT_PATH,
        ConfigProtectionMode.PLAINTEXT,
    )
    other = replace(
        schedule.profile,
        profile_id=str(uuid4()),
        destination=Endpoint(str(src.parent / "other")),
        name="other",
    )
    service.save(other)
    scheduler.save(replace(schedule, profile=other), NOW)
    service.queue.configure(TransferLimits(2))
    due = NOW + timedelta(hours=2)
    try:
        jobs = [scheduler.tick(due), scheduler.tick(due)]
        assert scheduler.tick(due) is None
        assert len(scheduler.claims) == 2
        for count in (1, 0):
            done = wait(service)
            scheduler.advance(done)
            assert (
                len(scheduler.claims)
                == len(service.queue.snapshot.active_entries)
                == count
            )
        history = scheduler.store.history()
        assert {o.run_id for o in history} == {j.run_id for j in jobs}
        assert all(o.state == OccurrenceState.SUCCEEDED for o in history)
        assert (dst / "new.txt").read_bytes() == (
            src.parent / "other" / "new.txt"
        ).read_bytes()
    finally:
        service.cancel.set()
        while service.active():
            wait(service)
