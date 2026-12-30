"""Ordinary metadata accepts user storage; sensitive writes retain their policy."""

import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import win32security
from transfer_link_helpers import junction, require_junction_traversal

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import paths
from btclone.infrastructure.activity import activity_logger, history, record
from btclone.infrastructure.config_files import restricted, write_private
from btclone.infrastructure.config_repository import ConfigRepository
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.transfer_store import TransferStore

STORES = (SqliteSettings, ConfigRepository, MountStore, TransferStore, ScheduleStore)


def deny_security_probes(monkeypatch):
    unexpected = MagicMock(
        side_effect=AssertionError("Ordinary state queried security")
    )
    for module, name in (
        (paths.win32api, "GetVolumeInformation"),
        (paths.win32api, "GetFileAttributes"),
        (paths.win32security, "GetFileSecurity"),
    ):
        monkeypatch.setattr(module, name, unexpected)
    return unexpected


@pytest.mark.parametrize("store_type", STORES, ids=lambda cls: cls.__name__)
def test_metadata_initialization_and_reopen_without_security_probes(
    tmp_path, monkeypatch, store_type
):
    unexpected = deny_security_probes(monkeypatch)
    directory = tmp_path / "ordinary"
    store = store_type(directory)
    original = store.path.read_bytes()
    assert store_type(directory).path.read_bytes() == original
    unexpected.assert_not_called()


@pytest.mark.parametrize("store_type", STORES, ids=lambda cls: cls.__name__)
def test_metadata_works_through_a_chosen_directory_junction(tmp_path, store_type):
    target = tmp_path / "actual"
    target.mkdir()

    def permissions():
        descriptor = win32security.GetFileSecurity(
            str(target), win32security.DACL_SECURITY_INFORMATION
        )
        return win32security.ConvertSecurityDescriptorToStringSecurityDescriptor(
            descriptor,
            win32security.SDDL_REVISION_1,
            win32security.DACL_SECURITY_INFORMATION,
        )

    before = permissions()
    with junction(tmp_path / "chosen", target) as directory:
        require_junction_traversal(directory)
        store = store_type(directory / "data")
        assert store.path.is_file()
        assert (
            store_type(directory / "data").path.read_bytes() == store.path.read_bytes()
        )
    after = permissions()
    assert before == after
    assert (target / "data" / store.path.name).is_file()


def test_activity_and_unused_preview_cleanup_need_no_private_storage(
    tmp_path, monkeypatch
):
    unexpected = deny_security_probes(monkeypatch)
    logger = activity_logger(tmp_path)
    try:
        event = record(logger, "startup")
        assert history(tmp_path) == (event,)
        PreviewCatalog.cleanup(tmp_path)
        assert not (tmp_path / "transfer-previews").exists()
    finally:
        for handler in logger.handlers:
            handler.close()
    unexpected.assert_not_called()


def test_nonsecret_migration_copies_do_not_require_private_filesystem(
    tmp_path, monkeypatch
):
    # All three migration adapters reserve their SQLite copy with this helper.
    unexpected = deny_security_probes(monkeypatch)
    backup = tmp_path / "migration.sqlite3"
    paths.create_state_file(backup)
    backup.write_bytes(b"retained database")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        paths.create_state_file(backup)
    assert backup.read_bytes() == b"retained database"
    unexpected.assert_not_called()


@pytest.mark.parametrize("fault", [PermissionError, NotADirectoryError, OSError])
def test_unusable_directory_reports_storage_error_without_changing_bytes(
    tmp_path, monkeypatch, fault
):
    marker = tmp_path / "preserved"
    marker.write_bytes(b"keep")
    original = Path.mkdir

    def failed(path, *args, **kwargs):
        if path == tmp_path:
            raise fault("private fixture")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", failed)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        paths.prepare_directory(tmp_path)
    assert marker.read_bytes() == b"keep"


@pytest.mark.parametrize("sensitive", [False, True])
def test_sensitive_storage_refuses_non_acl_volume_before_creation(
    tmp_path, monkeypatch, sensitive
):
    monkeypatch.setattr(
        paths.win32api, "GetVolumeInformation", lambda path: ("", 0, 255, 0, "exFAT")
    )
    path = tmp_path / ("secret.conf" if sensitive else "private")
    with pytest.raises(OperationError, match=Issue.PRIVATE_STORAGE):
        if sensitive:
            write_private(path, b"secret-canary")
        else:
            paths.prepare_private_directory(path)
    assert not path.exists()
    paths.prepare_directory(tmp_path / "ordinary")


def test_private_policy_checks_capability_instead_of_filesystem_name(
    tmp_path, monkeypatch
):
    original = paths.win32api.GetVolumeInformation

    def volume(path):
        values = list(original(path))
        values[4] = "ACL-capable-fixture"
        return tuple(values)

    monkeypatch.setattr(paths.win32api, "GetVolumeInformation", volume)
    directory = tmp_path / "private"
    paths.prepare_private_directory(directory)
    assert restricted(directory)
    path = directory / "config.conf"
    write_private(path, b"[local]\ntype = local\n")
    assert restricted(path)


def test_sensitive_directory_link_is_refused_at_sensitive_operation(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    with (
        junction(tmp_path / "chosen", target) as link,
        pytest.raises(OperationError, match=Issue.STATE_STORAGE),
    ):
        paths.prepare_private_directory(link / "private")
    assert not tuple(target.iterdir())


@pytest.mark.parametrize(
    "store_type,setup,pattern",
    [
        (
            SqliteSettings,
            (
                "ALTER TABLE settings DROP COLUMN transfer_jobs",
                "ALTER TABLE settings DROP COLUMN transfer_bandwidth",
                "ALTER TABLE settings DROP COLUMN queue_pause_on_error",
                "ALTER TABLE settings DROP COLUMN queue_auto_resume",
                "ALTER TABLE settings DROP COLUMN default_mount_parent",
                "ALTER TABLE settings ADD COLUMN login_startup INTEGER NOT NULL DEFAULT 0 CHECK(login_startup IN (0,1))",
                "PRAGMA user_version=6",
            ),
            "settings-v6-*.sqlite3",
        ),
        (
            TransferStore,
            ("DROP INDEX history_profile", "PRAGMA user_version=1"),
            "transfers-v1-*.sqlite3.backup",
        ),
        (
            ConfigRepository,
            ("DROP TABLE remotes", "PRAGMA user_version=1"),
            "configurations-v1-*.sqlite3.backup",
        ),
    ],
)
def test_metadata_migrations_preserve_readable_original_without_private_storage(
    tmp_path, monkeypatch, store_type, setup, pattern
):
    store = store_type(tmp_path)
    with closing(sqlite3.connect(store.path)) as db, db:
        for statement in setup:
            db.execute(statement)
    unexpected = deny_security_probes(monkeypatch)
    reopened = store_type(tmp_path)
    backups = tuple(tmp_path.glob(pattern))
    assert len(backups) == 1
    for path in (reopened.path, backups[0]):
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    unexpected.assert_not_called()


def test_state_root_aliases_share_the_confirmed_path(tmp_path):
    (tmp_path / "parent").mkdir()
    target = paths.resolve_state_directory(tmp_path / "state")
    alias = tmp_path / "parent" / ".." / "state"
    assert paths.resolve_state_directory(alias) == target


def test_state_root_resolution_failure_is_a_storage_error(tmp_path, monkeypatch):
    def failed(*args, **kwargs):
        raise OSError("private fixture")

    monkeypatch.setattr(Path, "resolve", failed)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        paths.resolve_state_directory(tmp_path)
