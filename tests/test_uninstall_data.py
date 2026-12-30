"""Data-purge ownership, retained caches and retry behavior on disposable state."""

import sqlite3
import subprocess
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
import win32con
import win32file
from test_schedule_clock_recovery import restore_v1_schema
from transfer_link_helpers import junction, require_junction_traversal

from btclone.domain.configuration import (
    ConfigBackup,
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
    Observation,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.infrastructure import uninstall_data
from btclone.infrastructure.config_files import ENCRYPTED_HEADER, observe
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.mount_cache_removal import discard_profile_caches
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.paths import prepare_private_directory
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.uninstall_data import remove_user_data
from btclone.infrastructure.uninstall_inventory import cache_leaf
from btclone.infrastructure.user_data_access import user_data_access


@pytest.fixture
def roots(tmp_path, monkeypatch):
    # Retain real mutex behavior within this case, scoped to its disposable state.
    guard_id = f"test-{uuid4().hex}"
    monkeypatch.setattr(
        "btclone.infrastructure.user_data_access.user_sid", lambda: guard_id
    )
    state, private = tmp_path / "local" / "btClone", tmp_path / "roaming" / "btClone"
    for root in (state, private):
        root.mkdir(parents=True)
    return state, private


def _write(path: Path, contents: bytes = b"test data") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)
    return path


def _config_binding(path: Path, source=ConfigSourceMode.EXPLICIT_PATH) -> ConfigBinding:
    return ConfigBinding(
        str(uuid4()),
        source,
        str(path),
        str(path.parent),
        Observation(
            str(path),
            str(path),
            "0" * 64,
            "fixture",
            ConfigProtectionMode.PLAINTEXT,
            True,
            False,
        ),
    )


def _profile(root: Path | None = None) -> MountProfile:
    return MountProfile(
        str(uuid4()),
        str(uuid4()),
        str(uuid4()),
        "Test",
        cache_root=str(root) if root else "",
    )


def test_purge_deletes_pending_vfs_and_configs_in_appdata(roots, tmp_path, monkeypatch):
    state, private = roots
    managed = _write(private / f"{uuid4()}.conf")
    legacy = _write(private / "rclone.conf")
    unknown = _write(state / "unrelated.txt")
    unknown_roaming = _write(private / "external.txt")
    selected = _write(state / "config-runtime" / "selected.conf")
    binding = _config_binding(selected)
    config = ConfigRepository(state)
    config.save(binding, None)
    config_id = binding.config_id
    _write(state / "config-runtime" / "rc-disposable.auth")
    _write(state / "config-backups" / config_id / f"{uuid4()}.conf")
    activity = _write(state / "activity.jsonl.1")
    store = MountStore(state)
    default = _profile()
    store.save(default)
    pending = state / "mount-cache" / default.config_id / default.profile_id
    queued = _write(pending / "vfs" / "not-uploaded.txt")
    store.launch(default.profile_id, "X:", str(pending))
    custom = _profile(tmp_path / "custom")
    custom_root = Path(custom.cache_root)
    cache = custom_root / custom.config_id / custom.profile_id
    for directory in (custom_root, cache.parent, cache):
        prepare_private_directory(directory)
    old_data = _write(cache / "vfs" / "cached.txt")
    sibling = _write(cache.parent / "other-file.txt")
    store.save(custom)
    store.launch(custom.profile_id, "Y:", str(cache), remember_cache=True)
    store.stopped(custom.profile_id)
    store.delete(custom.profile_id)
    monkeypatch.setattr(
        WindowsCredentialStore,
        "delete",
        lambda *_: pytest.fail("Plaintext purge touched the vault"),
    )

    remove_user_data(state, private)

    assert all(
        not path.exists()
        for path in (
            managed,
            legacy,
            selected,
            activity,
            old_data,
            queued,
            cache,
            config.path,
            store.path,
        )
    )
    assert not (state / "config-runtime" / "rc-disposable.auth").exists()
    assert sibling.is_file() and unknown.is_file() and unknown_roaming.is_file()


