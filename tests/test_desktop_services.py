"""Desktop persistence, native registry ownership and recoverable schema changes."""

import sqlite3
import sys
import threading
import winreg
from contextlib import closing, suppress
from dataclasses import replace
from uuid import uuid4

import pytest

from btclone.application.services import PreferencesService
from btclone.domain.models import Issue, Language, OperationError, SizeUnit
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.settings import APPLICATION_ID, SqliteSettings
from btclone.infrastructure.startup import RUN_KEY, WindowsLoginStartup, login_command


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
    assert not saved.login_startup and not saved.close_to_tray
    backups = list(workspace.glob("settings-v1-*.sqlite3"))
    assert len(backups) == 1
    with closing(sqlite3.connect(backups[0])) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("SELECT * FROM settings").fetchall() == [(1, "de", None, 17)]
    saved = store.save(replace(saved, login_startup=True, close_to_tray=True))
    assert SqliteSettings(workspace).load() == saved
    assert list(workspace.glob("settings-v1-*.sqlite3")) == backups
    with pytest.raises(OperationError):
        store.save(replace(saved, login_startup="yes"))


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


@pytest.mark.integration
def test_real_run_value_is_scoped_quoted_and_reversible(workspace):
    registration = WindowsLoginStartup(workspace)
    registration.name = "btClone-test-" + uuid4().hex
    neighbor = registration.name + "-preserve"
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, neighbor, 0, winreg.REG_SZ, "not-a-launch-command")
    try:
        assert not registration.enabled()
        registration.set_enabled(True)
        assert registration.enabled()
        assert '--login --state-dir "' in registration.command
        assert "pythonw.exe" in registration.command
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            assert winreg.QueryValueEx(key, neighbor)[0] == "not-a-launch-command"
        registration.set_enabled(False)
        registration.set_enabled(False)
        assert not registration.enabled()
        with pytest.raises(OperationError):
            registration.set_enabled(1)
    finally:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE
        ) as key:
            for name in (registration.name, neighbor):
                with suppress(FileNotFoundError):
                    winreg.DeleteValue(key, name)


def test_startup_failures_and_frozen_command(workspace, monkeypatch):
    registration = WindowsLoginStartup(workspace)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert login_command(workspace).startswith('"' + sys.executable + '"')
    with pytest.raises(OperationError):
        login_command(workspace / ("x" * 260))
    monkeypatch.setattr(
        "btclone.infrastructure.startup.winreg.OpenKey",
        lambda *args: (_ for _ in ()).throw(PermissionError()),
    )
    with pytest.raises(OperationError) as error:
        registration.enabled()
    assert error.value.issue == Issue.LOGIN_STARTUP
    monkeypatch.setattr(
        "btclone.infrastructure.startup.winreg.CreateKeyEx",
        lambda *args, **kwargs: (_ for _ in ()).throw(PermissionError()),
    )
    with pytest.raises(OperationError):
        registration.set_enabled(True)


def test_startup_rejects_missing_executable_and_failed_readback(workspace, monkeypatch):
    from contextlib import nullcontext

    registration = WindowsLoginStartup(workspace)
    monkeypatch.setattr(sys, "executable", str(workspace / "missing.exe"))
    with pytest.raises(OperationError):
        login_command(workspace)
    monkeypatch.setattr(
        "btclone.infrastructure.startup.winreg.CreateKeyEx",
        lambda *args, **kwargs: nullcontext(object()),
    )
    monkeypatch.setattr(
        "btclone.infrastructure.startup.winreg.SetValueEx", lambda *args: None
    )
    monkeypatch.setattr(registration, "enabled", lambda: False)
    # Supply a short command so this test specifically reaches readback failure.
    monkeypatch.setattr(
        "btclone.infrastructure.startup.login_command", lambda directory: "test-only"
    )
    with pytest.raises(OperationError) as error:
        registration.set_enabled(True)
    assert error.value.issue == Issue.LOGIN_STARTUP


def test_preferences_compensate_registry_failure_and_conflict(workspace):
    store = SqliteSettings(workspace)
    service = PreferencesService(store, WindowsDependencies(threading.Event()))

    class Registration:
        active = False
        fail = False

        def enabled(self):
            return self.active

        def set_enabled(self, enabled):
            self.active = enabled
            if self.fail and enabled:
                raise OperationError(Issue.LOGIN_STARTUP)

    registration = Registration()
    registration.fail = True
    with pytest.raises(OperationError):
        service.desktop(
            Language.GERMAN, True, True, registration, size_unit=SizeUnit.GB
        )
    assert not registration.active
    assert not store.load().login_startup
    assert store.load().language == Language.SYSTEM
    assert store.load().size_unit == service.settings.size_unit == SizeUnit.AUTOMATIC
    registration.fail = False
    saved = service.desktop(
        Language.GERMAN, True, True, registration, size_unit=SizeUnit.KB
    )
    assert registration.active and saved == SqliteSettings(workspace).load()
    assert saved.login_startup and saved.close_to_tray
    assert saved.size_unit == SizeUnit.KB
    store.save(replace(saved, language=Language.ENGLISH))
    with pytest.raises(OperationError):
        service.desktop(Language.GERMAN, False, False, registration)
    assert registration.active
    with pytest.raises(OperationError):
        service.desktop(Language.ENGLISH, True, False, None)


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
