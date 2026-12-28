"""Serial queue execution against real disposable rclone sources."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_crypt_remotes_integration import ready
from test_transfers_integration import wait

from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_queue import QueueState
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
    job = service.queue.add(p, binding).next_entry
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
    first.rename(root / "preserved")
    queue.change("release", blocked)
    assert queue.dispatch().run_id == blocked.entry_id
    queue.finish(wait(service))
    assert not queue.snapshot.entries
    assert (first / "file").read_bytes() == b"test"