def test_purge_removes_schedule_migration_backup_and_preserves_similar_files(roots):
    state, private = roots
    restore_v1_schema(ScheduleStore(state))
    migrated = ScheduleStore(state)
    (backup,) = state.glob("schedules-v1-*.sqlite3.backup")
    with migrated.connect() as db:
        db.execute("DROP INDEX active_schedule")
        db.execute(
            "CREATE UNIQUE INDEX single_active ON occurrences(active) WHERE active=1"
        )
        db.execute("PRAGMA user_version=2")
    migrated = ScheduleStore(state)
    (new_backup,) = state.glob("schedules-v2-to-v3-*.sqlite3.backup")
    unrelated = (
        _write(state / f"schedules-v1-{uuid4()}.sqlite3.backup"),
        _write(state / f"schedules-v2-{uuid4().hex}.sqlite3.backup"),
        _write(state / f"{backup.name}.old"),
        _write(private / backup.name),
    )

    remove_user_data(state, private)

    assert not backup.exists()
    assert not new_backup.exists()
    assert not migrated.path.exists()
    assert all(path.read_bytes() == b"test data" for path in unrelated)


def test_locked_cache_leaves_inventory_for_retry(roots):
    state, private = roots
    mounts = MountStore(state)
    config = ConfigRepository(state)
    pending = _write(state / "mount-cache" / "pending.dat")
    handle = win32file.CreateFile(
        str(pending), win32con.GENERIC_READ, 0, None, win32con.OPEN_EXISTING, 0, None
    )
    try:
        with pytest.raises(OperationError):
            remove_user_data(state, private)
        assert mounts.path.exists() and config.path.exists()
    finally:
        handle.Close()
    remove_user_data(state, private)
    assert not state.exists() and not private.exists()
    remove_user_data(state, private)


def test_purge_refuses_junction_in_owned_storage(roots, tmp_path):
    state, private = roots
    external = _write(tmp_path / "outside" / "canary.txt")
    junction = state / "mount-cache"
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(external.parent)],
        check=True,
        capture_output=True,
    )
    try:
        with pytest.raises(OperationError):
            remove_user_data(state, private)
        assert external.is_file()
    finally:
        junction.rmdir()


def test_application_and_purge_markers_exclude_each_other(roots):
    state, private = roots
    with user_data_access(), pytest.raises(OperationError):
        remove_user_data(state, private)
    with (
        user_data_access(removing=True),
        pytest.raises(OperationError),
        user_data_access(),
    ):
        pytest.fail("The application entered during removal")
    assert state.exists()


def test_two_purges_cannot_enter_together(roots):
    state, private = roots
    with user_data_access(removing=True), pytest.raises(OperationError):
        remove_user_data(state, private)
    assert state.is_dir() and private.is_dir()


@pytest.mark.parametrize(
    "corruption", ["foreign", "orphan", "mismatched-cache", "wrong-id"]
)
def test_uninstall_rejects_inconsistent_mount_inventory(roots, monkeypatch, corruption):
    state, private = roots
    store = MountStore(state)
    profile = _profile()
    store.save(profile)
    cache = state / "mount-cache" / profile.config_id / profile.profile_id
    store.launch(profile.profile_id, "X:", str(cache))
    retained = _write(cache / "pending.txt")
    with closing(sqlite3.connect(store.path)) as db, db:
        if corruption == "foreign":
            db.execute("PRAGMA application_id=0")
        elif corruption == "orphan":
            db.execute("DELETE FROM profiles")
        elif corruption == "wrong-id":
            db.execute("UPDATE profiles SET id=?", (str(uuid4()),))
        else:
            db.execute("UPDATE runs SET cache=?", (str(cache.with_name(str(uuid4()))),))
    monkeypatch.setattr(uninstall_data, "state_directory", lambda: state)
    monkeypatch.setattr(uninstall_data, "private_config_directory", lambda: private)
    assert uninstall_data.run() == 1
    assert store.path.is_file() and retained.read_bytes() == b"test data"


