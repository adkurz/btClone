"""Local transfers preserve current and historical custom VFS cache trees."""

import threading
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready
from test_transfer_safety import safety as safety
from test_transfers import run
from test_transfers_integration import wait

from btclone.application.transfer_safety import prepare
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferProfile,
    TransferState,
)
from btclone.infrastructure import transfer_local, transfer_process
from btclone.infrastructure.mount_store import MountStore


def mount_profile(config_id, root):
    return MountProfile(
        str(uuid4()), config_id, str(uuid4()), "Test cache", cache_root=str(root)
    )


@pytest.mark.parametrize("record", ["profile", "retained", "historical"])
@pytest.mark.parametrize(
    ("role", "wrapped"),
    [
        ("source", False),
        ("destination", True),
        ("backup", False),
        ("source_backup", True),
    ],
)
def test_cache_overlap_is_refused_in_each_transfer_role(safety, record, role, wrapped):
    remotes, profile, definitions, rows, root = safety
    parent = root / "custom"
    mount = mount_profile(profile.config_id, parent)
    cache = parent / mount.config_id / mount.profile_id
    payload = cache / "vfs" / "pending.txt"
    payload.parent.mkdir(parents=True)
    payload.write_bytes(b"pending writes")
    sibling = parent / "data"
    sibling.mkdir()
    store = MountStore(remotes.repository.directory)
    store.save(mount if record == "profile" else replace(mount, cache_root=""))
    if record != "profile":
        store.launch(
            mount.profile_id, "X:", str(cache), remember_cache=record == "historical"
        )
    if record == "historical":
        store.stopped(mount.profile_id)
        store.delete(mount.profile_id)

    def endpoint(path):
        if wrapped:
            definitions["wrapped"] = {"type": "alias", "remote": str(path)}
            return Endpoint("", rows[2].remote_id)
        return Endpoint(str(path))

    profile = replace(profile, kind=TransferKind.BISYNC)
    for path in (parent, cache, payload.parent):
        with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
            prepare(remotes, replace(profile, **{role: endpoint(path)}))
    prepared = prepare(remotes, replace(profile, **{role: endpoint(sibling)}))
    assert prepared.local_roots == (str(sibling.resolve()),)
    assert payload.read_bytes() == b"pending writes"


def test_offline_cache_drive_keeps_unrelated_local_transfer_usable(safety, monkeypatch):
    remotes, profile, _, _, root = safety
    disconnected = "Z:\\" if root.drive.upper() != "Z:" else "Y:\\"
    store = MountStore(remotes.repository.directory)
    store.save(mount_profile(profile.config_id, Path(disconnected) / "cache"))
    drive_type = transfer_local.win32file.GetDriveType
    monkeypatch.setattr(
        transfer_local.win32file,
        "GetDriveType",
        lambda drive: 1 if drive == disconnected else drive_type(drive),
    )
    prepared = prepare(remotes, replace(profile, source=Endpoint(str(root / "src"))))
    assert prepared.local_roots == (str(root / "src"),)


def test_cache_overlap_uses_physical_path(safety, monkeypatch):
    remotes, profile, _, _, root = safety
    alias, physical = root / "alias", root / "physical"
    mount = mount_profile(profile.config_id, alias)
    store = MountStore(remotes.repository.directory)
    store.save(mount)
    recorded = alias / mount.config_id / mount.profile_id
    resolve = Path.resolve

    def resolved(path, *, strict=False):
        if path == recorded:
            return physical / mount.config_id / mount.profile_id
        return resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolved)
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        prepare(remotes, replace(profile, destination=Endpoint(str(physical))))


def test_unreadable_cache_inventory_blocks_local_transfers_only(safety):
    remotes, profile, _, _, root = safety
    state = remotes.repository.directory
    state.mkdir()
    path = state / "mounts.sqlite3"
    original = b"invalid mount state"
    path.write_bytes(original)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        prepare(remotes, replace(profile, destination=Endpoint(str(root / "output"))))
    assert prepare(remotes, profile).local_roots == ()
    assert path.read_bytes() == original


def test_cancelled_cache_check_does_not_probe_the_cache_drive(safety, monkeypatch):
    remotes, profile, _, _, root = safety
    state = remotes.repository.directory
    MountStore(state).save(mount_profile(profile.config_id, root / "custom"))
    cancel = threading.Event()
    cancel.set()
    drive_type = MagicMock(side_effect=AssertionError("Cancelled cache drive probe"))
    monkeypatch.setattr(transfer_local.win32file, "GetDriveType", drive_type)

    with pytest.raises(OperationError, match=Issue.CANCELLED):
        transfer_local.protect_mount_caches(state, (str(root / "output"),), cancel)

    drive_type.assert_not_called()


