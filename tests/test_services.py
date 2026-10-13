import threading
from dataclasses import replace

import pytest

from rclone_manager.application.services import PreferencesService
from rclone_manager.domain.models import Assessment, Language, OperationError, State
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.settings import SqliteSettings


@pytest.mark.integration
def test_selection_restart_and_missing_does_not_switch(workspace, external_rclone):
    store = SqliteSettings(workspace)
    service = PreferencesService(store, WindowsDependencies(threading.Event()))
    selected = service.select(external_rclone)
    service.language(Language.GERMAN)
    restarted = PreferencesService(
        SqliteSettings(workspace), WindowsDependencies(threading.Event())
    )
    assert restarted.settings.selected == selected
    assert restarted.settings.language == Language.GERMAN
    assert restarted.discover().selected.state == State.READY
    store.save(
        replace(store.load(), selected=Assessment(path=r"C:\missing-fixture.exe"))
    )
    missing = PreferencesService(
        store, WindowsDependencies(threading.Event())
    ).discover()
    assert missing.selected.state == State.MISSING
    assert missing.candidates == (missing.selected,)


def test_invalid_selection_preserves_previous_settings(workspace):
    store = SqliteSettings(workspace)
    service = PreferencesService(store, WindowsDependencies(threading.Event()))
    before = store.load()
    with pytest.raises(OperationError):
        service.select(r"C:\nonexistent-fixture.exe")
    assert store.load() == before