def test_uninstall_returns_success_without_creating_missing_state(roots, monkeypatch):
    state, private = roots
    state.rmdir()
    monkeypatch.setattr(uninstall_data, "state_directory", lambda: state)
    monkeypatch.setattr(uninstall_data, "private_config_directory", lambda: private)
    assert uninstall_data.run() == 0
    assert not state.exists() and not private.exists()


def test_purge_refuses_mismatched_credential_reference(roots):
    state, private = roots
    repository = ConfigRepository(state)
    reference = CredentialReference.new(str(uuid4()), "btClone")
    repository.retain_reference(reference)
    with repository.connect() as db:
        db.execute("UPDATE credentials SET service='unrelated'")
    with pytest.raises(OperationError, match=Issue.CLEANUP):
        remove_user_data(state, private)
    assert repository.path.is_file()


def test_uninstall_inventory_refuses_excess_credential_records(roots):
    from btclone.infrastructure.uninstall_inventory import configuration_inventory

    state, _ = roots
    repository = ConfigRepository(state)
    with repository.connect() as db:
        db.executemany(
            "INSERT INTO credentials VALUES (?,?)",
            ((f"fixture-{index}", "{}") for index in range(1001)),
        )
    with pytest.raises(OperationError, match=Issue.CLEANUP):
        configuration_inventory(state, "btClone")
    with repository.connect() as db:
        assert db.execute("SELECT count(*) FROM credentials").fetchone() == (1001,)


def test_purge_refuses_an_oversized_database(roots):
    from btclone.infrastructure.config_limits import CONFIG_SIZE_LIMIT

    state, private = roots
    database = state / "configurations.sqlite3"
    with database.open("wb") as stream:
        stream.truncate(CONFIG_SIZE_LIMIT + 1)
    with pytest.raises(OperationError, match=Issue.CLEANUP):
        remove_user_data(state, private)
    assert database.stat().st_size == CONFIG_SIZE_LIMIT + 1


def test_force_removal_without_a_profile_leaves_state_intact(roots):
    state, _ = roots
    store = MountStore(state)
    profile = _profile()
    store.save(profile)
    with pytest.raises(OperationError, match=Issue.MOUNT_CACHE_REMOVAL):
        discard_profile_caches(store, str(uuid4()), "X:")
    assert store.profiles() == (profile,)


def test_cache_leaf_rejects_overlong_and_ambiguous_paths(roots):
    state, _ = roots
    for invalid in ("x" * 4097, str(state / "padded " / str(uuid4()) / str(uuid4()))):
        with pytest.raises(OperationError, match=Issue.CLEANUP):
            cache_leaf(invalid)


def test_force_removal_scans_prior_default_binding_and_preserves_siblings(roots):
    state, _ = roots
    store = MountStore(state)
    old = _profile()
    store.save(old)
    previous = state / "mount-cache" / old.config_id / old.profile_id
    prepare_private_directory(previous.parent.parent)
    prepare_private_directory(previous.parent)
    prepare_private_directory(previous)
    _write(previous / "pending.txt")
    unrelated = _write(previous.parent.parent / "unrelated" / "keep.txt")
    uppercase = _write(
        previous.parent.parent / "AAAAAAAA-AAAA-4AAA-AAAA-AAAAAAAAAAAA" / "keep.txt"
    )
    current = replace(old, config_id=str(uuid4()))
    store.save(current)
    current_cache = previous.parent.parent / current.config_id / current.profile_id
    store.launch(current.profile_id, "X:", str(current_cache))
    discard_profile_caches(store, old.profile_id, str(state / "mount-point"))
    assert not previous.exists() and not store.profiles()
    assert unrelated.is_file() and uppercase.is_file()


