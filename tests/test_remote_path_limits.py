"""Remote path boundaries across selection, persistence and actual rclone use."""

from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready, selected
from test_mount_boundaries import profile as mount_profile
from test_scheduling import schedule as schedule
from test_transfers import run
from test_transfers_integration import run as run_transfer

from btclone.application.mount_identity import cache_paths
from btclone.application.mounts import MountService
from btclone.application.remote_browsing import DirectorySession
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import OperationError
from btclone.domain.mounts import CacheMode, MountState, VfsSettings
from btclone.domain.remote_directory import checked_path, child
from btclone.domain.remote_graph import target
from btclone.domain.transfers import Endpoint, TransferKind, TransferProfile
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.transfer_duplication import save_duplicate
from btclone.infrastructure.transfer_store import TransferStore


def test_remote_path_boundary_excludes_remote_name():
    name = "r" * 256
    path = child("a" * 32766, "b")
    assert len(path) == 32768 and checked_path(path) == path
    assert target(name + ":" + path, {name}) == name
    with pytest.raises(OperationError):
        target(name + ":" + path + "x", {name})
    with pytest.raises(OperationError):
        target("C:/" + path, {name})
    with pytest.raises(ValueError):
        Endpoint(path + "x", str(uuid4()))
    with pytest.raises(ValueError):
        Endpoint("C:\\" + "x" * 4094)


def test_mount_path_and_vfs_namespaces_survive_reopen(workspace):
    store = MountStore(workspace)
    item = mount_profile(subpath=checked_path("🦉" * 32768))
    store.save(item)
    store.set_automatic_recovery(item.profile_id, True)
    cache = workspace / "cache"
    store.launch(item.profile_id, "Z:", str(cache))
    suffix = "/".join(["🦉" * 80] * 64)
    paths = cache_paths(
        {
            "diskCache": {
                "path": str(cache / "vfs" / suffix),
                "pathMeta": str(cache / "meta" / suffix),
            }
        },
        cache,
    )
    store.verify_cache_paths(item.profile_id, paths)
    reopened = MountStore(workspace)
    assert reopened.profiles() == (replace(item, automatic_recovery=True),)
    assert reopened.recorded_cache_paths(item.profile_id) == paths
    with pytest.raises(OperationError):
        cache_paths(
            {"diskCache": {"path": str(cache / ("x" * 32769)), "pathMeta": paths[1]}},
            cache,
        )


@pytest.mark.parametrize("character", ["🦉", '"'])
def test_remote_paths_survive_profile_schedule_copy_and_history(
    workspace, schedule, character
):
    from btclone.domain.configuration import ConfigBinding, Observation

    def endpoint(prefix):
        return Endpoint(checked_path(prefix + character * 32767), str(uuid4()))

    profile = replace(
        schedule.profile,
        kind=TransferKind.BISYNC,
        source=endpoint("a"),
        destination=endpoint("b"),
        source_backup=endpoint("c"),
        backup=endpoint("d"),
    )
    transfers, schedules = TransferStore(workspace), ScheduleStore(workspace)
    transfers.save(profile)
    schedules.save(replace(schedule, profile=profile))
    draft = replace(profile, profile_id=str(uuid4()), name="Copy")
    binding = ConfigBinding(
        profile.config_id,
        schedule.source,
        schedule.path,
        schedule.cwd,
        Observation(
            schedule.path,
            schedule.path,
            "",
            "",
            ConfigProtectionMode.PLAINTEXT,
            True,
            False,
        ),
    )
    save_duplicate(transfers, schedules, binding, profile, draft)
    prefix = "r" * 256 + ":"
    recorded = run(
        profile=draft,
        source=prefix + draft.source.path,
        destination=prefix + draft.destination.path,
    )
    transfers.record(recorded)
    with pytest.raises(ValueError):
        replace(recorded, source=recorded.source + "x")
    with pytest.raises(OperationError):
        transfers.save(replace(draft, includes=("🦉" * 1024,) * 100))
    reopened = TransferStore(workspace)
    assert set(reopened.profiles()) == {profile, draft}
    assert reopened.history() == reopened.latest() == (recorded,)
    assert {s.profile for s in ScheduleStore(workspace).schedules()} == {profile, draft}


@pytest.mark.integration
def test_mount_long_remote_path_and_verify_vfs(configs, monkeypatch):
    config, remotes, root = ready(
        configs,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        monkeypatch,
    )
    source = root / "long"
    path = "/".join(["a" * 200] * 22)
    folder = source / path
    folder.mkdir(parents=True)
    (folder / "payload.txt").write_bytes(b"long path")
    remotes.begin("deep", "alias", {"remote": str(source)})
    remote = selected(remotes, "deep")
    service = MountService(config)
    item = mount_profile(
        config_id=remote.config_id,
        remote_id=remote.remote_id,
        subpath=checked_path(path),
        vfs=VfsSettings(cache_mode=CacheMode.FULL),
    )
    service.save(item)
    try:
        observation = service.start(item.profile_id)
        assert observation.ready, observation
        assert (
            Path(observation.target + "\\") / "payload.txt"
        ).read_bytes() == b"long path"
        paths = service.store.recorded_cache_paths(item.profile_id)
        assert paths and all(len(p) > 4096 for p in paths)
        assert (
            service.stop(item.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
        assert service.store.previous(item.profile_id) is None
    finally:
        if service.active():
            service.stop(item.profile_id, force=True)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_browse_and_transfer_long_remote_path(configs, monkeypatch, mode):
    config, remotes, root = ready(
        configs, mode, ConfigSourceMode.EXPLICIT_PATH, monkeypatch
    )
    source = root / "long"
    path = "/".join(["a" * 200] * 42)
    folder = source / path
    folder.mkdir(parents=True)
    (folder / "child").mkdir()
    (folder / "payload.txt").write_bytes(b"long path")
    remotes.begin("deep", "alias", {"remote": str(source)})
    remote = selected(remotes, "deep")
    session = DirectorySession(remotes, remote)
    try:
        listing = session.read(path)
        assert listing.names == ("child",)
    finally:
        session.close()
    destination = root / "out"
    profile = TransferProfile.new(
        remote.config_id,
        "deep",
        Endpoint(listing.path, remote.remote_id),
        Endpoint(str(destination)),
    )
    result = run_transfer(TransferService(config), profile)
    assert result.source == "deep:" + path
    assert (destination / "payload.txt").read_bytes() == b"long path"
