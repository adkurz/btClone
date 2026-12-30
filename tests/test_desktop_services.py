"""Desktop persistence and recoverable schema changes."""

import sqlite3
import threading
from contextlib import closing
from dataclasses import replace

import pytest

from btclone.application.services import PreferencesService
from btclone.domain.models import (
    Issue,
    Language,
    OperationError,
    QueuePreferences,
    SizeUnit,
)
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.settings import APPLICATION_ID, SqliteSettings
from btclone.infrastructure.transfer_queue_store import TransferQueueStore
from btclone.infrastructure.transfer_store import TransferStore


def test_v1_migration_keeps_original_backup_and_settings(workspace):
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    path = workspace / "settings.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, language TEXT, selected TEXT, revision INTEGER)"
        )
        db.execute("INSERT INTO settings VALUES(1, 'de', NULL, 17)")
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=1")
    store = SqliteSettings(workspace)
    saved = store.load()
    assert saved.language == Language.GERMAN and saved.revision == 17
    assert not saved.close_to_tray
    backups = list(workspace.glob("settings-v1-*.sqlite3"))
    assert len(backups) == 1
    with closing(sqlite3.connect(backups[0])) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("SELECT * FROM settings").fetchall() == [(1, "de", None, 17)]
    saved = store.save(replace(saved, close_to_tray=True))
    assert SqliteSettings(workspace).load() == saved
    assert list(workspace.glob("settings-v1-*.sqlite3")) == backups
    with pytest.raises(OperationError):
        store.save(replace(saved, close_to_tray="yes"))


def test_migration_backup_failure_preserves_v1(workspace, monkeypatch):
    test_v1_migration_keeps_original_backup_and_settings(workspace)
    backup = next(workspace.glob("settings-v1-*.sqlite3")).read_bytes()
    (workspace / "settings.sqlite3").write_bytes(backup)
    monkeypatch.setattr(
        "btclone.infrastructure.settings_migration.create_state_file",
        lambda *args: (_ for _ in ()).throw(OperationError(Issue.CONFIG_ACCESS)),
    )
    with pytest.raises(OperationError):
        SqliteSettings(workspace)
    assert (workspace / "settings.sqlite3").read_bytes() == backup


def test_preferences_save_conflict_preserves_current_state(workspace):
    store = SqliteSettings(workspace)
    service = PreferencesService(store, WindowsDependencies(threading.Event()))
    saved = service.desktop(Language.GERMAN, True, size_unit=SizeUnit.KB)
    assert saved == SqliteSettings(workspace).load()
    assert saved.close_to_tray and saved.size_unit == SizeUnit.KB
    newer = store.save(replace(saved, language=Language.ENGLISH))
    with pytest.raises(OperationError) as error:
        service.desktop(Language.GERMAN, False, size_unit=SizeUnit.GB)
    assert error.value.issue == Issue.STATE_STORAGE
    assert service.settings == saved
    assert store.load() == newer


def test_queue_preferences_use_only_the_settings_revision(workspace):
    settings = SqliteSettings(workspace)
    initial = settings.load()
    assert initial.queue_preferences == QueuePreferences()
    draft = replace(
        initial, close_to_tray=True, queue_preferences=QueuePreferences(True, False)
    )
    saved = settings.save(draft)
    assert SqliteSettings(workspace).load() == saved
    assert not (workspace / "transfers.sqlite3").exists()

    queue = TransferQueueStore(TransferStore(workspace))
    original = queue.load()
    paused = queue.save(original, replace(original, paused=True))
    with queue.store.connect() as db:
        assert {row[1] for row in db.execute("PRAGMA table_info(queue_settings)")} == {
            "id",
            "revision",
            "paused",
        }
    updated = settings.save(
        replace(saved, queue_preferences=QueuePreferences(False, True))
    )
    assert queue.load() == paused
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        settings.save(saved)
    assert settings.load() == updated
    assert queue.load() == paused


@pytest.mark.parametrize("column", ["queue_pause_on_error", "queue_auto_resume"])
def test_corrupt_queue_preference_is_not_treated_as_enabled(workspace, column):
    settings = SqliteSettings(workspace)
    with closing(sqlite3.connect(settings.path)) as db, db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute(f"UPDATE settings SET {column}=2")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        settings.load()


def test_migration_deadline_preserves_source(workspace, monkeypatch):
    from btclone.infrastructure.settings_migration import migrate

    test_v1_migration_keeps_original_backup_and_settings(workspace)
    path = workspace / "settings.sqlite3"
    before = next(workspace.glob("settings-v1-*.sqlite3")).read_bytes()
    path.write_bytes(before)
    times = iter((0, 4))
    monkeypatch.setattr(
        "btclone.infrastructure.settings_migration.time.monotonic", lambda: next(times)
    )
    with (
        closing(sqlite3.connect(path)) as connection,
        pytest.raises(OperationError),
    ):
        migrate(connection, path)
    assert path.read_bytes() == before
    assert list(workspace.glob("settings-v1-*.sqlite3"))


def test_partial_migration_rolls_back_and_retains_backup(workspace, monkeypatch):
    from btclone.infrastructure.settings_migration import migrate as original_migrate

    test_v1_migration_keeps_original_backup_and_settings(workspace)
    backup = next(workspace.glob("settings-v1-*.sqlite3")).read_bytes()
    path = workspace / "settings.sqlite3"
    path.write_bytes(backup)

    class FailingConnection:
        def __init__(self, connection):
            self.connection = connection

        def backup(self, destination, **kwargs):
            self.connection.backup(destination, **kwargs)

        def execute(self, statement):
            if "ADD COLUMN close_to_tray" in statement:
                raise sqlite3.OperationalError("injected migration failure")
            return self.connection.execute(statement)

    monkeypatch.setattr(
        "btclone.infrastructure.settings.migrate",
        lambda connection, path: original_migrate(FailingConnection(connection), path),
    )
    with pytest.raises(OperationError) as error:
        SqliteSettings(workspace)
    assert error.value.issue == Issue.STATE_STORAGE
    assert path.read_bytes() == backup