def test_force_removal_refuses_a_cache_containing_the_mount_target(roots):
    state, _ = roots
    store = MountStore(state)
    profile = _profile()
    store.save(profile)
    cache = state / "mount-cache" / profile.config_id / profile.profile_id
    data = _write(cache / "keep.txt")
    store.launch(profile.profile_id, "X:", str(cache))
    with pytest.raises(OperationError, match=Issue.MOUNT_CACHE_REMOVAL):
        discard_profile_caches(store, profile.profile_id, str(cache / "target"))
    assert data.read_bytes() == b"test data" and store.profiles() == (profile,)


@pytest.mark.parametrize(
    "source", [ConfigSourceMode.EXPLICIT_PATH, ConfigSourceMode.RCLONE_DEFAULT]
)
def test_purge_deletes_selected_files_in_both_appdata_roots_and_ignores_old_journal(
    roots, source
):
    state, private = roots
    repository = ConfigRepository(state)
    active_path = _write(state / "my selected configuration.ini")
    other_path = _write(private / "custom-folder" / "previous.conf")
    old_work = _write(state / "config-runtime" / "legacy.conf")
    first = _config_binding(other_path, source)
    repository.save(first, None)
    repository.save(_config_binding(active_path, source), first)
    with repository.connect() as db:
        db.execute("CREATE TABLE pending (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("INSERT INTO pending VALUES (1, 'invalid legacy journal data')")

    remove_user_data(state, private)

    assert not active_path.exists()
    assert not other_path.exists()
    assert not old_work.exists()
    assert not repository.path.exists()


def test_purge_preserves_config_outside_appdata_even_inside_a_custom_cache(
    roots, tmp_path
):
    state, private = roots
    store = MountStore(state)
    profile = _profile(tmp_path / "custom")
    cache = Path(profile.cache_root) / profile.config_id / profile.profile_id
    for directory in (cache.parent.parent, cache.parent, cache):
        prepare_private_directory(directory)
    store.save(profile)
    store.launch(profile.profile_id, "X:", str(cache), remember_cache=True)
    external = _write(cache / "external.conf", b"external config")
    cached = _write(cache / "vfs" / "cached.txt")
    repository = ConfigRepository(state)
    backup = _write(state / "config-backups" / "fixture.conf")
    repository.add_backup(
        ConfigBackup(
            str(uuid4()),
            _config_binding(external),
            str(backup),
            "0" * 64,
            "2026-11-13T00:00:00+00:00",
        )
    )

    remove_user_data(state, private)

    assert external.read_bytes() == b"external config"
    assert not cached.exists() and not backup.exists()
    assert not repository.path.exists() and not store.path.exists()


def test_purge_does_not_delete_a_stale_observed_target_in_appdata(roots, tmp_path):
    state, private = roots
    previous = _write(state / "old-path.conf", b"unrelated file now")
    external = _write(tmp_path / "outside" / "external.conf", b"current config")
    binding = _config_binding(external)
    repository = ConfigRepository(state)
    repository.save(
        replace(
            binding, observation=replace(binding.observation, target=str(previous))
        ),
        None,
    )

    remove_user_data(state, private)

    assert external.read_bytes() == b"current config"
    assert previous.read_bytes() == b"unrelated file now"
    assert not repository.path.exists()


@pytest.mark.parametrize("action", ["clear", "force_remove", "purge"])
@pytest.mark.parametrize(
    "source", [ConfigSourceMode.EXPLICIT_PATH, ConfigSourceMode.RCLONE_DEFAULT]
)
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_cleanup_protects_retargeted_external_configuration(
    roots, tmp_path, action, source, mode
):
    state, private = roots
    store = MountStore(state)
    profile = _profile(tmp_path / "custom")
    cache = Path(profile.cache_root) / profile.config_id / profile.profile_id
    for directory in (cache.parent.parent, cache.parent, cache):
        prepare_private_directory(directory)
    store.save(profile)
    store.launch(profile.profile_id, "X:", str(cache), remember_cache=True)
    content = (
        ENCRYPTED_HEADER + b"\nopaque fixture\n"
        if mode == ConfigProtectionMode.ENCRYPTED
        else b"[fixture]\ntype = local\n"
    )
    previous = _write(tmp_path / "previous" / "external.conf", content)
    current = _write(cache / previous.name, content)
    payload = _write(cache / "vfs" / "pending.txt")
    repository = ConfigRepository(state)
    link = tmp_path / "chosen"
    selected = link / previous.name
    with junction(link, previous.parent):
        require_junction_traversal(selected)
        observation = observe(selected)
        assert Path(observation.target) == previous and observation.protection == mode
        repository.save(
            replace(_config_binding(selected, source), observation=observation),
            None,
        )

    with junction(link, cache):
        require_junction_traversal(selected)
        assert Path(observe(selected).target) == current
        if action == "purge":
            remove_user_data(state, private)
            assert not payload.exists()
            assert not repository.path.exists() and not store.path.exists()
        else:
            with pytest.raises(OperationError, match=Issue.MOUNT_CACHE_REMOVAL):
                discard_profile_caches(
                    store, profile.profile_id, "X:", keep_profile=action == "clear"
                )
            assert payload.read_bytes() == b"test data"
            assert store.profiles() == (profile,)
        assert selected.read_bytes() == current.read_bytes() == content
    assert previous.read_bytes() == content


@pytest.mark.parametrize("purge", [False, True])
def test_cleanup_refuses_an_unverifiable_configuration_target(roots, tmp_path, purge):
    state, private = roots
    store = MountStore(state)
    profile = _profile()
    store.save(profile)
    cache = state / "mount-cache" / profile.config_id / profile.profile_id
    for directory in (cache.parent.parent, cache.parent, cache):
        prepare_private_directory(directory)
    payload = _write(cache / "pending.txt")
    selected = tmp_path / "unavailable.conf"
    selected.mkdir()
    repository = ConfigRepository(state)
    repository.save(_config_binding(selected), None)
    if purge:
        with pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
            remove_user_data(state, private)
    else:
        with pytest.raises(OperationError, match=Issue.MOUNT_CACHE_REMOVAL):
            discard_profile_caches(store, profile.profile_id, "X:", keep_profile=True)
    assert payload.read_bytes() == b"test data"
    assert repository.active().path == str(selected)
    assert store.profiles() == (profile,)


@pytest.mark.integration
def test_real_purge_removes_exact_vault_reference(roots):
    state, private = roots
    namespace = f"btClone-test-{uuid4().hex}"
    config_id = str(uuid4())
    reference = CredentialReference.new(config_id, namespace)
    retained = CredentialReference.new(config_id, namespace)
    other = CredentialReference.new(config_id, namespace)
    repository = ConfigRepository(state)
    path = str(private / f"{config_id}.conf")
    repository.save(
        ConfigBinding(
            config_id,
            ConfigSourceMode.MANAGED_PRIVATE,
            path,
            str(private),
            Observation(
                path,
                path,
                "0" * 64,
                "fixture",
                ConfigProtectionMode.ENCRYPTED,
                True,
                True,
            ),
            reference,
        ),
        None,
    )
    repository.retain_reference(retained)
    vault = WindowsCredentialStore()
    try:
        vault.store(reference, "owned-test-password")
        vault.store(retained, "retained-test-password")
        vault.store(other, "unreferenced-test-password")
        remove_user_data(state, private, namespace=namespace)
        for removed in (reference, retained):
            with pytest.raises(OperationError) as exc:
                vault.retrieve(removed)
            assert exc.value.issue == Issue.CONFIG_LOCKED
        assert vault.retrieve(other) == "unreferenced-test-password"
        assert not state.exists()
    finally:
        vault.delete(other)
        vault.delete(retained)
        vault.delete(reference)
