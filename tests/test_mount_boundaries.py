"""Profile corruption, queue uncertainty, reservations and stop failure paths."""

import json
import os
import sqlite3
import threading
from contextlib import ExitStack
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import pywintypes
import win32con
import win32file

from btclone.application.mounts import MountService
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import (
    CacheMode,
    MountMode,
    MountProfile,
    MountStage,
    MountState,
    VfsSettings,
)
from btclone.domain.rclone_diagnostics import RcloneCause, RcloneFailure
from btclone.infrastructure.mount_process import (
    CoreStatsSample,
    MountProcess,
    write_status,
)
from btclone.infrastructure.mount_store import _MAX_PROFILE_JSON, MountStore, decode
from btclone.infrastructure.mount_targets import (
    MountVolume,
    ready,
    reserve,
    reserve_cache,
    reserve_profile,
    target_free,
    unelevated,
)
from btclone.infrastructure.paths import prepare_directory, prepare_private_directory


def profile(**changes):
    return replace(
        MountProfile(str(uuid4()), str(uuid4()), str(uuid4()), "fixture"), **changes
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"name": " "},
        {"name": "x" * 129},
        {"name": "secret\n"},
        {"subpath": "x" * 32769 + "\n"},
        {"target": "x" * 261},
        {"cache_root": "relative"},
        {"cache_root": "C:\\" + "x" * 4096},
        {"mode": "fixed"},
        {"vfs": {}},
        {"target": "C:"},
        {"target": "relative"},
        {"target": "C:\\folder", "mode": MountMode.NETWORK},
    ],
)
def test_reject_invalid_profile_before_io(changes):
    with pytest.raises(OperationError, match="mount_input"):
        profile(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"cache_mode": "writes"},
        {"read_only": 1},
        {"poll_s": -1},
        {"write_back_s": True},
    ],
)
def test_vfs_bounds(changes):
    with pytest.raises(OperationError, match="mount_input"):
        VfsSettings(**changes)


def test_uuid_and_locale_independent_arguments():
    with pytest.raises((ValueError, OperationError)):
        profile(profile_id="not-a-uuid")
    args = VfsSettings(cache_mode=CacheMode.FULL, read_only=True, poll_s=60).arguments()
    assert "--read-only" in args and "full" in args and "60s" in args
    assert "--password-command" not in args and "--rc-no-auth" not in args


@pytest.mark.parametrize(
    "raw",
    ["[]", "{}", '"str"', "{", "x" * (_MAX_PROFILE_JSON + 1)],
    ids=["list", "empty", "string", "broken", "oversized"],
)
def test_corrupt_profile_not_replaced(raw):
    with pytest.raises(OperationError, match="state_storage"):
        decode(raw)


def test_store_retains_uncertain_cache_and_rejects_mutation(workspace):
    prepare_directory(workspace)
    store = MountStore(workspace)
    with pytest.raises(OperationError, match="mount_input"):
        store.save(profile(subpath="ä" * 32768, cache_root="C:\\" + "🦉" * 4000))
    assert store.profiles() == ()
    with store.connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with pytest.raises(OperationError, match="state_storage"):
        store.launch(str(uuid4()), "Z:", "unreferenced")
    item = profile()
    store.save(item)
    assert MountStore(workspace).profiles() == (item,)
    store.launch(item.profile_id, "Z:", "cache-path")
    for operation in (
        lambda: store.save(item),
        lambda: store.delete(item.profile_id),
        lambda: store.launch(item.profile_id, "Y:", "another"),
    ):
        with pytest.raises(OperationError):
            operation()
    assert store.uncertain() == (item.profile_id,)
    store.stopped(item.profile_id)
    store.save(replace(item, name="changed"))
    store.delete(item.profile_id)
    assert store.profiles() == ()
    with store.connect() as connection:
        connection.execute("PRAGMA user_version=99")
    with pytest.raises(OperationError, match="state_storage"):
        MountStore(workspace)


