"""Restart reconstruction, retained uploads and conservative resume failures."""

import json
import subprocess
import sys
import threading
import time
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_crypt_remotes_integration import ready
from test_mount_launch_failures import arranged

from btclone.application.configurations import ConfigBindingService
from btclone.application.mounts import MountService
from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountMode, MountProfile, MountState, VfsSettings
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.mount_targets import folder_mounts_blocked, target_free
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.process_tree import ProcessTree


def reconstructed(config: ConfigBindingService) -> ConfigBindingService:
    result = ConfigBindingService(
        ConfigRepository(config.repository.directory),
        config.secrets,
        threading.Event(),
        config.private_directory,
        namespace=config.namespace,
    )
    result.executable = config.executable
    return result


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_directory_mount_manager_restart(configs, monkeypatch, mode, source):
    if folder_mounts_blocked():
        pytest.skip("Windows RedirectionGuard blocks folder mounts")
    _check_manager_restart(configs, monkeypatch, mode, source, network=False)


@pytest.mark.integration
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_real_automatic_drive_manager_restart(configs, monkeypatch, mode):
    _check_manager_restart(
        configs, monkeypatch, mode, ConfigSourceMode.EXPLICIT_PATH, network=True
    )


def _check_manager_restart(configs, monkeypatch, mode, source, *, network):
    config, remotes, root = ready(configs, mode, source, monkeypatch)
    remotes.begin("disk", "local", {})
    remote = next(r for r in remotes.list() if r.name == "disk")
    backend = root / "backend"
    backend.mkdir()
    mounts = MountService(config)
    profile = MountProfile(
        str(uuid4()),
        remote.config_id,
        remote.remote_id,
        "Restart fixture",
        str(backend),
        "auto" if network else str(root / "mounted"),
        MountMode.NETWORK if network else MountMode.FIXED,
        vfs=VfsSettings(write_back_s=15),
    )
    mounts.save(profile)
    settings = {
        "state": str(config.repository.directory),
        "private": str(config.private_directory),
        "namespace": config.namespace,
        "executable": config.executable.path,
        "profile": profile.profile_id,
    }
    worker = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).with_name("mount_restart_worker.py")),
            json.dumps(settings),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW | 0x00000004,  # CREATE_SUSPENDED.
    )
    tree = None
    with worker:
        try:
            tree = ProcessTree(worker.pid)
            stdout, stderr = worker.communicate(timeout=90)
            assert worker.returncode == 0, (stdout, stderr)
            assert not (backend / "pending.txt").exists()
            # Prove the child manager's own job released its mount before
            # closing the outer test job, which only contains failure cleanup.
            deadline = time.monotonic() + 10
            while True:
                try:
                    target_free(mounts.store.previous(profile.profile_id)[0])
                    break
                except OperationError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.1)
        finally:
            if tree is not None:
                tree.close()
            if worker.poll() is None:
                worker.kill()
            worker.wait(timeout=5)
    # Model rclone persisting an OAuth refresh: real rclone rewrites the file in
    # its current protection mode, without changing this remote's durable UUID.
    command(
        config.context(config.repository.active()),
        ("config", "update", "disk", "description", "refreshed fixture"),
        config.cancel,
    )
    restarted_config = reconstructed(config)
    assert restarted_config.reload(startup=True).state == ConfigState.CHANGED
    restarted = MountService(restarted_config)
    assert restarted.profiles() == (profile,)
    old_run = restarted.store.previous(profile.profile_id)
    observation = restarted.inspect(profile.profile_id)
    assert observation.state == MountState.STOPPED and observation.pid is None
    assert observation.issue == Issue.MOUNT_RECOVERY and observation.retained
    with pytest.raises(OperationError, match="mount_recovery"):
        restarted.start(profile.profile_id)
    view = restarted_config.reload()  # Explicit review, as in the native resume action.
    assert view.state == ConfigState.READY
    assert any(r.remote_id == profile.remote_id for r in view.remote_rows)
    try:
        assert restarted.start(profile.profile_id, recover=True).ready
        assert restarted.store.previous(profile.profile_id) == old_run
        assert restarted.processes[profile.profile_id].cache == Path(old_run[1])
        assert (
            "--password-command" in restarted.processes[profile.profile_id].process.args
        ) == (mode == ConfigProtectionMode.ENCRYPTED)
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            status = restarted.inspect(profile.profile_id)
            if (backend / "pending.txt").exists() and status.writes.clear:
                break
            time.sleep(0.1)
        assert (backend / "pending.txt").read_text(
            encoding="utf-8"
        ) == "survives manager termination"
        assert status.writes.clear
        # A second real rclone rewrite while mounted must be validated on clean
        # stop, so the next startup does not falsely require source acceptance.
        command(
            restarted_config.context(restarted_config.repository.active()),
            ("config", "update", "disk", "description", "final fixture"),
            restarted_config.cancel,
        )
        assert (
            restarted.stop(profile.profile_id, writers_closed=True).state
            == MountState.STOPPED
        )
        assert restarted.store.uncertain() == ()
        again = reconstructed(restarted_config)
        assert again.reload(startup=True).state == ConfigState.READY
        assert MountService(again).profiles() == (profile,)
    finally:
        if restarted.active():
            restarted.stop(profile.profile_id, force=True)


