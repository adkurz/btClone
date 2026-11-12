"""Additive preference migration and meaningful quiet-mode behavior."""

import sqlite3
import threading
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_transfers import run

from btclone.application.services import PreferencesService
from btclone.domain.models import Language, NotificationMode, OperationError, Settings
from btclone.domain.transfers import TransferState
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.settings import APPLICATION_ID, SqliteSettings
from btclone.ui.transfer_history import TransferHistory


def test_v4_migration_preserves_all_preferences_and_backup(workspace):
    from btclone.infrastructure.paths import prepare_directory

    prepare_directory(workspace)
    path = workspace / "settings.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, language TEXT, selected TEXT, revision INTEGER, login_startup INTEGER, close_to_tray INTEGER, toggle_window_hotkey TEXT, size_unit TEXT)"
        )
        db.execute(
            "INSERT INTO settings VALUES(1,'de',NULL,42,0,1,'CTRL+ALT+F23','gb')"
        )
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=4")
    store = SqliteSettings(workspace)
    saved = store.load()
    assert saved.notifications == NotificationMode.ERRORS
    assert saved.revision == 42 and saved.language == Language.GERMAN
    assert saved.size_unit.value == "gb" and saved.close_to_tray
    backup = next(workspace.glob("settings-v4-*.sqlite3"))
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (4,)
        assert db.execute("SELECT * FROM settings").fetchall() == [
            (1, "de", None, 42, 0, 1, "CTRL+ALT+F23", "gb")
        ]
    assert SqliteSettings(workspace).load() == saved


@pytest.mark.parametrize("mode", list(NotificationMode))
def test_notifications_persist_without_touching_other_settings(workspace, mode):
    service = PreferencesService(
        SqliteSettings(workspace), WindowsDependencies(threading.Event())
    )
    saved = service.desktop(Language.ENGLISH, True, notifications=mode)
    assert saved.notifications == mode and SqliteSettings(workspace).load() == saved
    assert service.language(Language.GERMAN).notifications == mode
    with pytest.raises(OperationError):
        service.store.save(replace(service.settings, notifications="quiet"))


def test_quiet_suppresses_modal_and_all_reports_once(monkeypatch):
    owner = MagicMock()
    owner.service.settings = Settings(notifications=NotificationMode.QUIET)
    owner._ = lambda text: text
    ui = SimpleNamespace(
        owner=owner,
        history_view=SimpleNamespace(older=MagicMock(), newest=MagicMock()),
        _=owner._,
    )
    history = TransferHistory(ui)
    modal = MagicMock()
    monkeypatch.setattr("btclone.ui.transfer_history.show_error", modal)
    history.notify(run(state=TransferState.FAILED))
    modal.assert_not_called()
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    completed = run(state=TransferState.SUCCEEDED, preview=False)
    history.notify(completed)
    history.notify(completed)
    owner.desktop.tray.ShowBalloon.assert_called_once()
    history.notify(run(state=TransferState.PREVIEWING))
    owner.desktop.tray.ShowBalloon.assert_called_once()


def test_rapid_completions_limit_balloons_but_keep_latest_status(monkeypatch):
    owner = MagicMock()
    owner.service.settings = Settings(notifications=NotificationMode.ALL)
    owner._ = lambda text: text
    ui = SimpleNamespace(owner=owner, history_view=MagicMock(), _=owner._)
    history = TransferHistory(ui)
    clock = [100.0]
    monkeypatch.setattr("btclone.ui.transfer_history.monotonic", lambda: clock[0])
    first = run(state=TransferState.SUCCEEDED, preview=False)
    second = run(state=TransferState.SUCCEEDED, preview=False)
    second = replace(second, profile=replace(second.profile, name="second completion"))
    history.notify(first)
    clock[0] = 101.0
    history.notify(second)
    owner.desktop.tray.ShowBalloon.assert_called_once()
    assert (
        owner.frame.SetStatusText.call_args.args[0]
        == "Transfer completed: second completion"
    )
    clock[0] = 140.0
    history.notify(second)
    owner.desktop.tray.ShowBalloon.assert_called_once()
    history.notify(run(state=TransferState.SUCCEEDED, preview=False))
    assert owner.desktop.tray.ShowBalloon.call_count == 2
