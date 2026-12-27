"""Real owned-process crashes, retained payloads and live protection coordination."""

import time
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import win32con
import win32file
from test_crypt_remotes_integration import ready

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.login_mounts import LoginMounts
from btclone.application.mount_maintenance import change_configuration
from btclone.application.mounts import MountService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import CacheMode, MountProfile, MountState, VfsSettings
from btclone.infrastructure.credentials import backend as credential_backend
from btclone.infrastructure.mount_cache import cache_open_files
from btclone.infrastructure.mount_targets import target_free


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_delete_during_upload_keeps_mount_healthy(configs, monkeypatch, mode):
    _, service, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, delay=2
    )
    identity = profile.profile_id
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        service.supervisor.enable(identity)
        # Throttle only this disposable rclone so the upload is still running
        # when Windows deletes the file. Production never changes this setting.
        process.client.post(
            process.url + "/core/bwlimit", json={"rate": "64k"}
        ).raise_for_status()
        target = Path(process.target + "\\") / "delete-during-upload.bin"
        target.write_bytes(b"x" * (2 * 1024 * 1024))
        deadline = time.monotonic() + 20
        while True:
            observation = service.inspect(identity)
            progress = observation.writes.progress
            if (
                observation.writes.uploading == 1
                and progress is not None
                and progress.bytes_per_second is not None
                and progress.bytes_per_second > 0
            ):
                break
            assert time.monotonic() < deadline
            time.sleep(0.05)
        target.unlink()
        assert not target.exists()
        assert not list(backend.iterdir())
        assert process.call("vfs/queue")["queue"] == []

        result = service.supervisor.inspect(identity)
        assert result.state == MountState.MOUNTED and result.issue == Issue.NONE
        assert result.automatic and result.writes.clear
        assert result.writes.progress is None
        assert result.attention_issue == Issue.NONE
        assert result.writes.failed == process.call("core/stats")["errors"]
        stopped = service.stop(identity, writers_closed=True)
        assert stopped.state == MountState.STOPPED
        assert stopped.writes.failed == result.writes.failed
        assert not service.active() and service.store.previous(identity) is None
    finally:
        if service.active():
            service.stop(identity, force=True)


def fixture(configs, monkeypatch, mode, source, *, delay=0, folder=False):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    service = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Mount recovery fixture",
        str(backend),
        str(root / "mounted") if folder else "auto",
        vfs=VfsSettings(cache_mode=CacheMode.FULL, write_back_s=delay),
    )
    service.save(profile)
    return config, service, profile, backend


def idle(service, identity, *, uploaded: Path | None = None):
    """Wait for a drained queue and, when supplied, the backend file."""
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        result = service.inspect(identity)
        if result.writes.clear and (uploaded is None or uploaded.is_file()):
            return result
        time.sleep(0.1)
    pytest.fail(f"fixture did not drain: {result}")


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_live_upload_progress_survives_vfs_stats_timeout(configs, monkeypatch, mode):
    _, service, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, delay=1
    )
    identity = profile.profile_id
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        service.supervisor.enable(identity)
        client = process.client
        assert client is not None
        endpoint = process.url
        client.post(
            endpoint + "/core/bwlimit", json={"rate": "128k"}
        ).raise_for_status()
        name = "upload-during-vfs-timeout.bin"
        payload = b"partial accounting" * 64_000
        (Path(process.target + "\\") / name).write_bytes(payload)
        stream = client.stream

        def vfs_timeout(method, url, **kwargs):
            if url == endpoint + "/vfs/stats":
                raise httpx.ReadTimeout("Injected VFS stats timeout")
            return stream(method, url, **kwargs)

        with monkeypatch.context() as fault:
            fault.setattr(client, "stream", vfs_timeout)
            deadline = time.monotonic() + 20
            samples = []
            while len(samples) < 2:
                result = service.supervisor.inspect(identity)
                assert result.state == MountState.DEGRADED and result.issue == Issue.RC
                assert result.rc and not result.ready and result.automatic
                assert result.retry_attempts == 0 and result.retry_at == 0
                assert result.writes.queued is None and result.writes.uploading is None
                progress = result.writes.progress
                assert progress is not None and progress.percent is None
                done, rate = progress.bytes_done, progress.bytes_per_second
                if done and rate and (not samples or done > samples[-1]):
                    assert result.writes.has_active_upload
                    samples.append(done)
                assert time.monotonic() < deadline
                time.sleep(0.05)
            blocked = service.stop(identity, writers_closed=True)
            assert blocked.state == MountState.BLOCKED
            assert blocked.issue == Issue.MOUNT_UPLOAD_ACTIVE and process.alive()
            assert blocked.writes.has_active_upload

        settled = idle(service, identity, uploaded=backend / name)
        assert settled.state == MountState.MOUNTED
        assert not settled.writes.has_active_upload
        assert (backend / name).read_bytes() == payload
        assert service.stop(identity, writers_closed=True).state == MountState.STOPPED
    finally:
        if service.active():
            service.stop(identity, force=True)