def test_store_bounds_and_database_failures(workspace, monkeypatch):
    prepare_directory(workspace)
    store = MountStore(workspace)
    with store.connect() as connection:
        connection.executemany(
            "INSERT INTO profiles VALUES (?,?)",
            [(str(i), json.dumps(asdict(profile()))) for i in range(128)],
        )
    with pytest.raises(OperationError, match="mount_busy"):
        store.save(profile())
    with store.connect() as connection:
        connection.execute("INSERT INTO profiles VALUES ('overflow','{}')")
    with pytest.raises(OperationError, match="state_storage"):
        store.profiles()
    monkeypatch.setattr(
        sqlite3,
        "connect",
        lambda *args, **kwargs: (_ for _ in ()).throw(sqlite3.DatabaseError("private")),
    )
    with pytest.raises(OperationError, match="state_storage"):
        store.uncertain()


def test_store_rejects_mismatched_profile_identity(workspace):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    with store.connect() as connection:
        connection.execute(
            "INSERT INTO profiles VALUES (?,?)",
            (str(uuid4()), json.dumps(asdict(item))),
        )
    with pytest.raises(OperationError, match="state_storage"):
        store.profiles()


def test_target_rejects_existing_path_and_reparse(workspace, monkeypatch):
    workspace.mkdir()
    with pytest.raises(OperationError, match="mount_busy"):
        target_free(str(workspace))
    monkeypatch.setattr("win32api.GetFileAttributes", lambda path: 0x400)
    with pytest.raises(OperationError, match="mount_input"):
        target_free(str(workspace / "new"))
    monkeypatch.setattr("win32api.GetFileAttributes", lambda path: 0)
    monkeypatch.setattr(
        "win32api.GetVolumeInformation", lambda path: ("", 0, 0, 0, "FAT32")
    )
    with pytest.raises(OperationError, match="mount_input"):
        target_free(str(workspace / "new"))


def test_drive_collisions_and_native_probe_failures(monkeypatch):
    monkeypatch.setattr("win32api.GetLogicalDrives", lambda: 1 << 25)
    with pytest.raises(OperationError, match="mount_busy"):
        target_free("Z:")
    monkeypatch.setattr("win32api.GetLogicalDrives", lambda: 0)
    monkeypatch.setattr("win32file.QueryDosDevice", lambda path: "reserved")
    with pytest.raises(OperationError, match="mount_busy"):
        target_free("Z:")
    for error, expected in ((5, True), (2, False)):

        def failed(path, error=error):
            raise pywintypes.error(error, "probe", "private")

        monkeypatch.setattr("win32file.QueryDosDevice", failed)
        if expected:
            with pytest.raises(OperationError, match="mount_busy"):
                target_free("Z:")
        else:
            target_free("Z:")


def test_elevated_mounts_blocked_and_token_always_closed(monkeypatch):
    token = MagicMock()
    monkeypatch.setattr("win32security.OpenProcessToken", lambda *args: token)
    monkeypatch.setattr("win32security.GetTokenInformation", lambda *args: 1)
    with pytest.raises(OperationError, match="mount_session"):
        unelevated()
    token.Close.assert_called_once()


def test_auto_target_reservations_exclude_other_managers(monkeypatch):
    monkeypatch.setattr(
        "btclone.infrastructure.mount_targets.target_free", lambda target: None
    )
    first = profile()
    with reserve(first) as one, reserve(profile()) as two:
        assert one != two

    def busy(target):
        raise OperationError(Issue.MOUNT_BUSY)

    monkeypatch.setattr("btclone.infrastructure.mount_targets.target_free", busy)
    with pytest.raises(OperationError, match="mount_busy"), reserve(first):
        pass
    with (
        pytest.raises(OperationError, match="mount_busy"),
        reserve(profile(target="Z:")),
    ):
        pass


def test_copied_profiles_cannot_share_live_cache(workspace):
    prepare_directory(workspace)
    with (
        reserve_cache(workspace),
        pytest.raises(OperationError, match="mount_busy"),
        reserve_cache(workspace),
    ):
        pass
    with reserve_cache(workspace):
        pass


@pytest.mark.parametrize(
    "name,expected",
    [
        ("  Archiv: Fotos / 2026. ", "Archiv Fotos 2026"),
        ("  .:<>/\\|?* .  ", "btClone"),
        ("Team\x7fArchiv", "Team Archiv"),
        ("A" * 31 + "ä", "A" * 31),
        ("A" * 31 + ",B", "A" * 31),
        ("📁" * 9, "📁" * 8),
        ("München, Archiv", "München, Archiv"),
    ],
)
def test_volume_label_is_safe_and_bounded(name, expected):
    volume = MountVolume.for_profile(profile(name=name))
    assert volume.label == expected
    assert volume.arguments()[-2:] == ["--volname", expected.replace(",", r"\,")]


