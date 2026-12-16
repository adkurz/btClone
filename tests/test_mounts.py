"""Disposable real WinFsp mounts and strict profile/write-status boundaries."""

import time
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import win32api
import win32file
from remote_workflow_servers import writable_webdav
from test_crypt_remotes_integration import external_remote_change, ready, selected

from btclone.application.config_transactions import ConfigTransactions
from btclone.application.mounts import MountService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import (
    PRESETS,
    CacheMode,
    MountMode,
    MountProfile,
    MountStage,
    MountState,
    VfsSettings,
    WriteStatus,
)
from btclone.infrastructure.mount_process import write_status
from btclone.infrastructure.mount_targets import folder_mounts_blocked


def test_write_status_counts_large_backlogs_and_active_transfers():
    stats = {
        "diskCache": {"uploadsQueued": 5000, "uploadsInProgress": 2, "erroredFiles": 3}
    }
    core = {"errors": 4, "transferring": [{}] * 4097}
    assert write_status(stats, core, True) == WriteStatus(5000, 2, 4, 4097)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_real_directory_mount_round_trip(configs, monkeypatch, mode, source):
    if folder_mounts_blocked():
        pytest.skip("Windows RedirectionGuard blocks folder mounts")
    _check_mount_round_trip(
        configs, monkeypatch, mode, source, MountMode.FIXED, folder=True
    )


UNRESTRICTED_DRIVE_ROUND_TRIPS = (
    (MountMode.FIXED, ConfigSourceMode.RCLONE_DEFAULT, ConfigProtectionMode.PLAINTEXT),
    (MountMode.NETWORK, ConfigSourceMode.EXPLICIT_PATH, ConfigProtectionMode.ENCRYPTED),
)


@pytest.mark.integration
@pytest.mark.parametrize("mount_mode,source,mode", UNRESTRICTED_DRIVE_ROUND_TRIPS)
def test_real_automatic_drive_round_trip(
    configs, monkeypatch, mode, source, mount_mode
):
    _check_mount_round_trip(
        configs, monkeypatch, mode, source, mount_mode, folder=False
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "mount_mode,source,mode",
    [
        (mount_mode, source, mode)
        for mount_mode in (MountMode.FIXED, MountMode.NETWORK)
        for source in ConfigSourceMode
        for mode in ConfigProtectionMode
        if (mount_mode, source, mode) not in UNRESTRICTED_DRIVE_ROUND_TRIPS
    ],
)
def test_real_pooled_automatic_drive_round_trip(
    configs, monkeypatch, mode, source, mount_mode
):
    _check_mount_round_trip(
        configs, monkeypatch, mode, source, mount_mode, folder=False
    )


