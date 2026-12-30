import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from btclone.domain.models import Assessment, Language, OperationError, State
from btclone.infrastructure.paths import prepare_directory, state_directory
from btclone.infrastructure.settings import SqliteSettings


@pytest.mark.integration
def test_preferences_roundtrip_and_conflict(workspace):
    store = SqliteSettings(workspace)
    original = store.load()
    choice = Assessment(State.READY, path=r"C:\Tools\rclone.exe", version="1.75.1")
    saved = store.save(
        replace(
            original,
            language=Language.GERMAN,
            selected=choice,
            default_mount_parent=str(workspace / "Einbindungen"),
        )
    )
    assert SqliteSettings(workspace).load() == saved
    with pytest.raises(OperationError):
        store.save(original)
    assert store.load() == saved


def test_v7_upgrade_preserves_preferences_and_starts_without_a_mount_parent(workspace):
    store = SqliteSettings(workspace)
    saved = store.save(
        replace(store.load(), language=Language.GERMAN, close_to_tray=True)
    )
    with closing(sqlite3.connect(store.path)) as connection, connection:
        connection.execute("ALTER TABLE settings DROP COLUMN transfer_jobs")
        connection.execute("ALTER TABLE settings DROP COLUMN transfer_bandwidth")
        connection.execute("ALTER TABLE settings DROP COLUMN queue_pause_on_error")
        connection.execute("ALTER TABLE settings DROP COLUMN queue_auto_resume")
        connection.execute("ALTER TABLE settings DROP COLUMN default_mount_parent")
        connection.execute("PRAGMA user_version=7")
        original = connection.execute("SELECT * FROM settings").fetchone()

    assert SqliteSettings(workspace).load() == saved
    assert saved.default_mount_parent == ""
    (backup,) = workspace.glob("settings-v7-*.sqlite3")
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (7,)
        assert connection.execute("SELECT * FROM settings").fetchone() == original


@pytest.mark.parametrize(
    "payload", [b"not sqlite", b"SQLite format 3\x00" + b"X" * 512]
)
def test_corrupt_state_preserved(workspace, payload):
    prepare_directory(workspace)
    database = workspace / "settings.sqlite3"
    database.write_bytes(payload)
    with pytest.raises(OperationError):
        SqliteSettings(workspace)
    assert database.read_bytes() == payload


def test_foreign_and_future_schema_preserved(workspace):
    store = SqliteSettings(workspace)
    with closing(sqlite3.connect(store.path)) as connection, connection:
        connection.execute("PRAGMA user_version=99")
    before = store.path.read_bytes()
    with pytest.raises(OperationError):
        SqliteSettings(workspace)
    assert store.path.read_bytes() == before


def test_invalid_values_rejected(workspace):
    store = SqliteSettings(workspace)
    with closing(sqlite3.connect(store.path)) as connection, connection:
        connection.execute("UPDATE settings SET language='unknown'")
    with pytest.raises(OperationError):
        store.load()


def test_known_folder_ignores_environment(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", r"\\host\share")
    assert state_directory().is_absolute()
    assert not str(state_directory()).startswith("\\\\")
