"""Shortcut validation and durable, recoverable settings upgrades."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, replace

import pytest

from btclone.domain.hotkeys import DEFAULT_TOGGLE_HOTKEY, Hotkey
from btclone.domain.models import Assessment, Issue, Language, OperationError, State
from btclone.infrastructure.settings import APPLICATION_ID, SqliteSettings


@pytest.mark.parametrize(
    "value, canonical",
    [
        ("alt + strg + umschalt + c", DEFAULT_TOGGLE_HOTKEY),
        ("Ctrl+F24", "CTRL+F24"),
        ("WIN+VK_BA", "WIN+VK_BA"),
        ("Shift+PageUp", "SHIFT+PAGEUP"),
        ("Control+0", "CTRL+0"),
    ],
)
def test_parser_roundtrip(value, canonical):
    key = Hotkey.parse(value)
    assert str(key) == canonical
    assert Hotkey.parse(str(key)) == key


@pytest.mark.parametrize(
    "value",
    [
        "",
        "C",
        "Ctrl",
        "Ctrl++C",
        "Ctrl+Strg+C",
        "Ctrl+C+D",
        "Ctrl+F12",
        "Ctrl+VK_00",
        "Ctrl+VK_11",
        "Ctrl+VK_FF",
        "Ctrl+F25",
        "Ctrl+ä",
        "Ctrl+VK_GG",
        "Ctrl+VK_+1",
        "Ctrl+" + "C" * 101,
        None,
        7,
    ],
)
def test_invalid_shortcuts(value):
    with pytest.raises(ValueError):
        Hotkey.parse(value)


def test_v2_upgrade_preserves_saved_preferences_and_backup(workspace):
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    path = workspace / "settings.sqlite3"
    selected = Assessment(State.READY, path=r"C:\Tools\rclone.exe", version="1.75.1")
    encoded = json.dumps(asdict(selected))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, language TEXT, selected TEXT, revision INTEGER, login_startup INTEGER, close_to_tray INTEGER)"
        )
        db.execute("INSERT INTO settings VALUES(1, 'de', ?, 19, 1, 1)", (encoded,))
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=2")
    store = SqliteSettings(workspace)
    original = store.load()
    assert original.language == Language.GERMAN and original.revision == 19
    assert original.login_startup and original.close_to_tray
    assert original.selected == selected
    assert original.toggle_window_hotkey == DEFAULT_TOGGLE_HOTKEY
    backup = next(workspace.glob("settings-v2-*.sqlite3"))
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT * FROM settings").fetchall() == [
            (1, "de", encoded, 19, 1, 1)
        ]
    saved = store.save(replace(original, toggle_window_hotkey="alt+ctrl+f23"))
    assert SqliteSettings(workspace).load() == saved
    assert saved.toggle_window_hotkey == "CTRL+ALT+F23"
    with pytest.raises(OperationError):
        store.save(replace(saved, toggle_window_hotkey="C"))
    assert store.load() == saved
    with pytest.raises(OperationError):
        store.save(original)
    assert store.load() == saved


def test_v2_backup_failure_preserves_original(workspace, monkeypatch):
    test_v2_upgrade_preserves_saved_preferences_and_backup(workspace)
    original = next(workspace.glob("settings-v2-*.sqlite3")).read_bytes()
    path = workspace / "settings.sqlite3"
    path.write_bytes(original)
    monkeypatch.setattr(
        "btclone.infrastructure.settings_migration.create_state_file",
        lambda *args: (_ for _ in ()).throw(OperationError(Issue.CONFIG_ACCESS)),
    )
    # A filesystem failure must never begin the schema mutation.
    with pytest.raises(OperationError):
        SqliteSettings(workspace)
    assert path.read_bytes() == original


def test_v2_failed_schema_change_rolls_back(workspace, monkeypatch):
    from btclone.infrastructure.settings_migration import migrate

    test_v2_upgrade_preserves_saved_preferences_and_backup(workspace)
    original = next(workspace.glob("settings-v2-*.sqlite3")).read_bytes()
    path = workspace / "settings.sqlite3"
    path.write_bytes(original)

    class FailingConnection:
        def __init__(self, connection):
            self.connection = connection

        def backup(self, destination, **kwargs):
            self.connection.backup(destination, **kwargs)

        def execute(self, sql):
            if "ADD COLUMN toggle_window_hotkey" in sql:
                raise sqlite3.OperationalError("injected schema failure")
            return self.connection.execute(sql)

    monkeypatch.setattr(
        "btclone.infrastructure.settings.migrate",
        lambda connection, path: migrate(FailingConnection(connection), path),
    )
    with pytest.raises(OperationError):
        SqliteSettings(workspace)
    assert path.read_bytes() == original
    assert len(list(workspace.glob("settings-v2-*.sqlite3"))) == 2


def test_registration_transaction_and_no_repeat(monkeypatch):
    from types import SimpleNamespace

    from btclone.infrastructure.hotkeys import MOD_NOREPEAT, WindowHotkey

    reserved = {}
    calls = []

    def register(handle, identity, modifiers, key):
        calls.append((handle, identity, modifiers, key))
        if any(value[1] == key for value in reserved.values()):
            return False
        reserved[identity] = modifiers, key
        return True

    def unregister(handle, identity):
        return reserved.pop(identity, None) is not None

    monkeypatch.setattr(
        "btclone.infrastructure.hotkeys.user32",
        SimpleNamespace(RegisterHotKey=register, UnregisterHotKey=unregister),
    )
    binding = WindowHotkey(123)
    first, second = Hotkey.parse("CTRL+ALT+A"), Hotkey.parse("CTRL+ALT+B")
    binding.prepare(first)
    binding.commit()
    original = binding.active
    binding.prepare(first)
    assert len(calls) == 1  # Unchanged bindings are never released/reacquired.
    binding.prepare(second)
    assert binding.active == original and len(reserved) == 2
    binding.rollback()
    assert binding.active == original and len(reserved) == 1
    binding.prepare(second)
    binding.commit()
    assert binding.active[1] == second and len(reserved) == 1
    assert all(modifiers & MOD_NOREPEAT for _, _, modifiers, _ in calls)
    binding.close()
    binding.close()
    assert not reserved
