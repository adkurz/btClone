"""Data-purge ownership, retained caches and retry behavior on disposable state."""

import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
import win32con
import win32file

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    ConfigSourceMode,
    CredentialReference,
    Observation,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.credentials import WindowsCredentialStore
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.paths import prepare_private_directory
from btclone.infrastructure.uninstall_data import remove_user_data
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


def _profile(root: Path | None = None) -> MountProfile:
    return MountProfile(
        str(uuid4()),
        str(uuid4()),
        str(uuid4()),
        "Test",
        cache_root=str(root) if root else "",
    )


def test_purge_deletes_pending_vfs_and_old_custom_leaves_preserving_external_files(
    roots, tmp_path, monkeypatch
):
    state, private = roots
    managed = _write(private / f"{uuid4()}.conf")
    legacy = _write(private / "rclone.conf")
    unknown = _write(state / "unrelated.txt")
    unknown_roaming = _write(private / "external.txt")
    external = _write(
        state / "config-runtime" / "external.conf", b"keep this configuration"
    )
    config_id = str(uuid4())
    config = ConfigRepository(state)
    config.save(
        ConfigBinding(
            config_id,
            ConfigSourceMode.EXPLICIT_PATH,
            str(external),
            str(state),
            Observation(
                str(external),
                str(external),
                "0" * 64,
                "fixture",
                ConfigProtectionMode.PLAINTEXT,
                True,
                False,
            ),
        ),
        None,
    )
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
            activity,
            old_data,
            queued,
            cache,
            config.path,
            store.path,
        )
    )
    assert external.read_bytes() == b"keep this configuration"
    assert not (state / "config-runtime" / "rc-disposable.auth").exists()
    assert sibling.is_file() and unknown.is_file() and unknown_roaming.is_file()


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


@pytest.mark.integration
def test_real_purge_removes_exact_vault_reference(roots):
    state, private = roots
    namespace = f"btClone-test-{uuid4().hex}"
    reference = CredentialReference.new(str(uuid4()), namespace)
    other = CredentialReference.new(str(uuid4()), namespace)
    repository = ConfigRepository(state)
    repository.retain_reference(reference)
    vault = WindowsCredentialStore()
    try:
        vault.store(reference, "owned-test-password")
        vault.store(other, "unreferenced-test-password")
        remove_user_data(state, private, namespace=namespace)
        with pytest.raises(OperationError) as exc:
            vault.retrieve(reference)
        assert exc.value.issue == Issue.CONFIG_LOCKED
        assert vault.retrieve(other) == "unreferenced-test-password"
        assert not state.exists()
    finally:
        vault.delete(other)
        vault.delete(reference)
