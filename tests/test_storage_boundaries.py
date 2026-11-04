"""Invalid metadata and storage failures preserve bytes and close owned resources."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pywintypes
import win32con
import win32security
from legacy_installation_helpers import create_legacy_journal
from native_faults import library

from btclone.domain.installation import Dependency, InstallRecord
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import (
    config_files,
    config_lock,
    owned_files,
    paths,
    settings,
)
from btclone.infrastructure.activity import history
from btclone.infrastructure.installation_store import InstallationStore


def assert_storage_error(operation):
    with pytest.raises(OperationError) as failure:
        operation()
    assert failure.value.issue == Issue.STATE_STORAGE


@pytest.mark.parametrize("fault", ["owner", "no_acl", "deny", "api"])
def test_existing_private_storage_policy_is_inspected_without_repermissioning(
    workspace, monkeypatch, fault
):
    paths.prepare_directory(workspace)
    before = workspace.stat()
    owner = win32security.ConvertStringSidToSid(paths.user_sid())
    system = win32security.ConvertStringSidToSid("S-1-5-18")
    acl = win32security.ACL()
    acl.AddAccessDeniedAce(win32security.ACL_REVISION, win32con.GENERIC_READ, owner)
    descriptor = SimpleNamespace(
        GetSecurityDescriptorOwner=lambda: system if fault == "owner" else owner,
        GetSecurityDescriptorDacl=lambda: None if fault == "no_acl" else acl,
    )

    def security(*args):
        if fault == "api":
            raise pywintypes.error(5, "Security", "private fixture")
        return descriptor

    monkeypatch.setattr(paths.win32security, "GetFileSecurity", security)
    assert_storage_error(lambda: paths.prepare_directory(workspace))
    assert workspace.stat().st_ino == before.st_ino


@pytest.mark.parametrize("private", [False, True])
def test_native_known_folder_failure_never_uses_environment_fallback(
    monkeypatch, private
):
    kernel = library(SHGetFolderPathW=lambda *args: -1)
    monkeypatch.setattr(paths.ctypes, "WinDLL", lambda *args, **kwargs: kernel)
    assert_storage_error(
        paths.private_config_directory if private else paths.state_directory
    )


def test_config_permission_inspection_and_missing_leaf_fail_closed(
    workspace, monkeypatch
):
    paths.prepare_directory(workspace)
    file = workspace / "source.conf"
    config_files.write_private(file, b"")
    original = file.read_bytes()
    for fault in ("owner", "empty", "null", "api"):
        with monkeypatch.context() as patch:
            owner = win32security.ConvertStringSidToSid(
                "S-1-5-18" if fault == "owner" else paths.user_sid()
            )
            descriptor = SimpleNamespace(
                GetSecurityDescriptorOwner=lambda owner=owner: owner,
                GetSecurityDescriptorDacl=lambda fault=fault: (
                    None if fault == "null" else win32security.ACL()
                ),
            )

            def security(*args, fault=fault, descriptor=descriptor):
                if fault == "api":
                    raise pywintypes.error(5, "Security", "fixture")
                return descriptor

            patch.setattr(config_files.win32security, "GetFileSecurity", security)
            if fault == "api":
                with pytest.raises(OperationError) as failure:
                    config_files.restricted(file)
                assert failure.value.issue == Issue.CONFIG_ACCESS
            else:
                assert not config_files.restricted(file)
    with pytest.raises(OperationError) as failure:
        config_files.target_path(workspace / "missing.conf")
    assert failure.value.issue == Issue.CONFIG_MISSING
    assert file.read_bytes() == original


def test_owned_storage_handles_reject_reparse_substitution_and_missing_files(
    workspace, monkeypatch
):
    paths.prepare_directory(workspace)
    original = owned_files.win32file.GetFileInformationByHandle

    def info(handle):
        values = list(original(handle))
        values[0] |= win32con.FILE_ATTRIBUTE_REPARSE_POINT
        return tuple(values)

    with monkeypatch.context() as patch:
        patch.setattr(owned_files.win32file, "GetFileInformationByHandle", info)
        with pytest.raises(OperationError), owned_files.held_directory(workspace):
            pytest.fail("Reparse identity must not be accepted")
    with pytest.raises(OperationError), owned_files.held_file(workspace / "missing"):
        pytest.fail("Missing identity must not be accepted")
    # Handles acquired before rejection must have been released.
    renamed = workspace.with_name(str(uuid4()))
    workspace.rename(renamed)
    renamed.rename(workspace)
    with pytest.raises(OperationError) as failure:
        owned_files.dispose_leaf(workspace, directory=True, expected_sha256="0" * 64)
    assert failure.value.issue == Issue.CLEANUP


def test_config_lease_invalid_identity_and_native_failure_never_enter_scope(
    monkeypatch,
):
    with pytest.raises(OperationError), config_lock.config_lease(str(uuid4()).upper()):
        pytest.fail("Noncanonical identity must not acquire a lock")

    def failed(*args):
        raise pywintypes.error(5, "Mutex", "fixture")

    monkeypatch.setattr(config_lock.win32event, "CreateMutex", failed)
    with (
        pytest.raises(OperationError) as failure,
        config_lock.config_lease(str(uuid4())),
    ):
        pytest.fail("Unavailable mutex must not enter protected workflow")
    assert failure.value.issue == Issue.CONFIG_ACCESS


@pytest.mark.parametrize(
    "payload",
    [
        "x" * 65537,
        json.dumps({"state": "ready", "issue": "none", "path": "relative.exe"}),
    ],
    ids=["oversized", "relative-path"],
)
def test_invalid_selected_executable_metadata_preserves_database(workspace, payload):
    store = settings.SqliteSettings(workspace)
    with closing(sqlite3.connect(store.path)) as connection, connection:
        connection.execute("UPDATE settings SET selected=?", (payload,))
    before = store.path.read_bytes()
    assert_storage_error(store.load)
    assert store.path.read_bytes() == before


def test_missing_preferences_and_pragma_failure_do_not_reset_state(
    workspace, monkeypatch
):
    store = settings.SqliteSettings(workspace)
    with closing(sqlite3.connect(store.path)) as connection, connection:
        connection.execute("DELETE FROM settings")
    before = store.path.read_bytes()
    assert_storage_error(store.load)
    closed = []

    def execute(*args):
        raise sqlite3.OperationalError("fixture failure")

    connection = SimpleNamespace(execute=execute, close=lambda: closed.append(True))
    monkeypatch.setattr(settings.sqlite3, "connect", lambda *args, **kwargs: connection)
    with pytest.raises(sqlite3.Error):
        store._connect()
    assert closed == [True]
    assert store.path.read_bytes() == before


def test_oversized_settings_and_failed_write_are_safe_storage_errors(
    workspace, monkeypatch
):
    store = settings.SqliteSettings(workspace)
    current = store.load()

    def failed(*args):
        raise sqlite3.OperationalError("private fixture error")

    monkeypatch.setattr(store, "_connect", failed)
    assert_storage_error(lambda: store.save(current))
    monkeypatch.undo()
    with store.path.open("r+b") as stream:
        stream.truncate(8 * 1024 * 1024 + 1)
    before = store.path.stat().st_size
    assert_storage_error(store.load)
    assert store.path.stat().st_size == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", 1),
        ("version", "x" * 32769),
        ("dependency", "unknown"),
        ("unexpected_field", "unused"),
    ],
    ids=[
        "wrong-type",
        "oversized-value",
        "unknown-dependency",
        "unknown-field",
    ],
)
def test_invalid_install_metadata_is_not_recovery_authority(workspace, field, value):
    path = create_legacy_journal(workspace)
    store = InstallationStore(workspace)
    payload = asdict(
        InstallRecord(
            Dependency.RCLONE,
            "1.75.1",
            str(workspace / "rclone.exe"),
            "external",
            "a" * 64,
        )
    )
    payload[field] = value
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(
            "INSERT INTO records VALUES('rclone',?)", (json.dumps(payload),)
        )
    before = store.path.read_bytes()
    assert_storage_error(store.records)
    assert store.path.read_bytes() == before


def test_install_metadata_record_bound_preserves_excess_rows(workspace):
    path = create_legacy_journal(workspace)
    store = InstallationStore(workspace)
    record = InstallRecord(
        Dependency.RCLONE, "1.75.1", str(workspace / "rclone.exe"), "external", "a" * 64
    )
    with closing(sqlite3.connect(path)) as connection, connection:
        for index in range(3):
            connection.execute(
                "INSERT INTO records VALUES(?,?)",
                (str(index), json.dumps(asdict(record))),
            )
    before = path.read_bytes()
    assert_storage_error(store.records)
    assert path.read_bytes() == before


def test_foreign_and_oversized_install_journal_are_preserved(workspace):
    path = create_legacy_journal(workspace)
    store = InstallationStore(workspace)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA user_version=99")
    before = store.path.read_bytes()
    assert_storage_error(lambda: InstallationStore(workspace))
    assert store.path.read_bytes() == before
    with store.path.open("r+b") as stream:
        stream.truncate(8 * 1024 * 1024 + 1)
    assert_storage_error(store.records)


def test_log_history_rejects_untrusted_records_without_displaying_them(workspace):
    paths.prepare_directory(workspace)
    assert history(workspace) == ()
    log = workspace / "activity.jsonl"
    log.write_text('[]\n{}\ninvalid\n{"code":"secret-token"}\n', encoding="utf-8")
    assert history(workspace) == ()