def _check_mount_round_trip(configs, monkeypatch, mode, source, mount_mode, *, folder):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    (backend / "initial.txt").write_text("from backend")
    mounts = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "München:Archiv, " + "📁" * 12,
        str(backend),
        str(root / "mounted") if folder else "auto",
        mount_mode,
        vfs=VfsSettings(cache_mode=CacheMode.WRITES, write_back_s=1),
    )
    mounts.save(profile)
    source_bytes = Path(config.repository.active().path).read_bytes()
    try:
        result = mounts.start(profile.profile_id)
        assert result.ready, result
        process = mounts.processes[profile.profile_id]
        with httpx.Client(trust_env=False) as unauthenticated:
            for route in ("config/dump", "vfs/stats", "vfs/queue", "core/quit"):
                assert (
                    unauthenticated.post(process.url + "/" + route, json={}).status_code
                    == 401
                )
        assert "--rc-no-auth" not in process.process.args
        assert process.password not in process.process.args
        assert ("--password-command" in process.process.args) == (
            mode == ConfigProtectionMode.ENCRYPTED
        )
        target = Path(
            result.target + "\\" if len(result.target) == 2 else result.target
        )
        label = "München Archiv, " + "📁" * 3
        if mount_mode == MountMode.NETWORK:
            assert (
                win32file.QueryDosDevice(result.target)
                .rstrip("\0")
                .endswith("\\" + label)
            )
        else:
            volume_root = result.target.rstrip("\\") + "\\"
            assert win32api.GetVolumeInformation(volume_root)[0] == label
        assert (target / "initial.txt").read_text() == "from backend"
        (target / "written.txt").write_text("actual mount write")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            status = mounts.inspect(profile.profile_id)
            if (backend / "written.txt").exists() and status.writes.clear:
                break
            time.sleep(0.2)
        assert (backend / "written.txt").read_text() == "actual mount write"
        assert status.writes.clear, status
        assert (
            mounts.processes[profile.profile_id].context.binding.path
            == config.repository.active().path
        )
        with pytest.raises(OperationError, match="mount_busy"):
            config.require_quiescent()
        refreshed = mounts.refresh(profile.profile_id)
        assert refreshed.ready
        stopped = mounts.stop(profile.profile_id, writers_closed=True)
        assert stopped.state == MountState.STOPPED, stopped
        assert not mounts.active()
        assert mounts.store.uncertain() == ()
        assert Path(config.repository.active().path).read_bytes() == source_bytes
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("crypt", [False, True])
def test_webdav_and_crypt_mount_content(configs, monkeypatch, mode, crypt):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    backend = root / "backend"
    backend.mkdir()
    with writable_webdav(backend) as options:
        remotes.begin("dav", "webdav", options)
        if crypt:
            remotes.begin(
                "vault",
                "crypt",
                {
                    "remote": "dav:",
                    "password": "Disposable-crypt-key!",
                    "password2": "Separate-salt!",
                },
            )
        remote = next(
            r for r in remotes.list() if r.name == ("vault" if crypt else "dav")
        )
        mounts = MountService(config)
        profile = MountProfile(
            str(uuid4()),
            remote.config_id,
            remote.remote_id,
            "WebDAV fixture",
            target="auto",
            vfs=VfsSettings(cache_mode=CacheMode.FULL, write_back_s=0),
        )
        mounts.save(profile)
        try:
            observation = mounts.start(profile.profile_id)
            assert observation.ready and observation.rc
            assert observation.polling is not True
            refreshed = mounts.refresh(profile.profile_id)
            assert refreshed.ready and refreshed.rc
            mounted = Path(observation.target + "\\")
            (mounted / "written.txt").write_text("real WebDAV content")
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                if mounts.inspect(profile.profile_id).writes.clear and any(
                    backend.iterdir()
                ):
                    break
                time.sleep(0.2)
            assert (mounted / "written.txt").read_text() == "real WebDAV content"
            content = [p.read_bytes() for p in backend.rglob("*") if p.is_file()]
            assert content
            assert (
                any(b"real WebDAV content" in value for value in content) is not crypt
            )
            # The verification read is another real file use. Wait for its
            # native cache handle to close as well as for write-back to finish.
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                stopped_read = mounts.inspect(profile.profile_id)
                if stopped_read.writes.clear:
                    break
                time.sleep(0.1)
            assert stopped_read.writes.clear, stopped_read
            assert (
                mounts.stop(profile.profile_id, writers_closed=True).state
                == MountState.STOPPED
            )
        finally:
            if mounts.active():
                mounts.stop(profile.profile_id, force=True)