@pytest.mark.parametrize(
    "label,serial,filesystem,expected",
    [
        ("Archiv", -19088744, "FUSE-rclone", True),
        ("Archiv", 123, "FUSE-rclone", False),
        ("Archiv", -19088744, "NTFS", False),
        ("Other", -19088744, "FUSE-rclone", False),
    ],
)
def test_fixed_readiness_needs_owned_volume_identity(
    monkeypatch, label, serial, filesystem, expected
):
    volume = MountVolume("Archiv", 0xFEDCBA98)
    monkeypatch.setattr(
        "win32api.GetVolumeInformation", lambda path: (label, serial, 0, 0, filesystem)
    )
    assert ready("Z:", volume) is expected
    assert ready("C:\\mount", volume) is expected


def test_network_readiness_needs_exact_unc_mapping(monkeypatch):
    prefix = r"\btClone-fixture\Archiv [2026]"
    volume = MountVolume("Archiv [2026]", 123, prefix)
    monkeypatch.setattr(
        "win32api.GetVolumeInformation", lambda path: ("", 123, 0, 0, "FUSE-rclone")
    )
    monkeypatch.setattr(
        "win32file.QueryDosDevice",
        lambda path: "\\Device\\Volume{" + str(uuid4()) + "}" + prefix + "\0\0",
    )
    assert ready("Z:", volume)
    assert not ready("Z:", replace(volume, network_prefix=prefix + " other"))
    assert not ready("C:\\mount", volume)

    def missing(path):
        raise pywintypes.error(2, "probe", "private")

    monkeypatch.setattr("win32api.GetVolumeInformation", missing)
    assert not ready("Z:", volume)


@pytest.mark.parametrize(
    "stats,core,cached",
    [
        ({"diskCache": []}, {"errors": 0}, True),
        ({"diskCache": {"uploadsQueued": 0}}, {"errors": 0}, True),
        (
            {
                "diskCache": {
                    "uploadsQueued": False,
                    "uploadsInProgress": 0,
                    "erroredFiles": 0,
                }
            },
            {"errors": 0},
            True,
        ),
        ({}, {"transferring": "wrong", "errors": 0}, False),
        ({}, {}, False),
        ({}, {"errors": -1}, False),
    ],
)
def test_malformed_write_counters_are_unknown(stats, core, cached):
    writes = write_status(stats, core, cached)
    assert None in (
        writes.queued,
        writes.uploading,
        writes.failed,
        writes.active_transfers,
    )


@pytest.mark.parametrize(
    "core,uploading,active,has_upload",
    [
        ({"errors": 0}, 0, 0, False),
        ({"transferring": [{"srcFs": "remote:"}]}, 0, 1, False),
        (
            {
                "transferring": [
                    {"dstFs": "remote:"},
                    {"srcFs": "remote:"},
                    {"dstFs": "remote:"},
                ]
            },
            2,
            3,
            True,
        ),
        ({"transferring": [{"dstFs": "remote:"}, {}]}, None, 2, True),
        ({"transferring": "invalid"}, None, None, False),
        ({}, None, None, False),
    ],
)
def test_write_status_distinguishes_confirmed_uploads_from_other_transfers(
    core, uploading, active, has_upload
):
    writes = write_status({}, core, cached=False)
    assert (writes.queued, writes.uploading, writes.active_transfers) == (
        0,
        uploading,
        active,
    )
    assert writes.has_active_upload is has_upload
    cached = write_status({"diskCache": {"uploadsInProgress": 0}}, core, cached=True)
    assert cached.uploading == 0
    assert cached.has_active_upload is has_upload


