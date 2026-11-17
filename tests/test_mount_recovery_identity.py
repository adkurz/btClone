"""Real retained writes survive manager and external namespace/backend changes."""

import os
import shutil
import time
from pathlib import Path
from uuid import uuid4

import pytest
from rclone_archive import extract_rclone
from test_crypt_remotes_integration import ready, selected

from btclone.application.mount_identity import cache_paths
from btclone.application.mounts import MountService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, State
from btclone.domain.mounts import CacheMode, MountProfile, MountState, VfsSettings
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.paths import prepare_directory


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_retained_cache_survives_rename_and_rejects_false_clean_stop(
    configs, monkeypatch, mode, source
):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    backend, elsewhere = root / "backend", root / "elsewhere"
    backend.mkdir()
    elsewhere.mkdir()
    remotes.begin("disk", "local", {})
    original_target = f"disk:{backend}"
    remotes.begin("link", "alias", {"remote": original_target})
    remote = selected(remotes, "link")
    mounts = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Retained identity",
        "",
        "auto",
        vfs=VfsSettings(cache_mode=CacheMode.WRITES, write_back_s=15),
    )
    mounts.save(profile)
    identity = profile.profile_id
    payload = "Retained writes must reach exactly the original backend."
    try:
        assert mounts.start(identity).ready
        process = mounts.processes[identity]
        paths = cache_paths(process.call("vfs/stats"), process.cache)
        (Path(process.target + "\\") / "pending.txt").write_text(
            payload, encoding="utf-8"
        )
        deadline = time.monotonic() + 5
        while not mounts.inspect(identity).writes.queued:
            assert time.monotonic() < deadline
            time.sleep(0.05)
        mounts.stop(identity, force=True)
        retained = mounts.store.previous(identity)
        data, metadata = (Path(p) / "pending.txt" for p in paths)
        before_data, before_meta = data.read_bytes(), metadata.read_bytes()
        assert before_data.decode("utf-8") == payload
        assert not (backend / "pending.txt").exists()
        # Rclone can rename the wrapper or its base with a cache retained.
        # btClone preserves each profile identity and the actual cached bytes.
        for name in ("disk", "link"):
            initial = selected(remotes, name)
            remotes.basic("rename", initial, "renamed")
            renamed = selected(remotes, "renamed")
            assert renamed.remote_id == initial.remote_id
            remotes.basic("rename", renamed, name)
            assert selected(remotes, name).remote_id == initial.remote_id
            assert mounts.store.previous(identity) == retained
            assert (
                data.read_bytes() == before_data
                and metadata.read_bytes() == before_meta
            )
        assert config.definitions(config.verified_active())["link"]["remote"] == (
            original_target
        )

        # An ordinary start uses the edited definition. A new VFS namespace
        # cannot establish that writes in the retained namespace completed.
        command(
            config.context(config.verified_active()),
            ("config", "update", "link", "remote", f"disk:{elsewhere}"),
            config.cancel,
        )
        assert config.reload().state == ConfigState.READY
        observed = mounts.start(identity)
        assert observed.issue == Issue.MOUNT_IDENTITY and observed.pid
        stopped = mounts.stop(identity, writers_closed=True)
        assert stopped.state == MountState.STOPPED and stopped.retained
        assert not mounts.active() and mounts.store.previous(identity) == retained
        assert data.read_bytes() == before_data and metadata.read_bytes() == before_meta
        assert (
            not (backend / "pending.txt").exists()
            and not (elsewhere / "pending.txt").exists()
        )

        command(
            config.context(config.repository.active()),
            ("config", "update", "link", "remote", original_target),
            config.cancel,
        )
        command(
            config.context(config.repository.active()),
            (
                "config",
                "update",
                "disk",
                "token",
                "refreshed-fixture-token",
                "future_option",
                "changed",
            ),
            config.cancel,
        )
        assert config.reload().state == ConfigState.READY
        assert mounts.start(identity).ready
        resumed = mounts.processes[identity]
        assert cache_paths(resumed.call("vfs/stats"), resumed.cache) == paths
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            status = mounts.inspect(identity)
            if (backend / "pending.txt").exists() and status.writes.clear:
                break
            time.sleep(0.1)
        assert (backend / "pending.txt").read_text(encoding="utf-8") == payload
        assert status.writes.clear and not (elsewhere / "pending.txt").exists()
        assert mounts.stop(identity, writers_closed=True).state == MountState.STOPPED
        assert mounts.store.previous(identity) is None
        with mounts.store.connect() as connection:
            assert not connection.execute("SELECT * FROM run_identity").fetchall()
        assert mounts.profiles() == (profile,)
        assert selected(remotes, "link").remote_id == profile.remote_id
    finally:
        if mounts.active():
            mounts.stop(identity, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("legacy", [False, True], ids=["schema-v2", "schema-v1"])
def test_real_in_place_rclone_update_resumes_retained_writes(
    configs, monkeypatch, reviewed_previous_rclone, mode, legacy
):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    current = config.executable
    artifact, reviewed_rclone = reviewed_previous_rclone
    assert artifact.version == "1.75.1"
    selected = root / "selected-rclone"
    prepare_directory(selected)
    extract_rclone(artifact, reviewed_rclone, selected, config.cancel)
    executable = selected / "rclone.exe"
    old = WindowsDependencies(config.cancel).rclone(str(executable))
    assert old.state == State.READY and old.version == "1.75.1"
    assert current.version != old.version and current.sha256 != old.sha256
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    config.executable = old
    mounts = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Update fixture",
        str(backend),
        "auto",
        vfs=VfsSettings(cache_mode=CacheMode.WRITES, write_back_s=15),
    )
    mounts.save(profile)
    identity = profile.profile_id
    payload = "Retained payload survives a verified in-place rclone update."
    try:
        assert mounts.start(identity).ready
        (Path(mounts.processes[identity].target + "\\") / "pending.txt").write_text(
            payload, encoding="utf-8"
        )
        deadline = time.monotonic() + 5
        while not mounts.inspect(identity).writes.queued:
            assert time.monotonic() < deadline
            time.sleep(0.05)
        mounts.stop(identity, force=True)
        retained = mounts.store.previous(identity)
        assert not (backend / "pending.txt").exists()
        if legacy:
            with mounts.store.connect() as connection:
                connection.execute("DROP TABLE run_identity")
                connection.execute("PRAGMA user_version=1")
        else:
            with mounts.store.connect() as connection:
                connection.execute(
                    "UPDATE run_identity SET fingerprint='obsolete-previous-build'"
                )
        # Replace only our disposable executable, at the exact same path.
        assert executable.parent == root / "selected-rclone"
        replacement = executable.with_name("replacement.exe")
        shutil.copyfile(current.path, replacement)
        deadline = time.monotonic() + 5
        while True:
            try:
                os.replace(replacement, executable)
                break
            except PermissionError as exc:
                # Windows can retain the previous executable's image mapping
                # briefly after its process has exited.
                if exc.winerror not in {5, 32} or time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)
        updated = WindowsDependencies(config.cancel).rclone(str(executable))
        assert updated.state == State.READY and updated.sha256 == current.sha256
        assert updated.path == old.path and updated.version == current.version
        config.executable = updated
        mounts = MountService(config)
        assert mounts.store.previous(identity) == retained
        if legacy:
            assert mounts.store.recorded_cache_paths(identity) is None
        assert config.reload().state == ConfigState.READY
        assert mounts.start(identity).ready
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            status = mounts.inspect(identity)
            if (backend / "pending.txt").exists() and status.writes.clear:
                break
            time.sleep(0.1)
        assert (backend / "pending.txt").read_text(encoding="utf-8") == payload
        assert status.writes.clear
        assert mounts.stop(identity, writers_closed=True).state == MountState.STOPPED
        assert mounts.store.previous(identity) is None
    finally:
        if mounts.active():
            mounts.stop(identity, force=True)
