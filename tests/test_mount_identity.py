"""Fail-closed identity, migration and namespace checks for retained writes."""

from dataclasses import replace

import pytest
from test_mount_boundaries import mount_service, profile
from test_mount_launch_failures import arranged

from btclone.application.mount_identity import (
    cache_paths,
    fingerprint,
    require_recovery,
)
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.paths import prepare_directory


@pytest.mark.parametrize(
    "change",
    [
        "name",
        "root",
        "backend",
        "token",
        "unknown",
        "executable",
        "cwd",
        "environment",
        "profile",
    ],
)
def test_launch_fingerprint_rejects_changed_inputs(configs, monkeypatch, change):
    service, item, binding = arranged(configs, monkeypatch)
    context = service.configurations.context(binding)
    definitions = {
        "link": {"type": "alias", "remote": "disk:original"},
        "disk": {"type": "local", "token": "private-token"},
    }
    original = fingerprint(context, item, definitions, ("link", "disk"))
    lineage = ("link", "disk")
    if change == "name":
        definitions["renamed"] = definitions.pop("link")
        lineage = ("renamed", "disk")
    elif change == "root":
        definitions["link"]["remote"] = "disk:other"
    elif change == "backend":
        definitions["disk"]["type"] = "other"
    elif change in {"token", "unknown"}:
        definitions["disk"][change] = "changed"
    elif change == "executable":
        context = replace(context, executable_hash="b" * 64)
    elif change == "cwd":
        context = replace(context, binding=replace(binding, cwd=binding.cwd + "other"))
    elif change == "environment":
        context = replace(
            context, binding=replace(binding, location_context=(("HOME", "other"),))
        )
    else:
        item = replace(item, subpath="other")
    assert fingerprint(context, item, definitions, lineage) != original


def test_fingerprint_ignores_only_unrelated_and_description_changes(
    configs, monkeypatch
):
    service, item, binding = arranged(configs, monkeypatch)
    context = service.configurations.context(binding)
    definitions = {"disk": {"type": "local", "description": "before"}}
    original = fingerprint(context, item, definitions, ("disk",))
    definitions["disk"]["description"] = "after"
    definitions["unrelated"] = {"type": "local", "token": "new"}
    assert fingerprint(context, item, definitions, ("disk",)) == original


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        "",
        "relative",
        "C:\\outside",
        "x" * 4097,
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


def test_namespace_change_with_zero_counters_blocks_stop_and_retains_data(configs):
    service, item, process = mount_service(configs)
    marker = process.cache / "retained"
    marker.write_bytes(b"pending")
    assert service.inspect(item.profile_id).writes.clear
    original = process.call.side_effect

    def call(route, values=None):
        value = original(route, values)
        if route == "vfs/stats":
            value["diskCache"]["path"] = str(process.cache / "different")
        return value

    process.call.side_effect = call
    observed = service.inspect(item.profile_id)
    assert observed.issue == Issue.MOUNT_IDENTITY and not observed.writes.clear
    assert not service.stop(item.profile_id, writers_closed=True).writes.clear
    assert service.active() and service.store.previous(item.profile_id)
    process.dispose.assert_not_called()
    assert marker.read_bytes() == b"pending"


def test_legacy_migration_preserves_runs_and_refuses_to_guess_identity(
    configs, monkeypatch
):
    service, item, binding = arranged(configs, monkeypatch)
    service.store.launch(
        item.profile_id, item.target, "retained-cache", fingerprint="a" * 64
    )
    with service.store.connect() as connection:
        connection.execute("DROP TABLE run_identity")
        connection.execute("PRAGMA user_version=1")
    migrated = MountStore(service.store.path.parent)
    assert migrated.profiles() == (item,)
    assert migrated.previous(item.profile_id) == (item.target, "retained-cache")
    with migrated.connect() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
        assert not connection.execute("SELECT * FROM run_identity").fetchall()
    with pytest.raises(OperationError, match="mount_identity"):
        service.start(item.profile_id, recover=True)
    assert migrated.previous(item.profile_id) == (item.target, "retained-cache")


@pytest.mark.parametrize("bad", ["", "x" * 64, "a" * 65])
def test_invalid_identity_rolls_back_launch_intent(workspace, bad):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    with pytest.raises(OperationError, match="state_storage"):
        store.launch(item.profile_id, "Z:", "cache", fingerprint=bad)
    assert store.previous(item.profile_id) is None


def test_identity_checks_preserve_first_namespace_and_do_not_store_secrets(workspace):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", "cache", fingerprint="a" * 64)
    for value in ("", "b" * 64):
        with pytest.raises(OperationError, match="mount_identity"):
            store.require_identity(item.profile_id, value)
        with pytest.raises(OperationError, match="mount_identity"):
            store.launch(
                item.profile_id, "Z:", "cache", fingerprint=value, recover=True
            )
    store.verify_cache_paths(item.profile_id, ("original-data", "original-meta"))
    store.verify_cache_paths(item.profile_id, ("original-data", "original-meta"))
    with pytest.raises(OperationError, match="mount_identity"):
        store.verify_cache_paths(item.profile_id, ("other-data", "other-meta"))
    with store.connect() as connection:
        assert connection.execute(
            "SELECT fingerprint,paths FROM run_identity"
        ).fetchone() == ("a" * 64, '["original-data", "original-meta"]')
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
        '"' + "x" * 65537 + '"',
        b"[]",
        "[" * 2000 + "]" * 2000,
        '["' + "x" * 4097 + '", "meta"]',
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
    store.launch(item.profile_id, "Z:", str(workspace), fingerprint="a" * 64)
    with store.connect() as connection:
        connection.execute("UPDATE run_identity SET paths=?", (bad,))
    with pytest.raises(OperationError, match="mount_identity"):
        require_recovery(store, item.profile_id, "a" * 64, workspace)
    assert store.previous(item.profile_id) == ("Z:", str(workspace))
    with store.connect() as connection:
        assert connection.execute("SELECT paths FROM run_identity").fetchone() == (bad,)


@pytest.mark.parametrize("missing", ["data", "meta", "both", "outside"])
def test_missing_historical_namespace_blocks_before_recreation(workspace, missing):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", str(workspace), fingerprint="a" * 64)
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
        require_recovery(store, item.profile_id, "a" * 64, workspace)
    assert store.previous(item.profile_id) == ("Z:", str(workspace))


def test_long_unicode_paths_survive_the_bounded_json_round_trip(workspace):
    prepare_directory(workspace)
    store = MountStore(workspace)
    item = profile()
    store.save(item)
    store.launch(item.profile_id, "Z:", str(workspace), fingerprint="a" * 64)
    paths = ("C:\\cache\\data\\" + "ü" * 3000, "C:\\cache\\meta\\" + "ä" * 3000)
    store.verify_cache_paths(item.profile_id, paths)
    assert store.require_identity(item.profile_id, "a" * 64) == paths