def mount_service(configs, *, cache_dirs=False):
    service = MountService(configs[0])
    item = profile(vfs=VfsSettings(cache_mode=CacheMode.WRITES))
    service.store.save(item)
    process = MagicMock()
    process.force_requested = False
    process.cache_start_failure = None
    process.live_configuration = None
    process.profile = item
    process.target, process.suppressed = "Z:", 0
    process.volume = MountVolume("label", 123)
    root = service.store.path.parent / "mount-cache"
    process.cache = root / item.config_id / item.profile_id
    for directory in (root, process.cache.parent, process.cache):
        prepare_private_directory(directory)
    if cache_dirs:
        for directory in ("data", "metadata"):
            (process.cache / directory).mkdir()
    process.process.pid = 123
    process.process.poll.return_value = 0
    process.rc_verified = True
    process.drain_issue = Issue.NONE
    process.startup_diagnostics.error_generation = 0
    process.snapshot_stop_errors.side_effect = lambda: (
        process.startup_diagnostics.error_generation
    )
    process.alive.return_value = True
    process.filesystem_ready.return_value = True

    def call(route, values=None):
        return {
            "vfs/stats": {
                "diskCache": {
                    "path": str(process.cache / "data"),
                    "pathMeta": str(process.cache / "metadata"),
                    "uploadsQueued": 0,
                    "uploadsInProgress": 0,
                    "erroredFiles": 0,
                }
            },
            "vfs/queue": {"queue": []},
            "core/stats": {"errors": 0},
            "vfs/poll-interval": {"supported": True},
            "vfs/refresh": {"result": {"": "OK"}},
        }.get(route, {})

    process.call.side_effect = call
    process.read_core_stats.side_effect = lambda: CoreStatsSample(
        process.call("core/stats")
    )

    def sample_writes(stats, *, core=None):
        core = process.read_core_stats() if core is None else core
        return write_status(
            stats, core.values, item.vfs.cache_mode != CacheMode.OFF
        ), core

    process.write_status.side_effect = sample_writes
    service.processes[item.profile_id] = process
    service.reservations[item.profile_id] = ExitStack()
    service.store.launch(item.profile_id, "Z:", str(process.cache))
    return service, item, process


def test_unmount_requires_closed_writers_and_a_working_quit(unit_configs):
    service, item, process = mount_service(unit_configs)
    with pytest.raises(OperationError, match="mount_writes"):
        service.stop(item.profile_id)
    process.call.side_effect = OperationError(Issue.RC)
    result = service.stop(item.profile_id, writers_closed=True)
    assert result.state == MountState.BLOCKED and service.active()
    process.dispose.assert_not_called()
    assert service.store.uncertain() == (item.profile_id,)


@pytest.mark.parametrize("uploading", [True, None], ids=["active", "unknown"])
def test_shutdown_checks_direct_uploads_before_stopping_without_cache(
    unit_configs, monkeypatch, uploading
):
    service, item, process = mount_service(unit_configs)
    process.profile = replace(item, vfs=VfsSettings(cache_mode=CacheMode.OFF))
    process.write_status.side_effect = lambda stats, *, core: (
        write_status(stats, core.values, cached=False),
        core,
    )

    def call(route, values=None):
        if route == "core/stats":
            if uploading:
                return {"errors": 0, "transferring": [{"dstFs": "test:"}]}
            raise OperationError(Issue.RC)
        assert route == "core/quit"
        process.alive.return_value = False
        return {}

    process.call.side_effect = call
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)

    result = service.stop_for_session(threading.Event(), writers_closed=False)

    assert service.store.uncertain() == (item.profile_id,)
    if uploading:
        assert result == Issue.MOUNT_UPLOAD_ACTIVE and service.active()
        process.call.assert_called_once_with("core/stats")
    else:
        assert result == Issue.NONE and not service.active()
        process.call.assert_called_with("core/quit")