@pytest.mark.parametrize(
    "failure",
    [
        "cache_missing",
        "cache_changed",
        "target_changed",
        "target_busy",
        "cache_busy",
        "cache_unknown",
        "cache_reserved",
        "config_changed",
        "remote_missing",
        "auto_busy",
        "invalid_target",
        "launch",
    ],
)
def test_failed_resume_preserves_original_intent_and_cache(
    unit_configs, monkeypatch, failure
):
    service, item, binding = arranged(unit_configs, monkeypatch)
    cache = service.store.path.parent / "mount-cache" / item.config_id / item.profile_id
    prepare_directory(cache.parent.parent)
    prepare_directory(cache.parent)
    prepare_directory(cache)
    original = (item.target, str(cache))
    service.store.launch(item.profile_id, *original)
    marker = cache / "retained"
    marker.write_bytes(b"pending upload must survive")
    child = MagicMock()
    child.process = None
    child.alive.return_value = False
    child.start.side_effect = OperationError(Issue.MOUNT_START)
    factory = MagicMock(return_value=child)
    monkeypatch.setattr("btclone.application.mounts.MountProcess", factory)
    if failure == "cache_missing":
        marker.unlink()
        cache.rmdir()
    elif failure in {"cache_changed", "target_changed"}:
        with service.store.connect() as connection:
            connection.execute(
                "UPDATE runs SET cache=?, target=?",
                (
                    str(cache) + "other" if failure == "cache_changed" else str(cache),
                    str(Path(item.target).with_name("other"))
                    if failure == "target_changed"
                    else item.target,
                ),
            )
        original = service.store.previous(item.profile_id)
    elif failure == "target_busy":
        Path(item.target).mkdir()
    elif failure in {"cache_busy", "cache_unknown"}:
        monkeypatch.setattr(
            "btclone.application.mounts.cache_open_files",
            lambda cache: True if failure == "cache_busy" else None,
        )
    elif failure == "cache_reserved":
        from btclone.infrastructure.mount_targets import reserve_cache

        held = reserve_cache(cache)
        held.__enter__()
    elif failure == "config_changed":
        monkeypatch.setattr(
            service.remotes,
            "snapshot",
            lambda: (replace(binding, config_id=str(uuid4())), {}, ()),
        )
    elif failure == "remote_missing":
        monkeypatch.setattr(service.remotes, "snapshot", lambda: (binding, {}, ()))
    elif failure in {"auto_busy", "invalid_target"}:
        with service.store.connect() as connection:
            automatic = replace(item, target="auto")
            connection.execute(
                "UPDATE profiles SET value=?", (json.dumps(asdict(automatic)),)
            )
            connection.execute(
                "UPDATE runs SET target=?",
                ("auto" if failure == "invalid_target" else item.target,),
            )
        item = automatic
        original = service.store.previous(item.profile_id)
        if failure == "auto_busy":
            Path(original[0]).mkdir()
    try:
        with pytest.raises(OperationError):
            service.start(item.profile_id, recover=True)
    finally:
        if failure == "cache_reserved":
            held.__exit__(None, None, None)
    assert MountStore(service.store.path.parent).previous(item.profile_id) == original
    assert service.profiles() == (item,)
    if failure != "cache_missing":
        assert marker.read_bytes() == b"pending upload must survive"
    if failure != "launch":
        factory.assert_not_called()
    assert not service.active()
    if failure == "launch":
        observation = service.inspect(item.profile_id)
        assert observation.state == MountState.STOPPED
        assert observation.issue == Issue.MOUNT_RECOVERY
        assert observation.target == original[0]
        assert not observation.ready and not observation.rc


