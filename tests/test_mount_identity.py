"""Fail-closed identity, migration and namespace checks for retained writes."""

import pytest
from test_mount_boundaries import mount_service, profile
from test_mount_launch_failures import arranged

from btclone.application.mount_identity import (
    cache_paths,
    require_recovery,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.mount_store import _MAX_VFS_JSON, MountStore
from btclone.infrastructure.paths import prepare_directory


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        "",
        "relative",
        "C:\\outside",
        "x" * 32769,
        "C:\\bad\0path",
        "traversal",
        "duplicate",
        "duplicate-case",
    ],
)
def test_reported_cache_paths_reject_untrusted_namespaces(workspace, value):
    cache = workspace / "cache"
    data, meta = str(cache / "data"), str(cache / "meta")
    if value == "traversal":
        value = str(cache / ".." / "elsewhere")
    elif value == "duplicate":
        value = meta
    elif value == "duplicate-case":
        value = meta.upper()
    with pytest.raises(OperationError, match="mount_identity"):
        cache_paths({"diskCache": {"path": value, "pathMeta": meta}}, cache)
    assert cache_paths(
        {"diskCache": {"path": "\\\\?\\" + data, "pathMeta": meta}}, cache
    ) == (data, meta)


@pytest.mark.parametrize(
    "stats", [{}, {"diskCache": []}, {"diskCache": {"path": "C:\\cache"}}]
)
def test_missing_paths_never_authorize_clear_writes(stats, workspace):
    with pytest.raises(OperationError, match="mount_identity"):
        cache_paths(stats, workspace)


def test_namespace_change_with_zero_counters_retains_data_after_stop(
    unit_configs, monkeypatch
):
    service, item, process = mount_service(unit_configs)
    marker = process.cache / "retained"
    marker.write_bytes(b"pending")
    assert service.inspect(item.profile_id).writes.clear
    original = process.call.side_effect

    def call(route, values=None):
        if route == "core/quit":
            process.alive.return_value = False
            return {}
        value = original(route, values)
        if route == "vfs/stats":
            value["diskCache"]["path"] = str(process.cache / "different")
        return value

    process.call.side_effect = call
    monkeypatch.setattr("btclone.application.mounts.ready", lambda *args: False)
    monkeypatch.setattr(service.configurations, "reload", lambda: None)
    observed = service.inspect(item.profile_id)
    assert observed.issue == Issue.MOUNT_IDENTITY and not observed.writes.clear
    stopped = service.stop(item.profile_id, writers_closed=True)
    assert stopped.retained and not stopped.writes.clear
    assert not service.active() and service.store.previous(item.profile_id)
    process.dispose.assert_called_once_with()
    assert marker.read_bytes() == b"pending"


def test_legacy_migration_preserves_runs_and_allows_normal_resume(
    unit_configs, monkeypatch
):
    service, item, binding = arranged(unit_configs, monkeypatch)
    service.store.launch(item.profile_id, item.target, "retained-cache")
    with service.store.connect() as connection:
        connection.execute("DROP TABLE run_identity")
        connection.execute("PRAGMA user_version=1")
    migrated = MountStore(service.store.path.parent)
    assert migrated.profiles() == (item,)
    assert migrated.previous(item.profile_id) == (item.target, "retained-cache")
    with migrated.connect() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
        assert not connection.execute("SELECT * FROM run_identity").fetchall()
    assert migrated.recorded_cache_paths(item.profile_id) is None
    migrated.launch(item.profile_id, item.target, "retained-cache", recover=True)
    migrated.verify_cache_paths(item.profile_id, ("data", "metadata"))
    assert migrated.recorded_cache_paths(item.profile_id) == ("data", "metadata")
    assert migrated.previous(item.profile_id) == (item.target, "retained-cache")


@pytest.mark.parametrize("old_hash", ["", "a" * 64, b"obsolete-corrupt-value"])
def test_old_launch_fingerprint_does_not_restrict_recovery(workspace, old_hash):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", "cache")
    with store.connect() as connection:
        connection.execute("UPDATE run_identity SET fingerprint=?", (old_hash,))
    store.launch(item.profile_id, "Z:", "cache", recover=True)
    assert store.previous(item.profile_id) == ("Z:", "cache")


def test_cache_observations_preserve_first_namespace(workspace):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", "cache")
    assert store.recorded_cache_paths(item.profile_id) is None
    store.verify_cache_paths(item.profile_id, ("original-data", "original-meta"))
    store.verify_cache_paths(item.profile_id, ("original-data", "original-meta"))
    with pytest.raises(OperationError, match="mount_identity"):
        store.verify_cache_paths(item.profile_id, ("other-data", "other-meta"))
    with store.connect() as connection:
        assert connection.execute(
            "SELECT fingerprint,paths FROM run_identity"
        ).fetchone() == ("", '["original-data", "original-meta"]')
    store.stopped(item.profile_id)
    with pytest.raises(OperationError, match="mount_identity"):
        store.verify_cache_paths(item.profile_id, ("original-data", "original-meta"))


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        "[]",
        '["one"]',
        "[1, 2]",
        '"text"',
        '"' + "x" * _MAX_VFS_JSON + '"',
        b"[]",
        "[" * 2000 + "]" * 2000,
        '["' + "x" * 32769 + '", "meta"]',
    ],
    ids=[
        "malformed",
        "empty",
        "one-path",
        "numbers",
        "scalar",
        "oversized",
        "blob",
        "recursive",
        "long-path",
    ],
)
def test_corrupt_namespace_cannot_be_adopted(workspace, bad):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", str(workspace))
    with store.connect() as connection:
        connection.execute("UPDATE run_identity SET paths=?", (bad,))
    with pytest.raises(OperationError, match="mount_identity"):
        require_recovery(store, item.profile_id, workspace)
    assert store.previous(item.profile_id) == ("Z:", str(workspace))
    with store.connect() as connection:
        assert connection.execute("SELECT paths FROM run_identity").fetchone() == (bad,)


@pytest.mark.parametrize("missing", ["data", "meta", "both", "outside"])
def test_missing_historical_namespace_blocks_before_recreation(workspace, missing):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", str(workspace))
    data, meta = workspace / "data", workspace / "meta"
    if missing not in {"data", "both"}:
        data.mkdir()
    if missing not in {"meta", "both"}:
        meta.mkdir()
    if missing == "outside":
        data = workspace.parent
    paths = str(data), str(meta)
    store.verify_cache_paths(item.profile_id, paths)
    with pytest.raises(OperationError, match="mount_identity"):
        require_recovery(store, item.profile_id, workspace)
    assert store.previous(item.profile_id) == ("Z:", str(workspace))


def test_long_unicode_paths_survive_the_bounded_json_round_trip(workspace):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", str(workspace))
    paths = ("C:\\cache\\data\\" + "ü" * 3000, "C:\\cache\\meta\\" + "ä" * 3000)
    store.verify_cache_paths(item.profile_id, paths)
    assert store.recorded_cache_paths(item.profile_id) == paths
