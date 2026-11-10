"""Native appearance persistence and recoverable upgrades of existing state."""

import json
import sqlite3
import threading
from contextlib import closing
from dataclasses import asdict, replace

import pytest

from btclone.application.services import PreferencesService
from btclone.domain.models import (
    Appearance,
    Assessment,
    Issue,
    Language,
    NotificationMode,
    OperationError,
    SizeUnit,
    State,
)
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.settings import APPLICATION_ID, SqliteSettings


@pytest.fixture
def legacy_v5(workspace):
    prepare_directory(workspace)
    path = workspace / "settings.sqlite3"
    selected = Assessment(State.READY, path=r"C:\Tools\rclone.exe", version="1.75.2")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, language TEXT, selected TEXT, "
            "revision INTEGER, login_startup INTEGER, close_to_tray INTEGER, "
            "toggle_window_hotkey TEXT, size_unit TEXT, notifications TEXT)"
        )
        db.execute(
            "INSERT INTO settings VALUES(1,'de',?,42,1,1,'CTRL+ALT+F23','gb','quiet')",
            (json.dumps(asdict(selected)),),
        )
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=5")
        original = db.execute("SELECT * FROM settings").fetchall()
    return path, selected, original


def test_v5_upgrade_preserves_other_settings_and_original_backup(legacy_v5):
    path, selected, original = legacy_v5
    store = SqliteSettings(path.parent)
    saved = store.load()
    assert saved.appearance == Appearance.SYSTEM
    assert saved.selected == selected and saved.revision == 42
    assert saved.language == Language.GERMAN and saved.size_unit == SizeUnit.GB
    assert saved.close_to_tray
    assert saved.toggle_window_hotkey == "CTRL+ALT+F23"
    assert saved.notifications == NotificationMode.QUIET
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (8,)
    backup = next(path.parent.glob("settings-v5-*.sqlite3"))
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (5,)
        assert db.execute("SELECT * FROM settings").fetchall() == original
    assert SqliteSettings(path.parent).load() == saved
    assert len(list(path.parent.glob("settings-v5-*.sqlite3"))) == 1


def test_v6_upgrade_retires_startup_preference_and_keeps_original(legacy_v5):
    path, selected, _ = legacy_v5
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("ALTER TABLE settings ADD COLUMN appearance TEXT DEFAULT 'dark'")
        db.execute("PRAGMA user_version=6")
        original = db.execute("SELECT * FROM settings").fetchone()

    saved = SqliteSettings(path.parent).load()
    assert saved.selected == selected and saved.revision == 42
    assert saved.close_to_tray and saved.appearance == Appearance.DARK
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (8,)
        assert "login_startup" not in {
            row[1] for row in db.execute("PRAGMA table_info(settings)")
        }
    backup = next(path.parent.glob("settings-v6-*.sqlite3"))
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (6,)
        assert db.execute("SELECT * FROM settings").fetchone() == original
    assert SqliteSettings(path.parent).load() == saved


@pytest.mark.parametrize("failure", ["backup", "schema"])
def test_failed_v5_upgrade_preserves_original(legacy_v5, monkeypatch, failure):
    from btclone.infrastructure.settings_migration import migrate

    path, _, _ = legacy_v5
    original = path.read_bytes()
    if failure == "backup":

        def fail_backup(*args):
            raise OperationError(Issue.CONFIG_ACCESS)

        monkeypatch.setattr(
            "btclone.infrastructure.settings_migration.create_state_file", fail_backup
        )
    else:

        class FailingConnection:
            def __init__(self, connection):
                self.connection = connection

            def backup(self, destination, **kwargs):
                self.connection.backup(destination, **kwargs)

            def execute(self, sql):
                if "PRAGMA user_version=8" in sql:
                    raise sqlite3.OperationalError("injected failure after ALTER")
                return self.connection.execute(sql)

        monkeypatch.setattr(
            "btclone.infrastructure.settings.migrate",
            lambda connection, path: migrate(FailingConnection(connection), path),
        )
    with pytest.raises(OperationError) as error:
        SqliteSettings(path.parent)
    assert error.value.issue == Issue.STATE_STORAGE
    assert path.read_bytes() == original


@pytest.mark.parametrize("appearance", list(Appearance))
def test_service_persists_appearance_and_retains_it_on_other_changes(
    workspace, appearance
):
    service = PreferencesService(
        SqliteSettings(workspace), WindowsDependencies(threading.Event())
    )
    assert service.settings.appearance == Appearance.SYSTEM
    saved = service.desktop(Language.GERMAN, True, appearance=appearance)
    assert saved.appearance == appearance and SqliteSettings(workspace).load() == saved
    assert service.language(Language.ENGLISH).appearance == appearance
    assert service.desktop(Language.ENGLISH, False).appearance == appearance
    with pytest.raises(OperationError):
        service.store.save(saved)


@pytest.mark.parametrize("value", ["sepia", "dark", None])
def test_invalid_appearance_save_preserves_state(workspace, value):
    store = SqliteSettings(workspace)
    original = store.load()
    with pytest.raises(OperationError):
        store.save(replace(original, appearance=value))
    assert store.load() == original


def test_invalid_stored_appearance_requires_recovery(workspace):
    store = SqliteSettings(workspace)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute("UPDATE settings SET appearance='sepia'")
    before = store.path.read_bytes()
    with pytest.raises(OperationError):
        store.load()
    assert store.path.read_bytes() == before