@pytest.mark.integration
@pytest.mark.parametrize(
    "source,mode,mount_mode",
    [
        (
            ConfigSourceMode.RCLONE_DEFAULT,
            ConfigProtectionMode.PLAINTEXT,
            MountMode.FIXED,
        ),
        (
            ConfigSourceMode.RCLONE_DEFAULT,
            ConfigProtectionMode.ENCRYPTED,
            MountMode.NETWORK,
        ),
        (
            ConfigSourceMode.EXPLICIT_PATH,
            ConfigProtectionMode.PLAINTEXT,
            MountMode.NETWORK,
        ),
        (
            ConfigSourceMode.EXPLICIT_PATH,
            ConfigProtectionMode.ENCRYPTED,
            MountMode.FIXED,
        ),
        (
            ConfigSourceMode.MANAGED_PRIVATE,
            ConfigProtectionMode.PLAINTEXT,
            MountMode.FIXED,
        ),
        (
            ConfigSourceMode.MANAGED_PRIVATE,
            ConfigProtectionMode.ENCRYPTED,
            MountMode.NETWORK,
        ),
    ],
)
def test_independent_mounts_pending_stop_and_retained_removal(
    configs, monkeypatch, mount_mode, mode, source
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    (backend / "existing.txt").write_text("keep this file")
    cache_root = root / "custom-cache"
    mounts = MountService(config)
    profiles = [
        MountProfile(
            str(uuid4()),
            remote.config_id,
            remote.remote_id,
            "Shared profile name",
            str(backend),
            "auto",
            mount_mode,
            cache_root=str(cache_root),
            vfs=VfsSettings(
                cache_mode=CacheMode.WRITES, write_back_s=60 if i == 0 else 0
            ),
        )
        for i in range(2)
    ]
    for profile in profiles:
        mounts.save(profile)
    try:
        for profile in profiles:
            assert mounts.start(profile.profile_id).ready
        assert len({p.cache for p in mounts.processes.values()}) == 2
        (
            Path(mounts.processes[profiles[0].profile_id].target + "\\") / "pending.txt"
        ).write_text("retained dirty payload")
        deadline = time.monotonic() + 5
        while mounts.inspect(profiles[0].profile_id).writes.queued != 1:
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert (
            mounts.stop(profiles[1].profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
        assert mounts.inspect(profiles[0].profile_id).ready
        identity = profiles[0].profile_id
        cache = mounts.processes[identity].cache
        target = mounts.processes[identity].target
        cache_paths = mounts.store.recorded_cache_paths(identity)
        assert cache_paths is not None
        payload = Path(cache_paths[0]) / "pending.txt"
        stopped = mounts.stop(identity, writers_closed=True)
        assert stopped.state == MountState.STOPPED and stopped.retained
        assert payload.read_text() == "retained dirty payload"
        with pytest.raises(OperationError, match="mount_busy"):
            mounts.store.delete(identity)
        mounts.force_remove(identity)
        assert mounts.profiles() == (profiles[1],)
        assert not mounts.store.previous(identity)
        with mounts.store.connect() as connection:
            assert (
                connection.execute(
                    "SELECT path FROM cache_locations WHERE path=?", (str(cache),)
                ).fetchone()
                is None
            )
            for table in ("run_identity", "recovery"):
                assert (
                    connection.execute(
                        "SELECT id FROM " + table + " WHERE id=?", (identity,)
                    ).fetchone()
                    is None
                )
        deadline = time.monotonic() + 5
        while (
            target + "\\" in win32api.GetLogicalDriveStrings()
            and time.monotonic() < deadline
        ):
            time.sleep(0.05)
        assert target + "\\" not in win32api.GetLogicalDriveStrings()
        assert not cache.exists()
        assert (backend / "existing.txt").read_text() == "keep this file"
        assert not (backend / "pending.txt").exists()
        mounts.store.delete(profiles[1].profile_id)
        assert not mounts.remote_referenced(remote.config_id, remote.remote_id)
    finally:
        for identity in tuple(mounts.processes):
            mounts.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_independent_remote_changes_and_config_copies_with_live_mount(
    configs, monkeypatch, mode, source
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    remotes.begin("mounted-wrapper", "alias", {"remote": "disk:"})
    remotes.begin("unused", "local", {})
    remotes.begin("unused-wrapper", "alias", {"remote": "unused:child"})
    disk, wrapper = (selected(remotes, name) for name in ("disk", "mounted-wrapper"))
    backend = root / "backend"
    backend.mkdir()
    (backend / "payload.txt").write_bytes(b"independent actions")
    profile = MountProfile(
        str(uuid4()), wrapper.config_id, wrapper.remote_id, "Wrapper", str(backend)
    )
    mounts = MountService(config)
    mounts.save(profile)
    try:
        assert mounts.start(profile.profile_id).ready
        process = mounts.processes[profile.profile_id]
        remotes.begin("disk", "local", {"nounc": "true"}, disk)
        assert remotes.setup is None

        remotes.basic("duplicate", disk, "disk-copy")
        unused = selected(remotes, "unused")
        remotes.begin("unused", "local", {"nounc": "true"}, unused)
        remotes.basic("rename", selected(remotes, "unused"), "renamed")
        assert selected(remotes, "renamed").remote_id == unused.remote_id
        binding = config.verified_active()
        definitions = config.definitions(binding)
        assert definitions["renamed"]["nounc"] == "true"
        assert definitions["unused-wrapper"]["remote"] == "unused:child"
        assert definitions["mounted-wrapper"]["remote"] == "disk:"
        assert (
            definitions["disk"]
            == definitions["disk-copy"]
            == {"type": "local", "nounc": "true"}
        )

        tx = ConfigTransactions(config)
        original = Path(binding.path).read_bytes()
        with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
            tx.change_protection(mode)
        backup = tx.backup()
        assert Path(backup.path).read_bytes() == original
        export = tx.export(root / "export.conf", mode)
        assert export.binding.observation.protection == mode
        assert config.definitions(export.binding) == definitions
        if mode == ConfigProtectionMode.ENCRYPTED:
            backup = tx.register_backup_password(backup, "Disposable-config-unlock!")
            with pytest.raises(OperationError, match=Issue.CONFIG_RECOVERY):
                tx.retire_reference(binding.credential)
            reference = backup.binding.credential
            assert reference != binding.credential
        tx.delete_backup(backup)
        assert not Path(backup.path).exists()
        if mode == ConfigProtectionMode.ENCRYPTED:
            tx.retire_reference(reference)
        assert config.verified_active() == binding
        assert Path(binding.path).read_bytes() == original
        assert mounts.processes[profile.profile_id] is process and process.alive()
        assert (
            Path(process.target + "\\") / "payload.txt"
        ).read_bytes() == b"independent actions"
        assert (
            mounts.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
    finally:
        remotes.abort()
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_remote_removal_leaves_running_mount_after_external_edit(
    configs, monkeypatch, mode
):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("original", "local", {})
    remotes.begin("replacement", "local", {})
    remotes.begin("wrapper", "alias", {"remote": "original:"})
    wrapper = selected(remotes, "wrapper")
    backend = root / "backend"
    backend.mkdir()
    (backend / "payload.txt").write_bytes(b"mount launch evidence")
    profile = MountProfile(
        str(uuid4()), wrapper.config_id, wrapper.remote_id, "Wrapper", str(backend)
    )
    mounts = MountService(config)
    mounts.save(profile)
    try:
        assert mounts.start(profile.profile_id).ready
        process = mounts.processes[profile.profile_id]
        external_remote_change(remotes, "update", "wrapper", {"remote": "replacement:"})
        config.reload()
        original = selected(remotes, "original")
        definitions = config.definitions(config.verified_active())
        assert not remotes.dependents(original)
        assert not mounts.remote_referenced(original.config_id, original.remote_id)
        remotes.basic("delete", original)
        assert process.alive()
        assert (Path(process.target + "\\") / "payload.txt").read_bytes() == (
            b"mount launch evidence"
        )
        assert (
            mounts.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
        assert config.definitions(config.verified_active()) == {
            name: fields
            for name, fields in definitions.items()
            if name != original.name
        }
    finally:
        if mounts.active():
            mounts.stop(profile.profile_id, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("cache_mode", list(CacheMode))
def test_actual_vfs_modes_and_readonly_enforcement(
    configs, monkeypatch, mode, cache_mode
):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    (backend / "visible.txt").write_text("readable")
    mounts = MountService(config)
    max_size_mib, expected_cache_bytes = {
        CacheMode.FULL: (PRESETS["general"].max_size_mib, 10 * 1024**3),
        CacheMode.WRITES: (-1, -1),
    }.get(cache_mode, (32, 32 * 1024**2))
    min_free_mib = -1 if cache_mode == CacheMode.WRITES else 0
    item = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "read-only",
        str(backend),
        "auto",
        vfs=VfsSettings(
            cache_mode=cache_mode,
            read_only=True,
            max_size_mib=max_size_mib,
            min_free_mib=min_free_mib,
            buffer_mib=2,
            read_ahead_mib=1 if cache_mode == CacheMode.FULL else 0,
        ),
    )
    mounts.save(item)
    try:
        assert mounts.start(item.profile_id).ready
        mounted = Path(mounts.processes[item.profile_id].target + "\\")
        assert (mounted / "visible.txt").read_text() == "readable"
        with pytest.raises(OSError):
            (mounted / "forbidden.txt").write_text("must not arrive")
        assert not (backend / "forbidden.txt").exists()
        options = mounts.processes[item.profile_id].call("vfs/stats")["opt"]
        assert options["CacheMode"] == list(CacheMode).index(cache_mode)
        assert options["ReadOnly"] is True
        assert options["CacheMaxSize"] == expected_cache_bytes
        assert options["CacheMinFreeSpace"] == min_free_mib
        deadline = time.monotonic() + 8
        while (
            not mounts.inspect(item.profile_id).writes.clear
            and time.monotonic() < deadline
        ):
            time.sleep(0.1)
        assert (
            mounts.stop(item.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
    finally:
        if mounts.active():
            mounts.stop(item.profile_id, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_failed_mount_start_retains_uncertain_launch(configs, monkeypatch, mode):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    file = root / "not-a-directory.txt"
    file.write_text("must be preserved")
    mounts = MountService(config)
    item = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "failed launch",
        str(file),
        "auto",
    )
    mounts.save(item)
    try:
        observation = mounts.start(item.profile_id)
        assert observation.state == MountState.FAILED and not observation.ready
        assert observation.stage == MountStage.START and observation.exit_code != 0
        assert observation.backend == "local" and observation.rclone_version
        assert not mounts.active() and mounts.store.uncertain() == (item.profile_id,)
        assert file.read_text() == "must be preserved"
    finally:
        if mounts.active():
            mounts.stop(item.profile_id, force=True)
