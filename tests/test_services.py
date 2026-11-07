import threading
from dataclasses import replace
from unittest.mock import Mock

import pytest

from btclone.application.services import PreferencesService
from btclone.domain.models import Assessment, Issue, Language, OperationError, State
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.settings import SqliteSettings


@pytest.mark.parametrize(
    "state", [State.READY, State.MISSING, State.INVALID, State.FAILED]
)
def test_explicit_rescan_keeps_saved_choice_and_validates_alternatives(
    workspace, state
):
    store = SqliteSettings(workspace)
    original = Assessment(State.READY, path=r"C:\old\rclone.exe")
    store.save(replace(store.load(), selected=original))
    current = replace(original, state=state)
    alternative = Assessment(State.READY, path=r"C:\new\rclone.exe")
    invalid = Assessment(State.INVALID, Issue.ARCHITECTURE, r"C:\invalid\rclone.exe")
    results = {item.path.casefold(): item for item in (current, alternative, invalid)}
    probe = Mock()
    probe.rclone.side_effect = lambda path: results[path.casefold()]
    probe.winfsp.return_value = Assessment(State.MISSING)
    probe.candidates.return_value = (
        original.path.upper(),
        alternative.path,
        alternative.path.upper(),
        invalid.path,
    )
    service = PreferencesService(store, probe)

    discovery = service.discover()
    assert discovery.selected == current
    if state == State.MISSING:
        assert discovery.candidates == (current, alternative, invalid)
        probe.candidates.assert_called_once_with()
    else:
        assert discovery.candidates == (current,)
        probe.candidates.assert_not_called()
    assert store.load().selected == original
    probe.rclone.reset_mock()
    discovery = service.discover(rescan=True)
    assert discovery.candidates == (current, alternative, invalid)
    assert discovery.selected == current
    assert store.load().selected == original
    assert [call.args[0] for call in probe.rclone.call_args_list] == [
        original.path,
        alternative.path,
        invalid.path,
    ]
    with pytest.raises(OperationError):
        service.select(invalid.path)
    assert store.load().selected == original

    # Each deliberate recheck reads fresh candidates, without accumulating old rows.
    probe.candidates.return_value = ()
    assert service.discover(rescan=True).candidates == (current,)
    assert store.load().selected == original
    assert service.select(alternative.path) == alternative
    assert store.load().selected == alternative


@pytest.mark.parametrize("search_fails", [False, True])
def test_missing_selection_search_preserves_settings_without_replacement(
    workspace, search_fails
):
    store = SqliteSettings(workspace)
    original = Assessment(State.READY, path=r"C:\old\rclone.exe")
    before = store.save(replace(store.load(), selected=original))
    missing = replace(original, state=State.MISSING, issue=Issue.MISSING)
    probe = Mock()
    probe.rclone.return_value = missing
    probe.winfsp.return_value = Assessment(State.MISSING)
    probe.candidates.return_value = ()
    if search_fails:
        probe.candidates.side_effect = OperationError(Issue.CHECK_FAILED)
    service = PreferencesService(store, probe)

    if search_fails:
        with pytest.raises(OperationError) as error:
            service.discover()
        assert error.value.issue == Issue.CHECK_FAILED
    else:
        discovery = service.discover()
        assert discovery.selected == missing
        assert discovery.candidates == (missing,)
        assert discovery.winfsp.state == State.MISSING
    probe.candidates.assert_called_once_with()
    probe.rclone.assert_called_once_with(original.path)
    assert store.load() == before
    assert service.settings == before


@pytest.mark.integration
def test_selection_restart_and_missing_does_not_switch(
    workspace, external_rclone, monkeypatch
):
    monkeypatch.setattr(WindowsDependencies, "candidates", lambda _: (external_rclone,))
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
    assert missing.candidates[0] == missing.selected
    assert missing.candidates[1].path == external_rclone
    assert missing.candidates[1].state == State.READY
    assert store.load().selected.path == r"C:\missing-fixture.exe"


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
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.current_search_path",
        lambda: os.pathsep.join(str(p.parent) for p in paths),
    )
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
