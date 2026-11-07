"""Size-unit persistence, original-state backups and failed migration safety."""

import json
import sqlite3
import threading
from contextlib import closing
from dataclasses import asdict, replace

import pytest

from btclone.application.services import PreferencesService
from btclone.domain.models import (
    Assessment,
    Issue,
    Language,
    OperationError,
    SizeUnit,
    State,
)
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.settings import APPLICATION_ID, SqliteSettings


@pytest.fixture
def legacy_v3(workspace):
    prepare_directory(workspace)
    path = workspace / "settings.sqlite3"
    selected = Assessment(State.READY, path=r"C:\Tools\rclone.exe", version="1.75.2")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, language TEXT, selected TEXT, "
            "revision INTEGER, login_startup INTEGER, close_to_tray INTEGER, toggle_window_hotkey TEXT)"
        )
        db.execute(
            "INSERT INTO settings VALUES(1, 'de', ?, 23, 1, 1, 'CTRL+ALT+F23')",
            (json.dumps(asdict(selected)),),
        )
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=3")
    return path, selected


def test_v3_upgrade_preserves_every_saved_value_and_original_backup(legacy_v3):
    path, selected = legacy_v3
    store = SqliteSettings(path.parent)
    saved = store.load()
    assert saved.language == Language.GERMAN and saved.revision == 23
    assert saved.login_startup and saved.close_to_tray
    assert saved.toggle_window_hotkey == "CTRL+ALT+F23" and saved.selected == selected
    assert saved.size_unit == SizeUnit.AUTOMATIC
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (6,)
    backup = next(path.parent.glob("settings-v3-*.sqlite3"))
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (3,)
        assert db.execute("SELECT * FROM settings").fetchall() == [
            (1, "de", json.dumps(asdict(selected)), 23, 1, 1, "CTRL+ALT+F23")
        ]
    assert SqliteSettings(path.parent).load() == saved
    assert len(list(path.parent.glob("settings-v3-*.sqlite3"))) == 1


@pytest.mark.parametrize("failure", ["backup", "schema"])
def test_v3_failed_migration_preserves_original(legacy_v3, monkeypatch, failure):
    from btclone.infrastructure.settings_migration import migrate

    path, _ = legacy_v3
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
                if "PRAGMA user_version=6" in sql:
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
    if failure == "schema":
        with closing(
            sqlite3.connect(next(path.parent.glob("settings-v3-*.sqlite3")))
        ) as db:
            assert db.execute("PRAGMA user_version").fetchone() == (3,)


@pytest.mark.parametrize("unit", list(SizeUnit))
def test_service_saves_unit_and_retains_it_on_other_preference_changes(workspace, unit):
    service = PreferencesService(
        SqliteSettings(workspace), WindowsDependencies(threading.Event())
    )
    assert service.settings.size_unit == SizeUnit.AUTOMATIC
    saved = service.desktop(Language.GERMAN, False, True, None, size_unit=unit)
    assert saved.size_unit == unit and SqliteSettings(workspace).load() == saved
    assert service.language(Language.ENGLISH).size_unit == unit
    assert service.desktop(Language.ENGLISH, False, False, None).size_unit == unit
    assert SqliteSettings(workspace).load().size_unit == unit
    with pytest.raises(OperationError):
        service.store.save(saved)


@pytest.mark.parametrize("value", ["bogus", "mb", None])
def test_invalid_unit_save_preserves_state(workspace, value):
    store = SqliteSettings(workspace)
    original = store.load()
    with pytest.raises(OperationError):
        store.save(replace(original, size_unit=value))
    assert store.load() == original


def test_invalid_persisted_unit_is_not_silently_reset(workspace):
    store = SqliteSettings(workspace)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute("UPDATE settings SET size_unit='invalid'")
    original = store.path.read_bytes()
    with pytest.raises(OperationError):
        store.load()
    with pytest.raises(OperationError):
        SqliteSettings(workspace)
    assert store.path.read_bytes() == original