@pytest.mark.parametrize("session_ending", [False, True], ids=["manual", "shutdown"])
@pytest.mark.parametrize(
    "failure", [None, "exit", "log", "namespace", "dirty", "unpaired"]
)
def test_unmount_clears_run_only_after_verified_exit(
    unit_configs, monkeypatch, session_ending, failure
):
    service, item, process = mount_service(unit_configs, cache_dirs=True)
    identity = item.profile_id
    if failure == "namespace":
        service.store.verify_cache_paths(
            identity, (str(process.cache / "old-data"), str(process.cache / "old-meta"))
        )
    call = process.call.side_effect

    def stop(route, values=None):
        if route == "core/quit":
            if failure in {"dirty", "unpaired"}:
                (process.cache / "data" / "pending.bin").write_bytes(b"pending write")
            if failure == "dirty":
                (process.cache / "metadata" / "pending.bin").write_text(
                    '{"Dirty": true}', encoding="utf-8"
                )
            process.alive.return_value = False
            if failure == "exit":
                process.process.poll.return_value = 1
        return call(route, values)

    def dispose():
        if failure == "log":
            process.startup_diagnostics.error_generation += 1

    process.call.side_effect = stop
    process.dispose.side_effect = dispose
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)
    if session_ending:
        assert (
            service.stop_for_session(threading.Event(), writers_closed=False)
            == Issue.NONE
        )
    else:
        stopped = service.stop(identity, writers_closed=True)
        assert stopped.issue == (
            Issue.NONE if failure is None else Issue.MOUNT_RECOVERY
        )

    observation = service.inspect(identity)
    assert not service.active()
    assert observation.retained is (failure is not None)
    expected = None if failure is None else ("Z:", str(process.cache))
    assert service.store.previous(identity) == expected
    if failure in {"dirty", "unpaired"}:
        assert (process.cache / "data" / "pending.bin").read_bytes() == b"pending write"


def test_failed_rc_status_reports_owned_mount_without_probing_its_volume(unit_configs):
    service, item, process = mount_service(unit_configs)
    process.call.side_effect = OperationError(Issue.RC)
    result = service.inspect(item.profile_id)
    assert result.state == MountState.DEGRADED and result.issue == Issue.RC
    assert result.pid == process.process.pid and not result.ready
    process.filesystem_ready.assert_not_called()


@pytest.mark.parametrize("errors", [1, 2])
def test_mount_diagnoses_error_reported_during_cancellation_check(
    unit_configs, monkeypatch, errors
):
    service, item, child = mount_service(unit_configs)
    process = MountProcess(
        SimpleNamespace(rclone_version="1.76.0"),
        replace(item, vfs=replace(item.vfs, write_back_s=5)),
        child.target,
        child.cache,
        child.cache,
    )
    process.process = child.process
    child.process.poll.return_value = None
    process.startup_complete = True
    service.processes[item.profile_id] = process
    monkeypatch.setattr(process, "filesystem_ready", lambda: True)
    snapshots = iter(
        (
            {"errors": 1, "lastError": "context canceled", "fatalError": False},
            {
                "errors": errors,
                "lastError": "503 Service Unavailable: private canary",
                "fatalError": False,
            },
        )
    )

    def call(route):
        if route == "core/stats":
            return next(snapshots)
        if route == "core/transferred":
            return {"transferred": [{"checked": False, "error": "context canceled"}]}
        result = child.call(route)
        if route == "vfs/stats":
            result["diskCache"]["uploadsQueued"] = 1
        return result

    monkeypatch.setattr(process, "call", call)
    result = service.inspect(item.profile_id)

    assert result.state == MountState.MOUNTED and result.stage == MountStage.UPLOAD
    assert result.writes.failed == errors and result.writes.has_current_failure
    assert result.rclone_failure == RcloneFailure(RcloneCause.SERVICE_UNAVAILABLE, 503)
    assert "private canary" not in repr(result)


def test_reported_force_stop_retains_recovery_when_policy_cannot_be_read(
    unit_configs, monkeypatch
):
    service, item, process = mount_service(unit_configs)
    identity = item.profile_id
    service.supervisor.authorized[identity] = object()
    process.force_requested = True
    process.alive.return_value = False
    monkeypatch.setattr(
        service.supervisor.store,
        "read",
        MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
    )

    result = service.supervisor.inspect(identity)
    assert result.state == MountState.STOPPED and result.retained
    assert result.issue == Issue.STATE_STORAGE and result.pid is None
    assert service.store.previous(identity) is not None
    assert not service.active() and not service.supervisor.pending()


def test_refresh_failure_does_not_invent_success(unit_configs):
    service, item, process = mount_service(unit_configs)
    assert service.refresh(item.profile_id).ready
    process.call.side_effect = lambda *args: {"result": {"": "private backend failure"}}
    with pytest.raises(OperationError, match="rc"):
        service.refresh(item.profile_id)
    process.call.side_effect = lambda *args: {}
    with pytest.raises(OperationError, match="rc"):
        service.refresh(item.profile_id)
    with pytest.raises(OperationError, match="mount_busy"):
        service.refresh("missing")