def test_store_resume_requires_exact_retained_locations(workspace):
    from test_mount_boundaries import profile

    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    assert store.previous(item.profile_id) is None
    with pytest.raises(OperationError):
        store.launch(item.profile_id, "Z:", "cache", recover=True)
    store.launch(item.profile_id, "Z:", "cache")
    for target, cache in (("Y:", "cache"), ("Z:", "other")):
        with pytest.raises(OperationError):
            store.launch(item.profile_id, target, cache, recover=True)
    store.launch(item.profile_id, "Z:", "cache", recover=True)
    assert store.previous(item.profile_id) == ("Z:", "cache")
    assert store.uncertain() == (item.profile_id,)


@pytest.mark.parametrize("value", ["", "x" * 4097, b"invalid text"])
def test_store_rejects_corrupt_retained_locations(workspace, value):
    from test_mount_boundaries import profile

    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", "cache")
    with store.connect() as connection:
        connection.execute("UPDATE runs SET target=?", (value,))
    with pytest.raises(OperationError, match="state_storage"):
        store.previous(item.profile_id)


def test_deferred_resume_does_not_open_a_dialog_after_exit(monkeypatch):
    from types import SimpleNamespace

    from test_mount_boundaries import profile

    from btclone.ui.mount_controller import MountController

    deferred = []
    monkeypatch.setattr(
        "wx.CallAfter", lambda callback, value: deferred.append((callback, value))
    )
    controller = MountController.__new__(MountController)
    controller.owner = SimpleNamespace(
        closing=False,
        submit=lambda work, complete, code, **kwargs: complete(None),
    )
    controller.service = SimpleNamespace(
        configurations=SimpleNamespace(reload=lambda: None)
    )
    controller.resume(profile())
    assert len(deferred) == 1
    controller.owner.closing = True
    callback, value = deferred[0]
    callback(value)  # No view/frame is accessed after the deferred shutdown.


def test_clean_stop_survives_final_configuration_read_failure(
    unit_configs, monkeypatch
):
    from test_mount_boundaries import mount_service

    service, item, process = mount_service(unit_configs)
    original_call = process.call.side_effect

    def call(route, values=None):
        if route == "core/quit":
            process.alive.return_value = False
            return {}
        return original_call(route, values)

    process.call.side_effect = call
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)
    monkeypatch.setattr(
        service.configurations,
        "reload",
        MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
    )
    with pytest.raises(OperationError, match="state_storage"):
        service.stop(item.profile_id, writers_closed=True)
    result = service.inspect(item.profile_id)
    assert result.state == MountState.STOPPED
    assert result.pid is None and not result.ready and not service.active()
    assert service.store.previous(item.profile_id) is None
    assert process.cache.is_dir()
