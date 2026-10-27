import threading
from dataclasses import replace

import pytest

from btclone.application.services import PreferencesService
from btclone.domain.models import Assessment, Language, OperationError, State
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.settings import SqliteSettings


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


@pytest.mark.integration
def test_multiple_existing_installations_are_explicitly_selected(
    workspace, external_rclone, monkeypatch
):
    import os
    import shutil

    store = SqliteSettings(workspace)
    paths = []
    for name in ("first existing installation", "second installation ä"):
        directory = workspace / name
        directory.mkdir()
        path = directory / "rclone.exe"
        shutil.copyfile(external_rclone, path)
        paths.append(path)
    monkeypatch.setenv("PATH", os.pathsep.join(str(p.parent) for p in paths))
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.rclone_locations", lambda _: ()
    )
    service = PreferencesService(store, WindowsDependencies(threading.Event()))
    discovery = service.discover()
    assert {c.path for c in discovery.candidates} == {str(p) for p in paths}
    assert all(c.state == State.READY for c in discovery.candidates)
    assert discovery.selected is None
    selected = service.select(str(paths[1]))
    assert selected.path == str(paths[1])
    with pytest.raises(OperationError):
        service.select(str(workspace / "missing.exe"))
    assert store.load().selected == selected
    restarted = PreferencesService(
        SqliteSettings(workspace), WindowsDependencies(threading.Event())
    )
    assert restarted.discover().selected.path == str(paths[1])