def test_disabled_vfs_cache_keeps_its_reported_startup_cause(unit_configs):
    service, item, process = mount_service(unit_configs)
    process.cache_start_failure = RcloneFailure(RcloneCause.SPACE)
    process.call.return_value = {}
    process.call.side_effect = None
    state = service.inspect(item.profile_id)
    assert state.state == MountState.DEGRADED and state.issue == Issue.MOUNT_IDENTITY
    assert state.stage == MountStage.CACHE
    assert state.rclone_failure == RcloneFailure(RcloneCause.SPACE)
    assert service.processes[item.profile_id] is process
    process.dispose.assert_not_called()


def test_force_and_unexpected_exit_preserve_recovery(unit_configs):
    service, item, process = mount_service(unit_configs)
    assert service.inspect(item.profile_id).writes.clear
    result = service.stop(item.profile_id, force=True)
    assert result.issue == Issue.MOUNT_RECOVERY and not service.active()
    assert not result.writes.clear and result.writes.cache_open is None
    process.dispose.assert_any_call(force=True)
    assert service.store.uncertain() == (item.profile_id,)
    service, item, process = mount_service(unit_configs)
    process.alive.return_value = False
    assert service.inspect(item.profile_id).state == MountState.FAILED
    assert not service.active() and item.profile_id in service.store.uncertain()
    assert service.stop(item.profile_id).issue == Issue.MOUNT_RECOVERY
    assert service.inspect(str(uuid4())).state == MountState.STOPPED


def test_failed_quit_preserves_owned_process_for_emergency_stop(unit_configs):
    service, item, process = mount_service(unit_configs)
    call = process.call.side_effect

    def unavailable_quit(route, values=None):
        if route == "core/quit":
            raise OperationError(Issue.RC)
        return call(route, values)

    process.call.side_effect = unavailable_quit
    result = service.stop(item.profile_id, writers_closed=True)
    assert (result.state, result.issue, result.pid) == (
        MountState.BLOCKED,
        Issue.RC,
        123,
    )
    assert service.processes[item.profile_id] is process
    process.dispose.assert_not_called()


def test_emergency_stop_can_terminate_with_unreadable_recovery_policy(unit_configs):
    service, item, process = mount_service(unit_configs)
    identity = item.profile_id
    with service.store.connect() as connection:
        connection.execute(
            "INSERT INTO recovery VALUES (?,1,1,0,0,'unknown')", (identity,)
        )
    result = service.stop(identity, writers_closed=True)
    assert (result.state, result.issue) == (MountState.BLOCKED, Issue.STATE_STORAGE)
    process.dispose.assert_not_called()
    with pytest.raises(OperationError, match="state_storage"):
        service.stop(identity, force=True)
    process.dispose.assert_any_call(force=True)
    assert not service.active()
    assert service.store.previous(identity) == ("Z:", str(process.cache))
    service.force_remove(identity)
    assert not service.profiles() and not process.cache.exists()


def test_force_remove_requires_inactive_retained_profile_and_is_atomic(unit_configs):
    service, item, process = mount_service(unit_configs)
    identity = item.profile_id
    other = profile()
    service.store.save(other)
    other_cache = process.cache.parent.parent / other.config_id / other.profile_id
    service.store.launch(other.profile_id, "Y:", str(other_cache))
    with pytest.raises(OperationError, match="mount_busy"):
        service.force_remove(identity)
    process.dispose.assert_not_called()
    service.stop(identity, force=True)
    with reserve_profile(identity), pytest.raises(OperationError, match="mount_busy"):
        service.force_remove(identity)
    with service.store.connect() as connection:
        connection.execute(
            "CREATE TRIGGER refuse_removal BEFORE DELETE ON profiles "
            "BEGIN SELECT RAISE(ABORT, 'test fault'); END"
        )
    with pytest.raises(OperationError, match="state_storage"):
        service.force_remove(identity)
    assert service.store.previous(identity) == ("Z:", str(process.cache))
    assert service.profile(identity) == item
    assert not process.cache.exists()
    observation = service.inspect(identity)
    assert observation.state == MountState.NEEDS_ACTION
    assert observation.issue == Issue.MOUNT_CACHE_REMOVAL and observation.retained
    with pytest.raises(OperationError, match="mount_cache_removal"):
        service.start(identity, recover=True)
    with service.store.connect() as connection:
        connection.execute("DROP TRIGGER refuse_removal")
    service.force_remove(identity)
    assert service.profiles() == (other,)
    assert service.store.uncertain() == (other.profile_id,)
    service.store.save(item)
    with pytest.raises(OperationError, match="mount_recovery"):
        service.force_remove(identity)
    assert service.profile(identity) == item


