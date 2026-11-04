"""Real private SQLite and handle-based cleanup in disposable workspace roots."""

import os
import sqlite3
from contextlib import closing

import pytest
from legacy_installation_helpers import create_legacy_journal

from btclone.domain.installation import Dependency, InstallRecord
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.installation_store import InstallationStore
from btclone.infrastructure.owned_files import (
    dispose_leaf,
    held_directory,
    held_file,
)
from btclone.infrastructure.settings import SqliteSettings


def test_legacy_records_are_read_without_changing_journal_or_preferences(workspace):
    preferences = SqliteSettings(workspace)
    before = preferences.path.read_bytes()
    records = (
        InstallRecord(
            Dependency.RCLONE,
            "1.75.1",
            str(workspace / "rclone.exe"),
            "app_assisted",
            "a" * 64,
        ),
        InstallRecord(
            Dependency.WINFSP,
            "2.1.25156",
            str(workspace / "winfsp"),
            "shared",
            "b" * 64,
            "historical-boot",
        ),
    )
    path = create_legacy_journal(workspace, records=records, run_payload="not-json")
    journal_before = path.read_bytes()
    identity = path.stat()
    for _ in range(2):
        assert InstallationStore(workspace).records() == records
    assert path.read_bytes() == journal_before
    assert (path.stat().st_ino, path.stat().st_mtime_ns) == (
        identity.st_ino,
        identity.st_mtime_ns,
    )
    assert preferences.path.read_bytes() == before


def test_held_handles_reject_replacement_hardlinks_and_nonempty_delete(workspace):
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    directory = workspace / "held-artifacts"
    directory.mkdir()
    target = directory / "artifact.bin"
    target.write_bytes(b"original")
    with held_file(target):
        with pytest.raises(OSError):
            target.write_bytes(b"replacement")
        with pytest.raises(OSError):
            target.rename(directory / "moved")
    alias = directory / "alias"
    os.link(target, alias)
    with pytest.raises(OperationError):
        dispose_leaf(target)
    with pytest.raises(OperationError), held_file(target):
        pass
    with held_directory(directory), pytest.raises(OSError):
        directory.rename(directory.with_name("replaced"))
    with pytest.raises(OperationError):
        dispose_leaf(directory, directory=True)
    assert target.read_bytes() == alias.read_bytes() == b"original"


def test_legacy_reader_connection_cannot_modify_sqlite(workspace):
    path = create_legacy_journal(workspace)
    before = path.read_bytes()
    store = InstallationStore(workspace)
    with pytest.raises(OperationError) as failure, store._connection() as connection:
        connection.execute("INSERT INTO records VALUES('rclone','{}')")
    assert failure.value.issue == Issue.STATE_STORAGE
    assert store.records() == ()
    assert path.read_bytes() == before
    assert not path.with_name(path.name + "-journal").exists()


@pytest.mark.integration
def test_legacy_discovery_preserves_pending_runs_and_executable(
    workspace, external_rclone, monkeypatch
):
    import shutil
    import threading

    from btclone.infrastructure.dependencies import WindowsDependencies

    executable = workspace / "programs/rclone.exe"
    record = InstallRecord(
        Dependency.RCLONE, "legacy-version", str(executable), "app_assisted", "a" * 64
    )
    path = create_legacy_journal(
        workspace, records=(record,), run_payload='{"stage":"unknown","pid":1234}'
    )
    executable.parent.mkdir()
    shutil.copyfile(external_rclone, executable)
    staging = workspace / "legacy-staging"
    staging.mkdir()
    marker = staging / "keep-staging"
    marker.write_bytes(b"retained installer evidence")
    before = path.read_bytes()
    stat = executable.stat()
    legacy = InstallationStore(workspace)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.rclone_locations", lambda _: ()
    )
    probe = WindowsDependencies(threading.Event(), legacy)
    assert probe.candidates() == (str(executable),)
    assert probe.rclone(str(executable)).state.value == "ready"
    assert legacy.records() == (record,)
    assert path.read_bytes() == before
    assert executable.stat().st_mtime_ns == stat.st_mtime_ns
    assert marker.read_bytes() == b"retained installer evidence"


@pytest.mark.parametrize("existing_directory", [False, True])
def test_readonly_legacy_store_never_creates_a_database(workspace, existing_directory):
    if existing_directory:
        workspace.mkdir(parents=True)
    with pytest.raises(OperationError, match="state_storage"):
        InstallationStore(workspace)
    assert not (workspace / "dependency-installations.sqlite3").exists()
    assert workspace.exists() == existing_directory


@pytest.mark.parametrize("payload", ["not-json", "[]", "null", "{}"])
def test_invalid_discovery_record_is_preserved_and_reported(workspace, payload):
    path = create_legacy_journal(workspace)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("INSERT INTO records VALUES('rclone',?)", (payload,))
    before = path.read_bytes()
    store = InstallationStore(workspace)
    with pytest.raises(OperationError, match="state_storage"):
        store.records()
    assert path.read_bytes() == before


@pytest.mark.parametrize("kind", ["empty", "foreign", "future", "corrupt"])
def test_unrecognized_journals_are_rejected_without_initializing_them(workspace, kind):
    if kind == "empty":
        workspace.mkdir(parents=True)
        path = workspace / "dependency-installations.sqlite3"
        path.touch()
    else:
        path = create_legacy_journal(workspace)
        if kind == "corrupt":
            path.write_bytes(b"corrupt legacy journal canary")
        else:
            with closing(sqlite3.connect(path)) as connection:
                connection.execute(
                    "PRAGMA application_id=0"
                    if kind == "foreign"
                    else "PRAGMA user_version=99"
                )
    before = path.read_bytes()
    with pytest.raises(OperationError, match="state_storage"):
        InstallationStore(workspace)
    assert path.read_bytes() == before