def test_final_launch_checks_new_cache_registration(safety, monkeypatch):
    remotes, profile, _, _, root = safety
    destination = root / "output"
    profile = replace(profile, destination=Endpoint(str(destination)))
    prepared = prepare(remotes, profile)
    state = remotes.repository.directory
    assert not state.exists()
    MountStore(state).save(mount_profile(profile.config_id, destination))

    @contextmanager
    def executable(*args):
        yield Path("C:/rclone.exe")

    monkeypatch.setattr(transfer_process, "verified_executable", executable)
    launch = MagicMock(side_effect=AssertionError("Unsafe transfer launch"))
    monkeypatch.setattr(transfer_process.subprocess, "Popen", launch)
    process = transfer_process.TransferProcess(
        SimpleNamespace(state_directory=str(state)),
        run(profile=profile),
        prepared.local_roots,
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        process.start(prepared.source, prepared.destination, "", threading.Event())
    launch.assert_not_called()


def test_cancellation_during_final_preflight_prevents_process_creation(
    safety, monkeypatch
):
    remotes, profile, _, _, root = safety
    profile = replace(profile, destination=Endpoint(str(root / "output")))
    prepared = prepare(remotes, profile)
    cancel = threading.Event()

    @contextmanager
    def executable(*args):
        yield Path("C:/rclone.exe")

    def cancel_during_cache_check(*args):
        cancel.set()

    monkeypatch.setattr(transfer_process, "verified_executable", executable)
    monkeypatch.setattr(
        transfer_process, "protect_mount_caches", cancel_during_cache_check
    )
    launch = MagicMock(side_effect=AssertionError("Cancelled transfer launch"))
    monkeypatch.setattr(transfer_process.subprocess, "Popen", launch)
    process = transfer_process.TransferProcess(
        SimpleNamespace(
            state_directory=str(remotes.repository.directory),
            binding=SimpleNamespace(
                path=str(root / "rclone.conf"),
                credential=None,
                cwd=str(root),
                location_context=(),
            ),
        ),
        run(profile=profile, preview=False),
        prepared.local_roots,
    )
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        process.start(prepared.source, prepared.destination, "", cancel)
    launch.assert_not_called()


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("source", list(ConfigSourceMode))
def test_existing_transfer_and_review_protect_custom_cache(
    configs, monkeypatch, source, mode
):
    config, _, root = ready(configs, mode, source, monkeypatch)
    service = TransferService(config)
    config_id = config.verified_active().config_id
    incoming, outgoing = root / "input", root / "output"
    incoming.mkdir()
    (incoming / "file.txt").write_bytes(b"ordinary transfer data")
    profile = replace(
        TransferProfile.new(
            config_id,
            "Cache protection",
            Endpoint(str(incoming)),
            Endpoint(str(outgoing)),
        ),
        kind=TransferKind.SYNC,
    )
    service.save(profile)
    service.preview(profile.profile_id)
    review = wait(service)
    assert review.state == TransferState.REVIEW

    mount = mount_profile(config_id, outgoing)
    cache = outgoing / config_id / mount.profile_id
    payload = cache / "pending.txt"
    cache.mkdir(parents=True)
    payload.write_bytes(b"pending writes")
    store = MountStore(config.repository.directory)
    store.save(mount)
    store.launch(mount.profile_id, "X:", str(cache), remember_cache=True)
    store.stopped(mount.profile_id)
    store.delete(mount.profile_id)
    with monkeypatch.context() as guard:
        launch = MagicMock(side_effect=AssertionError("Unsafe transfer launch"))
        guard.setattr(transfer_process.TransferProcess, "start", launch)
        for action in (
            lambda: service.execute(review.run_id, confirmed=True),
            lambda: service.preview(profile.profile_id),
            lambda: service.start(profile.profile_id),
        ):
            with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
                action()
        launch.assert_not_called()

    sibling = outgoing / "data"
    service.save(replace(profile, destination=Endpoint(str(sibling))))
    service.start(profile.profile_id)
    assert wait(service).state == TransferState.SUCCEEDED
    assert (sibling / "file.txt").read_bytes() == b"ordinary transfer data"
    assert payload.read_bytes() == b"pending writes"
