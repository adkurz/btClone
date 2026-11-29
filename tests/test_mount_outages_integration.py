"""Real WebDAV service/auth failures preserve the live mount and retained data."""

import time
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest
from remote_workflow_servers import writable_webdav
from test_crypt_remotes_integration import ready

from btclone.application.mounts import MountService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue
from btclone.domain.mounts import (
    CacheMode,
    MountProfile,
    MountStage,
    MountState,
    UploadRetry,
    VfsSettings,
)
from btclone.ui.mount_guidance import mount_diagnostic_fields


@pytest.mark.integration
def test_delete_during_webdav_upload_keeps_mount_healthy(configs, monkeypatch):
    config, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    backend = root / "webdav"
    backend.mkdir()
    put_started = Event()
    with writable_webdav(backend, put_started=put_started) as options:
        remotes.begin("dav", "webdav", options)
        remote = next(r for r in remotes.list() if r.name == "dav")
        service = MountService(config)
        profile = MountProfile(
            str(uuid4()),
            remote.config_id,
            remote.remote_id,
            "Cancellation fixture",
            vfs=VfsSettings(cache_mode=CacheMode.WRITES, write_back_s=2),
        )
        service.save(profile)
        identity = profile.profile_id
        try:
            assert service.start(identity).ready
            process = service.processes[identity]
            process.client.post(
                process.url + "/core/bwlimit", json={"rate": "64k"}
            ).raise_for_status()
            target = Path(process.target + "\\") / "delete-during-upload.bin"
            target.write_bytes(b"x" * (1024 * 1024))
            assert put_started.wait(20)
            blocked = service.stop(identity, writers_closed=True)
            assert blocked.state == MountState.BLOCKED
            assert blocked.issue == Issue.MOUNT_UPLOAD_ACTIVE and process.alive()
            target.unlink()
            assert not target.exists()
            assert not list(backend.iterdir())
            assert process.call("vfs/queue")["queue"] == []
            result = service.supervisor.inspect(identity)
            assert result.state == MountState.MOUNTED and result.writes.clear
            assert result.attention_issue == Issue.NONE
            assert result.writes.failed == process.call("core/stats")["errors"] > 0
            assert (
                service.stop(identity, writers_closed=True).state == MountState.STOPPED
            )
        finally:
            if service.active():
                service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_streaming_upload_blocks_unmount(configs, monkeypatch, mode, source):
    config, remotes, root = ready(
        configs,
        mode,
        source,
        monkeypatch,
    )
    backend = root / "webdav"
    backend.mkdir()
    with writable_webdav(backend) as options:
        remotes.begin("dav", "webdav", options)
        remote = next(r for r in remotes.list() if r.name == "dav")
        service = MountService(config)
        profile = MountProfile(
            str(uuid4()),
            remote.config_id,
            remote.remote_id,
            "Streaming fixture",
            vfs=VfsSettings(cache_mode=CacheMode.OFF),
        )
        service.save(profile)
        identity = profile.profile_id
        try:
            assert service.start(identity).ready
            process = service.processes[identity]
            path = Path(process.target + "\\") / "stream.bin"
            with path.open("wb", buffering=0) as stream:
                stream.write(b"upload before closing")
                writes = service.inspect(identity).writes
                assert (writes.queued, writes.uploading, writes.active_transfers) == (
                    0,
                    1,
                    1,
                )
                blocked = service.stop(identity, writers_closed=True)
                assert blocked.state == MountState.BLOCKED
                assert blocked.issue == Issue.MOUNT_UPLOAD_ACTIVE
                assert process.alive()
            deadline = time.monotonic() + 10
            while (writes := service.inspect(identity).writes).active_transfers != 0:
                assert time.monotonic() < deadline
                time.sleep(0.05)
            assert writes.uploading == 0
            assert (backend / path.name).read_bytes() == b"upload before closing"
            assert (
                service.stop(identity, writers_closed=True).state == MountState.STOPPED
            )
        finally:
            if service.active():
                service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "failure_status", [401, 503], ids=["credentials_revoked", "service_offline"]
)
def test_live_backend_outage_never_restarts_or_discards_writes(
    configs, monkeypatch, mode, failure_status
):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    backend = root / "webdav"
    backend.mkdir()
    fault = [0]
    with writable_webdav(backend, response_status=lambda: fault[0]) as options:
        remotes.begin("dav", "webdav", options)
        remote = next(r for r in remotes.list() if r.name == "dav")
        service = MountService(config)
        profile = MountProfile(
            str(uuid4()),
            remote.config_id,
            remote.remote_id,
            "Outage fixture",
            target="auto",
            vfs=VfsSettings(cache_mode=CacheMode.FULL, write_back_s=10),
        )
        service.save(profile)
        identity = profile.profile_id
        try:
            assert service.start(identity).ready
            process = service.processes[identity]
            service.supervisor.enable(identity)
            payload = b"Real failed upload preserved through service/auth outage"
            (Path(process.target + "\\") / "pending.bin").write_bytes(payload)
            # Fail only after a real local write exists; otherwise a failed
            # directory lookup prevents creation and exercises no retained upload.
            fault[0] = failure_status
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                result = service.supervisor.inspect(identity)
                if result.writes.retry == UploadRetry.WAITING:
                    break
                time.sleep(0.1)
            assert (
                result.state == MountState.MOUNTED
                and result.writes.retry == UploadRetry.WAITING
                and result.attention_issue == Issue.NONE
            )
            assert result.writes.queued == 1 and result.writes.failed
            assert result.stage == MountStage.UPLOAD
            assert result.rclone_failure.provider_status == failure_status
            assert result.rclone_message
            details = mount_diagnostic_fields(result, str)
            assert result.rclone_message not in details
            assert f"HTTP {failure_status}" in details and "pending.bin" not in details
            assert service.processes[identity] is process and process.alive()
            assert not service.supervisor.pending()
            assert service.store.previous(identity) and process.cache.is_dir()
            assert not (backend / "pending.bin").exists()
            core_errors = process.call("core/stats")["errors"]
            assert core_errors > 0
            fault[0] = 0
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                result = service.supervisor.inspect(identity)
                if result.writes.queued == result.writes.uploading == 0:
                    break
                time.sleep(0.1)
            assert (backend / "pending.bin").read_bytes() == payload
            assert result.writes.failed
            assert result.writes.retry is None
            assert result.rclone_failure.provider_status is None
            assert result.state == MountState.MOUNTED
            assert result.attention_issue == Issue.NONE
            stopped = service.stop(identity, writers_closed=True)
            assert stopped.state == MountState.STOPPED and not stopped.retained
            assert stopped.writes.failed and not process.alive()
            assert service.store.previous(identity) is None
            assert (backend / "pending.bin").read_bytes() == payload
        finally:
            if service.active():
                service.stop(identity, force=True)
