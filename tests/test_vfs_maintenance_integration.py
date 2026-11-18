"""Real authenticated queue observations and metadata actions on disposable mounts."""

import time
from pathlib import Path
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready

from btclone.application.mounts import MountService
from btclone.application.vfs_diagnostics import diagnostics, forget_directories
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import CacheMode, MountProfile, VfsSettings


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_queue_cache_capability_and_metadata_safety(
    configs, monkeypatch, source, mode
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    backend = root / "vfs-backend"
    backend.mkdir()
    (backend / "original.txt").write_bytes(b"keep existing backend bytes")
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    service = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "VFS diagnostics",
        str(backend),
        "auto",
        vfs=VfsSettings(cache_mode=CacheMode.WRITES, write_back_s=30),
    )
    service.save(profile)
    before = Path(config.repository.active().path).read_bytes()
    try:
        observation = service.start(profile.profile_id)
        assert observation.ready
        target = Path(observation.target + "\\")
        result = diagnostics(service, profile.profile_id)
        assert result.issue == Issue.NONE, result
        assert result.queue == () and result.bytes_used == 0
        assert "vfs/forget" in result.routes and result.features is not None
        (target / "queued ü.txt").write_bytes(b"pending exact payload")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            queued = diagnostics(service, profile.profile_id)
            if queued.queue:
                break
            time.sleep(0.05)
        assert queued.queue and queued.queue[0].name == "queued ü.txt", queued
        assert queued.queue[0].size == len(b"pending exact payload")
        with pytest.raises(OperationError, match="mount_writes"):
            forget_directories(service, profile.profile_id, confirmed=True)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            observed = service.inspect(profile.profile_id)
            if observed.writes.clear:
                break
            time.sleep(0.1)
        assert observed.writes.clear, observed
        assert (backend / "queued ü.txt").read_bytes() == b"pending exact payload"
        assert (
            forget_directories(service, profile.profile_id, confirmed=True).issue
            == Issue.NONE
        )
        assert (target / "original.txt").read_bytes() == b"keep existing backend bytes"
        assert Path(config.repository.active().path).read_bytes() == before
        assert service.stop(profile.profile_id, writers_closed=True).issue == Issue.NONE
    finally:
        if service.active():
            service.stop(profile.profile_id, force=True)