@pytest.mark.parametrize("keep_profile", [False, True])
def test_discard_deletes_historical_profile_caches_only(unit_configs, keep_profile):
    service, item, process = mount_service(unit_configs)
    identity = item.profile_id
    historical_config = str(uuid4())
    custom = service.store.path.parent / "custom"
    old_default = process.cache.parent.parent / historical_config / identity
    old_custom = custom / historical_config / identity
    for directory in (
        custom,
        old_default.parent,
        old_default,
        old_custom.parent,
        old_custom,
    ):
        prepare_private_directory(directory)
    sibling = old_custom.parent / "unrelated.txt"
    sibling.write_bytes(b"unrelated")
    for cache in (process.cache, old_default, old_custom):
        (cache / "pending.txt").write_bytes(b"unuploaded")
    other = profile(cache_root=str(custom))
    service.store.save(other)
    other_cache = custom / other.config_id / other.profile_id
    for directory in (other_cache.parent, other_cache):
        prepare_private_directory(directory)
    other_file = other_cache / "pending.txt"
    other_file.write_bytes(b"other profile")
    service.store.launch(other.profile_id, "Y:", str(other_cache), remember_cache=True)
    with service.store.connect() as connection:
        connection.execute("INSERT INTO cache_locations VALUES (?)", (str(old_custom),))
    service.stop(identity, force=True)

    if keep_profile:
        service.clear_cache(identity)
        assert service.profile(identity) == item
        assert not service.inspect(identity).retained
        assert service.supervisor.inspect(identity).state == MountState.STOPPED
    else:
        service.force_remove(identity)

    assert all(not cache.exists() for cache in (process.cache, old_default, old_custom))
    assert sibling.read_bytes() == b"unrelated"
    assert other_file.read_bytes() == b"other profile"
    with service.store.connect() as connection:
        assert connection.execute("SELECT path FROM cache_locations").fetchall() == [
            (str(other_cache),)
        ]


@pytest.mark.parametrize("keep_profile", [False, True])
def test_discard_can_retry_locked_cache_without_resuming(unit_configs, keep_profile):
    service, item, process = mount_service(unit_configs)
    identity = item.profile_id
    payload = process.cache / "pending.txt"
    payload.write_bytes(b"unuploaded")
    discard = service.clear_cache if keep_profile else service.force_remove
    service.stop(identity, force=True)
    handle = win32file.CreateFile(
        str(payload), win32con.GENERIC_READ, 0, None, win32con.OPEN_EXISTING, 0, None
    )
    try:
        with pytest.raises(OperationError, match="mount_cache_removal"):
            discard(identity)
        assert service.profile(identity) == item
        assert MountStore(service.store.path.parent).retained(identity) == (
            "Z:",
            str(process.cache),
            True,
        )
        assert service.inspect(identity).issue == Issue.MOUNT_CACHE_REMOVAL
        with pytest.raises(OperationError, match="mount_cache_removal"):
            service.start(identity, recover=True)
    finally:
        handle.Close()

    assert payload.read_bytes() == b"unuploaded"
    discard(identity)
    assert not process.cache.exists()
    assert service.profiles() == ((item,) if keep_profile else ())
    assert service.store.previous(identity) is None


def test_clear_cache_requires_an_unmounted_profile(unit_configs):
    service, active, process = mount_service(unit_configs)
    payload = process.cache / "cached.txt"
    payload.write_bytes(b"local cache")
    with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
        service.clear_cache(active.profile_id)
    process.dispose.assert_not_called()
    assert payload.read_bytes() == b"local cache"

    item = profile(config_id=active.config_id)
    identity = item.profile_id
    service.store.save(item)
    cache = process.cache.parent / identity
    prepare_private_directory(cache)
    cached_file = cache / "cached.txt"
    cached_file.write_bytes(b"stopped profile")
    with (
        reserve_profile(identity),
        pytest.raises(OperationError, match=Issue.MOUNT_BUSY),
    ):
        service.clear_cache(identity)
    assert cached_file.read_bytes() == b"stopped profile"
    service.clear_cache(identity)
    service.clear_cache(identity)  # An already empty cache can still be cleared.
    assert not cache.exists()
    assert payload.read_bytes() == b"local cache"
    assert service.profile(identity) == item
    assert service.store.previous(identity) is None