def wait_for_queued_files(process, names):
    """Wait for delayed WinFsp closes without advancing btClone's idle baseline."""
    deadline = time.monotonic() + 5
    while True:
        queue = process.call("vfs/queue")["queue"]
        if len(queue) >= len(names):
            assert sorted(item["name"] for item in queue) == sorted(names)
            return {item["name"]: item["id"] for item in queue}
        assert time.monotonic() < deadline, queue
        time.sleep(0.05)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_upload_progress_counts_finished_files_and_resets(configs, monkeypatch, mode):
    _, service, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, delay=600
    )
    identity = profile.profile_id
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        mounted = Path(process.target + "\\")
        sizes = {
            f"{i}.bin": size for i, size in enumerate((4000, 1000, 1000, 1000, 1000))
        }
        for name, size in sizes.items():
            (mounted / name).write_bytes(b"x" * size)

        items = wait_for_queued_files(process, sizes.keys())
        progress = service.inspect(identity).writes.progress
        assert progress is not None
        assert (progress.files, progress.percent) == (5, 0)
        assert progress.bytes_per_second == 0

        for name, size in sizes.items():
            process.client.post(
                process.url + "/vfs/queue-set-expiry",
                json={"id": items[name], "expiry": -1},
            ).raise_for_status()
            deadline = time.monotonic() + 10
            while any(
                entry["name"] == name for entry in process.call("vfs/queue")["queue"]
            ):
                assert time.monotonic() < deadline
                time.sleep(0.05)
            assert (backend / name).stat().st_size == size
            if name == "0.bin":
                progress = service.inspect(identity).writes.progress
                assert progress is not None
                assert (progress.files, progress.percent) == (5, 50)
                assert progress.bytes_per_second == 0

        assert idle(service, identity).writes.progress is None
        (mounted / "next.bin").write_bytes(b"next upload")
        wait_for_queued_files(process, ("next.bin",))
        progress = service.inspect(identity).writes.progress
        assert progress is not None
        assert (progress.files, progress.percent) == (1, 0)
    finally:
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_upload_completed_during_idle_stats_is_excluded_from_next_period(
    configs, monkeypatch, mode
):
    _, service, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, delay=600
    )
    identity = profile.profile_id
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        mounted = Path(process.target + "\\")
        call = process.call
        core_reads = 0

        def finish_during_idle_read(route, values=None):
            nonlocal core_reads
            if route == "core/stats":
                core_reads += 1
                if core_reads == 2:
                    payload = b"upload completed during the idle read"
                    (mounted / "finished.bin").write_bytes(payload)
                    deadline = time.monotonic() + 10
                    while not (queue := call("vfs/queue")["queue"]):
                        assert time.monotonic() < deadline
                        time.sleep(0.05)
                    process.client.post(
                        process.url + "/vfs/queue-set-expiry",
                        json={"id": queue[0]["id"], "expiry": -1},
                    ).raise_for_status()
                    while call("vfs/queue")["queue"]:
                        assert time.monotonic() < deadline
                        time.sleep(0.05)
                    assert (backend / "finished.bin").read_bytes() == payload
            return call(route, values)

        with monkeypatch.context() as sample:
            sample.setattr(process, "call", finish_during_idle_read)
            assert service.inspect(identity).writes.progress is None
        assert core_reads == 2
        assert call("core/stats")["transfers"] == 1

        (mounted / "next.bin").write_bytes(b"pending upload")
        wait_for_queued_files(process, ("next.bin",))
        progress = service.inspect(identity).writes.progress
        assert progress is not None
        assert (progress.files, progress.percent) == (1, 0)
    finally:
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_delete_cache_allows_fresh_mount_after_queued_writes(
    configs, monkeypatch, mode, source
):
    config, service, profile, backend = fixture(
        configs, monkeypatch, mode, source, delay=60
    )
    identity = profile.profile_id
    (backend / "existing.txt").write_bytes(b"keep")
    try:
        assert service.start(identity).ready
        service.supervisor.enable(identity)
        process = service.processes[identity]
        (Path(process.target + "\\") / "queued.txt").write_bytes(b"unsent")
        deadline = time.monotonic() + 5
        while service.inspect(identity).writes.queued != 1:
            assert time.monotonic() < deadline
            time.sleep(0.05)
        stopped = service.stop(identity, writers_closed=True)
        assert stopped.state == MountState.STOPPED and stopped.retained
        assert process.cache.exists()

        service.clear_cache(identity)

        assert not process.cache.exists()
        assert service.profile(identity).automatic_recovery
        assert service.store.previous(identity) is None
        service = MountService(config)
        assert service.supervisor.inspect(identity).state == MountState.STOPPED
        assert service.start(identity).ready
        mounted = Path(service.processes[identity].target + "\\")
        assert (mounted / "existing.txt").read_bytes() == b"keep"
        assert not (mounted / "queued.txt").exists()
        assert not (backend / "queued.txt").exists()
        assert idle(service, identity).writes.queued == 0
        assert service.stop(identity, writers_closed=True).state == MountState.STOPPED
    finally:
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize(
    "via_login,close_route",
    [
        pytest.param(False, "vfs/stats", id="manual-close-after-first-sample"),
        pytest.param(False, "core/quit", id="manual-close-after-final-sample"),
        pytest.param(True, None, id="login-already-queued"),
    ],
)
def test_unmount_retains_upload_for_next_mount(
    configs, monkeypatch, mode, via_login, close_route
):
    config, service, profile, backend = fixture(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, delay=8
    )
    service.save(replace(profile, automount=via_login))
    identity = profile.profile_id
    rebuilt = None
    payload = b"Retained after normal unmount\x00\xff"
    destination = backend / "pending.bin"
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        retained = service.store.previous(identity)
        assert retained is not None
        call = process.call

        def wait_until_queued():
            deadline = time.monotonic() + 5
            while call("vfs/stats")["diskCache"]["uploadsQueued"] != 1:
                assert time.monotonic() < deadline
                time.sleep(0.05)

        mounted = Path(process.target + "\\") / destination.name
        with mounted.open("wb", buffering=0) as writer, monkeypatch.context() as patch:
            writer.write(payload)

            def close_during_stop(route, values=None):
                if close_route == route == "core/quit":
                    # The last live sample is already complete at this point.
                    writer.close()
                    wait_until_queued()
                result = call(route, values)
                if close_route == route == "vfs/stats" and not writer.closed:
                    assert result["diskCache"]["uploadsQueued"] == 0
                    writer.close()
                    wait_until_queued()
                return result

            if close_route is not None:
                patch.setattr(process, "call", close_during_stop)
            else:
                writer.close()
                wait_until_queued()
            stopped = service.stop(identity, writers_closed=True)
        assert stopped.state == MountState.STOPPED and stopped.retained
        assert stopped.writes.queued == (0 if close_route == "core/quit" else 1)
        assert not destination.exists()
        assert not service.active()

        rebuilt = MountService(config)
        assert rebuilt.inspect(identity).retained
        assert rebuilt.store.previous(identity) == retained
        if via_login:
            assert LoginMounts(rebuilt).run().observations[0].ready
        else:
            assert rebuilt.start(identity).ready
        idle(rebuilt, identity, uploaded=destination)
        assert destination.read_bytes() == payload
        assert not rebuilt.stop(identity, writers_closed=True).retained
        assert rebuilt.store.previous(identity) is None
    finally:
        if rebuilt is not None and rebuilt.active():
            rebuilt.stop(identity, force=True)
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
def test_large_vfs_upload_queue_keeps_status_and_retains_run(configs, monkeypatch):
    _, service, profile, backend = fixture(
        configs,
        monkeypatch,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        delay=600,
    )
    identity = profile.profile_id
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        mounted = Path(process.target + "\\")
        queued = 4097
        # Long names also put the real per-file RC response over the byte budget.
        for index in range(queued):
            (mounted / ("x" * 200 + f"-{index:04d}.bin")).write_bytes(b"pending")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            observed = service.inspect(identity)
            if observed.writes.queued == queued:
                break
            time.sleep(0.1)
        assert observed.ready and observed.state == MountState.MOUNTED
        assert observed.writes.queued == queued
        with pytest.raises(OperationError) as error:
            process.call("vfs/queue")
        assert error.value.issue == Issue.OUTPUT_LIMIT

        stopped = service.stop(identity, writers_closed=True)
        assert stopped.state == MountState.STOPPED and stopped.retained
        assert stopped.writes.queued == queued and not process.alive()
        assert service.store.previous(identity)
        assert not any(backend.iterdir())
    finally:
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
def test_large_cache_can_resume_without_an_exhaustive_scan(configs, monkeypatch):
    _, service, profile, _ = fixture(
        configs,
        monkeypatch,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
    )
    identity = profile.profile_id
    try:
        assert service.start(identity).ready
        process = service.processes[identity]
        cache = process.cache
        retained = service.store.previous(identity)
        assert retained is not None
        padding = cache / "large-tree"
        padding.mkdir()
        for number in range(8193):
            (padding / f"{number:05d}.bin").touch()
        sentinel = padding / "08192.bin"
        sentinel.write_bytes(b"preserved cache contents")
        assert service.inspect(identity).writes.cache_open is None

        handle = win32file.CreateFile(
            str(sentinel), win32con.GENERIC_READ, 3, None, 3, 0, None
        )
        try:
            assert service.stop(identity, force=True).state == MountState.STOPPED
            deadline = time.monotonic() + 10
            while True:
                try:
                    target_free(retained[0])
                    break
                except OperationError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.1)
            resumed = service.start(identity)
            assert resumed.ready
            assert service.processes[identity].cache == cache
        finally:
            handle.Close()

        with monkeypatch.context() as patch:
            patch.setattr(
                "btclone.application.mounts.cache_open_files",
                lambda *args, **kwargs: pytest.fail("Unmount scanned the cache"),
            )
            stopped = service.stop(identity, writers_closed=True)
        assert stopped.state == MountState.STOPPED and not stopped.retained, stopped
        assert service.store.previous(identity) is None
        assert sentinel.read_bytes() == b"preserved cache contents"
    finally:
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_owned_crash_automatic_recovery_uploads_exact_payload(
    configs, monkeypatch, mode, source
):
    config, service, profile, backend = fixture(
        configs, monkeypatch, mode, source, delay=10
    )
    identity = profile.profile_id
    rebuilt = None
    try:
        service.supervisor.enable(identity)
        assert service.profiles()[0].automatic_recovery and not service.active()
        assert not service.supervisor.pending()
        assert service.start(identity).ready
        process = service.processes[identity]
        assert service.supervisor.pending()
        payload = b"Retained write - exact content\x00\xff"
        (Path(process.target + "\\") / "pending.bin").write_bytes(payload)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if service.inspect(identity).writes.queued == 1:
                break
            time.sleep(0.1)
        assert service.inspect(identity).writes.queued == 1
        retained = service.store.previous(identity)
        process.process.kill()  # The fixture's owned Popen handle, never a PID lookup.
        process.process.wait(timeout=5)
        result = service.supervisor.inspect(identity)
        assert result.state == MountState.RECOVERING and result.retained
        assert not (backend / "pending.bin").exists()
        deadline = time.monotonic() + 10
        while True:
            try:
                target_free(retained[0])
                if cache_open_files(Path(retained[1])) is not False:
                    raise OperationError(result.issue)
                break
            except OperationError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        # Deterministic policy tests prove clock/jitter bounds. Here advance only
        # this fixture's deadline to exercise its real production relaunch.
        service.supervisor.monotonic_due[identity] = 0
        resumed = service.supervisor.inspect(identity)
        assert resumed.ready and resumed.retry_attempts == 1
        assert service.store.previous(identity) == retained
        idle(service, identity, uploaded=backend / "pending.bin")
        assert (backend / "pending.bin").read_bytes() == payload
        assert service.stop(identity, writers_closed=True).state == MountState.STOPPED
        assert service.store.previous(identity) is None
        assert service.supervisor.store.read(identity).attempts == 1
        assert not service.supervisor.store.read(identity).desired
        # A clean new manager keeps the preference without starting a mount.
        rebuilt = MountService(config)
        assert rebuilt.profiles()[0].automatic_recovery
        assert not rebuilt.supervisor.inspect(identity).automatic
        assert not rebuilt.active() and not rebuilt.supervisor.pending()
        assert rebuilt.supervisor.retry(identity, recover=False).automatic
        idle(rebuilt, identity)
        assert rebuilt.supervisor.store.read(identity).attempts == 0
        assert rebuilt.stop(identity, writers_closed=True).state == MountState.STOPPED
    finally:
        if rebuilt is not None and rebuilt.active():
            rebuilt.stop(identity, force=True)
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_manual_retry_after_manager_restart_replays_retained_cache(
    configs, monkeypatch, mode, source
):
    config, service, profile, backend = fixture(
        configs, monkeypatch, mode, source, delay=10
    )
    identity = profile.profile_id
    rebuilt = None
    try:
        service.supervisor.enable(identity)
        assert service.start(identity).ready
        process = service.processes[identity]
        payload = b"Exact retained writes after manager restart\x00\xff"
        (Path(process.target + "\\") / "review.bin").write_bytes(payload)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if service.inspect(identity).writes.queued == 1:
                break
            time.sleep(0.1)
        assert service.inspect(identity).writes.queued == 1
        retained = service.store.previous(identity)
        process.process.kill()
        process.process.wait(timeout=5)
        service.inspect(identity)
        rebuilt = MountService(config)
        for _ in range(3):
            observation = rebuilt.supervisor.inspect(identity)
            assert observation.state == MountState.NEEDS_ACTION
            assert observation.retained and not observation.automatic
            assert not rebuilt.active() and not rebuilt.supervisor.pending()
            assert not (backend / "review.bin").exists()
        rebuilt.supervisor.enable(identity)
        assert not rebuilt.supervisor.pending() and not rebuilt.active()
        deadline = time.monotonic() + 10
        while True:
            try:
                target_free(retained[0])
                if cache_open_files(Path(retained[1])) is not False:
                    raise OperationError(observation.issue)
                break
            except OperationError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        result = rebuilt.supervisor.retry(identity)
        assert result.ready and result.automatic
        assert rebuilt.store.previous(identity) == retained
        idle(rebuilt, identity, uploaded=backend / "review.bin")
        assert (backend / "review.bin").read_bytes() == payload
        assert rebuilt.stop(identity, writers_closed=True).state == MountState.STOPPED
        assert rebuilt.profiles()[0].automatic_recovery
    finally:
        if rebuilt is not None and rebuilt.active():
            rebuilt.stop(identity, force=True)
        if service.active():
            service.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_protection_change_blocks_open_writes_then_rebuilds_launch(
    configs, monkeypatch, mode, source
):
    config, service, profile, backend = fixture(configs, monkeypatch, mode, source)
    identity = profile.profile_id
    target_mode = (
        ConfigProtectionMode.ENCRYPTED
        if mode == ConfigProtectionMode.PLAINTEXT
        else ConfigProtectionMode.PLAINTEXT
    )
    transactions = ConfigTransactions(config)
    changes = []

    def change():
        changes.append(True)
        # Creating encryption is the explicit boundary where keyring becomes
        # required. The preceding plaintext mount retains its fail-on-access guard.
        if target_mode == ConfigProtectionMode.ENCRYPTED:
            monkeypatch.setattr(
                "btclone.infrastructure.credentials.backend", credential_backend
            )
        return transactions.change_protection(
            target_mode,
            "New isolated test password!"
            if target_mode == ConfigProtectionMode.ENCRYPTED
            else None,
        )

    try:
        assert service.start(identity).ready
        before = Path(config.repository.active().path).read_bytes()
        service.supervisor.enable(identity)
        with (Path(service.processes[identity].target + "\\") / "open.txt").open(
            "wb"
        ) as stream:
            stream.write(b"Retain open write across blocked protection change")
            stream.flush()
            with pytest.raises(OperationError, match="mount_writes"):
                change_configuration(service, change, restart=True, quiesce=True)
            assert service.active() and not changes
            assert Path(config.repository.active().path).read_bytes() == before
            assert not service.supervisor.pending()
        idle(service, identity, uploaded=backend / "open.txt")
        view, results = change_configuration(
            service, change, restart=True, quiesce=True
        )
        assert view.state == ConfigState.READY
        assert len(results) == 1 and results[0].ready
        assert service.supervisor.pending()
        process = service.processes[identity]
        assert process.context.binding.observation.protection == target_mode
        assert ("--password-command" in process.process.args) == (
            target_mode == ConfigProtectionMode.ENCRYPTED
        )
        if target_mode == ConfigProtectionMode.PLAINTEXT:
            assert process.context.binding.credential is None
            monkeypatch.setattr(
                config.secrets,
                "retrieve",
                lambda ref: pytest.fail("plaintext recovery accessed keyring"),
            )
        assert (Path(process.target + "\\") / "open.txt").read_bytes() == (
            backend / "open.txt"
        ).read_bytes()
        idle(service, identity)
        assert service.stop(identity, writers_closed=True).state == MountState.STOPPED
        assert not service.supervisor.pending()
    finally:
        if service.active():
            service.stop(identity, force=True)
