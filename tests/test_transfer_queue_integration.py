"""Serial queue execution against real disposable rclone sources."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready
from test_scheduling import NOW
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import Trigger
from btclone.domain.transfer_queue import QueueResults, QueueState
from btclone.domain.transfers import Endpoint, TransferProfile, TransferState


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_queue_restart_snapshot_and_temporary_copy(configs, source, mode, monkeypatch):
    config, _, root = ready(configs, mode, source, monkeypatch)
    binding = config.verified_active()
    original = Path(binding.path).read_bytes()
    service = TransferService(config)
    src, first, second, other = [
        root / folder for folder in ("queue-in", "one", "two", "edited")
    ]
    src.mkdir()
    (src / "data.txt").write_bytes(b"queue payload")
    p = TransferProfile.new(
        binding.config_id, "saved", Endpoint(str(src)), Endpoint(str(first))
    )
    service.save(p)
    service.preview(p.profile_id)
    saved_preview = wait(service)
    job = service.queue.approve(saved_preview.run_id).next_entry
    assert job.profile == p and not job.temporary and not first.exists()
    assert service.review is None
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.queue.approve(saved_preview.run_id)
    service.save(replace(p, destination=Endpoint(str(other))))
    temp = TransferProfile.new(
        binding.config_id, "temporary", Endpoint(str(src)), Endpoint(str(second))
    )
    service.preview(temp, temporary=True)
    preview = wait(service)
    service.queue.approve(preview.run_id)
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.queue.approve(preview.run_id)
    assert service.review is None
    service.discard_preview()
    service = TransferService(config)
    queue = service.queue
    assert queue.snapshot.paused and queue.dispatch() is None
    queue.change("pause", enabled=False)
    assert queue.dispatch().run_id == job.entry_id
    assert queue.dispatch() is None
    assert len(queue.snapshot.entries) == 2
    result = wait(service)
    queue.finish(result)
    assert result.state == TransferState.SUCCEEDED and not result.temporary
    assert (first / "data.txt").read_bytes() == b"queue payload"
    assert not other.exists() and not second.exists()
    assert queue.dispatch().temporary
    result = wait(service)
    queue.finish(result)
    assert result.state == TransferState.SUCCEEDED and result.temporary
    assert (second / "data.txt").read_bytes() == b"queue payload"
    assert not TransferService(config).queue.snapshot.entries
    assert Path(binding.path).read_bytes() == original


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_only_current_predecessor_supplies_follow_up_data(
    configs, source, mode, monkeypatch
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    incoming, old = src.parent / "incoming", src.parent / "old"
    incoming.mkdir()
    (incoming / "new.txt").write_bytes(b"fresh")
    predecessor = TransferProfile.new(
        schedule.profile.config_id, "First", Endpoint(str(incoming)), Endpoint(str(old))
    )
    service.save(predecessor)
    queue = service.queue
    queue.change("pause", enabled=True)
    job = queue.add(predecessor, config.verified_active()).manual[0]
    current = replace(predecessor, destination=Endpoint(str(src)))
    service.save(current)
    scheduler.save(
        replace(schedule, trigger=Trigger.SUCCESS, after_profile=current.profile_id),
        NOW,
    )
    queue.change("pause", enabled=False)
    try:
        assert queue.dispatch().run_id == job.entry_id
        stale = wait(service)
        queue.finish(stale)
        assert stale.state == TransferState.SUCCEEDED
        assert (old / "new.txt").read_bytes() == b"fresh"
        assert (src / "new.txt").read_bytes() == b"scheduled exact payload"
        assert scheduler.tick(NOW, stale) is None
        assert not scheduler.store.history() and not queue.snapshot.entries
        assert not scheduler.store.schedules()[0].event_run
        assert not (dst / "new.txt").exists()

        queue.add(current, config.verified_active())
        service.save(replace(current, name="Renamed"))
        assert queue.dispatch().profile == current
        fresh = wait(service)
        queue.finish(fresh)
        assert fresh.state == TransferState.SUCCEEDED
        assert scheduler.tick(NOW, fresh)
        completed = wait(service)
        scheduler.advance(completed)
        assert completed.state == TransferState.SUCCEEDED
        assert (dst / "new.txt").read_bytes() == b"fresh"
        (occurrence,) = scheduler.store.history()
        assert occurrence.key == "event:" + fresh.run_id
    finally:
        service.cancel.set()
        while service.active():
            wait(service)


@pytest.mark.integration
def test_changed_local_path_blocks_only_that_job_until_released(configs, monkeypatch):
    config, _, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    binding = config.verified_active()
    service = TransferService(config)
    queue = service.queue
    source = root / "input"
    source.mkdir()
    (source / "file").write_bytes(b"test")
    first, second = root / "first", root / "second"
    for target in (first, second):
        profile = TransferProfile.new(
            binding.config_id, target.name, Endpoint(str(source)), Endpoint(str(target))
        )
        service.save(profile)
        queue.add(profile, binding)
    first.write_bytes(b"preserve")
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        queue.dispatch()
    blocked, waiting = queue.snapshot.entries
    assert blocked.state == QueueState.BLOCKED
    assert queue.snapshot.next_entry == waiting
    assert not service.active() and first.read_bytes() == b"preserve"
    assert service.history()[0].state == TransferState.FAILED
    assert queue.dispatch().run_id == waiting.entry_id
    queue.finish(wait(service))
    assert (second / "file").read_bytes() == b"test"
    assert queue.dispatch() is None
    assert queue.snapshot.results == QueueResults(succeeded=1, failed=1)
    first.rename(root / "preserved")
    queue.change("release", blocked)
    assert queue.dispatch().run_id == blocked.entry_id
    queue.finish(wait(service))
    assert not queue.snapshot.entries
    assert (first / "file").read_bytes() == b"test"
    assert queue.snapshot.results == QueueResults(succeeded=2, failed=1)


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_paused_due_job_restart_and_manual_repeat(configs, source, mode, monkeypatch):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    due = NOW + timedelta(hours=5)
    queue = service.queue
    queue.change("pause", enabled=True)
    assert scheduler.tick(due) is None
    assert len(queue.snapshot.entries) == 1
    assert not queue.store.load().entries
    assert not (dst / "new.txt").exists()
    assert not scheduler.store.history()

    service = TransferService(config)
    scheduler = Scheduler(service)
    queue = service.queue
    assert scheduler.tick(due) is None
    assert queue.snapshot.entries[0].trigger == schedule.trigger
    queue.change("pause", enabled=False)
    started = scheduler.tick(due)
    assert queue.snapshot.running.entry_id == started.run_id
    assert queue.dispatch() is None
    completed = wait(service)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == b"scheduled exact payload"
    assert not queue.snapshot.entries
    assert scheduler.tick(due) is None

    (src / "new.txt").write_bytes(b"fresh payload")
    repeated = queue.repeat(completed, config.verified_active()).next_entry
    assert repeated.entry_id != started.run_id and not repeated.trigger
    assert queue.dispatch().run_id == repeated.entry_id
    queue.finish(wait(service))
    assert (dst / "new.txt").read_bytes() == b"fresh payload"
    assert len(scheduler.store.history()) == 1
    assert not queue.snapshot.entries