def test_force_remove_refuses_cache_hardlinks_and_foreign_paths(unit_configs):
    service, item, process = mount_service(unit_configs)
    identity = item.profile_id
    foreign = service.store.path.parent / "foreign"
    foreign.mkdir()
    protected = foreign / "keep.txt"
    protected.write_bytes(b"unrelated")
    link = process.cache / "linked.txt"
    os.link(protected, link)
    service.stop(identity, force=True)
    with pytest.raises(OperationError, match="mount_cache_removal"):
        service.force_remove(identity)
    assert link.read_bytes() == protected.read_bytes() == b"unrelated"
    with service.store.connect() as connection:
        connection.execute(
            "UPDATE runs SET cache=? WHERE id=?", (str(foreign), identity)
        )
    with pytest.raises(OperationError, match="mount_cache_removal"):
        service.force_remove(identity)
    assert protected.read_bytes() == b"unrelated"
    assert service.profile(identity) == item


@pytest.mark.parametrize("rc_reachable", [True, False])
def test_optional_polling_failure_checks_control_availability(
    unit_configs, rc_reachable
):
    service, item, process = mount_service(unit_configs)
    original = process.call.side_effect

    def call(route, values=None):
        process.rc_verified = route != "vfs/poll-interval" and (
            route != "core/version" or rc_reachable
        )
        if not process.rc_verified:
            raise OperationError(Issue.RC)
        return original(route, values)

    process.call.side_effect = call
    result = service.inspect(item.profile_id)
    assert result.polling is None
    assert result.rc is rc_reachable
    assert result.ready and result.state == MountState.MOUNTED


def test_pipe_failure_and_timeout_remain_visible(unit_configs, monkeypatch):
    service, item, process = mount_service(unit_configs)
    process.drain_issue = Issue.MOUNT_START
    assert service.inspect(item.profile_id).state == MountState.DEGRADED
    process.drain_issue = Issue.NONE
    times = iter([0, 100])
    monkeypatch.setattr(
        "btclone.application.mounts.time.monotonic", lambda: next(times)
    )
    result = service.stop(item.profile_id, writers_closed=True)
    assert result.issue == Issue.TIMEOUT and service.active()
    process.dispose.assert_not_called()


def test_profile_source_ids_and_referenced_deletion(unit_configs, monkeypatch):
    service, item, process = mount_service(unit_configs)
    assert service.configurations.remote_referenced(item.config_id, item.remote_id)
    monkeypatch.setattr(
        service.remotes,
        "snapshot",
        lambda: (SimpleNamespace(config_id="other"), {}, ()),
    )
    with pytest.raises(OperationError, match="remote_stale"):
        service.save(item)
    monkeypatch.setattr(
        service.remotes,
        "snapshot",
        lambda: (
            SimpleNamespace(config_id=item.config_id),
            {},
            (SimpleNamespace(remote_id=item.remote_id),),
        ),
    )
    with pytest.raises(OperationError, match="mount_busy"):
        service.save(item)
    with pytest.raises(OperationError, match="mount_input"):
        service.profile("missing")


def test_mount_exit_policy_preserves_nonmount_cancellation():
    from btclone.ui.mount_controller import MountController

    service = SimpleNamespace(
        active=lambda: False,
        launch_pending=lambda: False,
        supervisor=SimpleNamespace(pending=lambda: False),
        cancel=threading.Event(),
    )
    owner = SimpleNamespace(busy=True, background=False, frame=MagicMock())
    ui = SimpleNamespace(
        service=service, owner=owner, starting=False, _=lambda text: text
    )
    assert MountController.request_exit(ui) is True
    assert not service.cancel.is_set()
    ui.starting = True
    assert MountController.request_exit(ui) is False
    assert service.cancel.is_set()
    owner.busy = False
    assert MountController.request_exit(ui) is True
