"""Native startup/menu navigation, focus and on-demand installation evidence."""

import threading
import time
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import win32con
import wx
from native_keyboard_helpers import after_native_messages, keyboard_modifiers, post_key
from native_label_helpers import assert_native_label

from btclone.application.services import PreferencesService
from btclone.domain.models import Assessment, Discovery, Issue, Language, State
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


def pump(app, condition):
    deadline = time.monotonic() + 8

    def check():
        if condition() or time.monotonic() >= deadline:
            app.ExitMainLoop()
        else:
            wx.CallLater(10, check)

    wx.CallLater(10, check)
    app.MainLoop()
    assert condition()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_overview_setup_guidance_only_for_missing_dependencies(workspace, language):
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, service, logger, cancel, ())
    frame.Show()
    frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
    text = frame.overview_text
    guidance = frame.translation.gettext(
        "Detect dependencies and select an existing rclone through Tools > Installations."
    )
    try:
        assert guidance not in text.GetValue()  # No missing evidence during startup.
        text.SetFocus()
        events = []
        text.Bind(wx.EVT_TEXT, lambda event: events.append(event.GetString()))
        for rclone_state in (None, *State):
            selected = Assessment(rclone_state) if rclone_state is not None else None
            for winfsp_state in State:
                owner.discovered(Discovery((), Assessment(winfsp_state), selected))
                expected = (
                    rclone_state in (None, State.MISSING)
                    or winfsp_state == State.MISSING
                )
                assert (guidance in text.GetValue()) == expected
                assert wx.Window.FindFocus() == text
        # Selecting an existing rclone resolves the hint immediately, without
        # waiting for a second dependency discovery; missing WinFsp still counts.
        for winfsp_state in (State.READY, State.MISSING):
            owner.discovered(Discovery((), Assessment(winfsp_state), None))
            assert guidance in text.GetValue()
            owner.selected_result(Assessment(State.READY))
            assert (guidance in text.GetValue()) == (winfsp_state == State.MISSING)
            assert wx.Window.FindFocus() == text
        assert not events
    finally:
        owner.timer.Stop()
        owner.executor.shutdown(wait=True)
        owner.desktop.tray.dispose()
        frame.Destroy()
        for handler in logger.handlers:
            handler.close()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_selector_once_per_start_menu_reuse_and_selectable_details(
    workspace, language, monkeypatch
):
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, service, logger, cancel, ())
    view = frame.installation_window
    frame.Show()

    def menu(key):
        event = wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions[key])
        frame.GetEventHandler().ProcessEvent(event)

    try:
        assert frame.notebook.GetCurrentPage() == frame.remotes
        assert frame.notebook.GetPage(0) == frame.remotes
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        frame.summary_details.SetFocus()
        assert not view.IsShown()
        owner.start()
        assert view.IsShown()
        pump(app, lambda: not owner.busy)
        assert not any(isinstance(child, wx.TextCtrl) for child in view.GetChildren())
        table = view.rclone_list
        assert_native_label(table)
        path_width = table.GetColumnWidth(2)
        size = view.GetSize()
        view.SetSize((size.width + view.FromDIP(100), size.height))
        app.Yield()
        assert table.GetColumnWidth(2) > path_width
        text = frame.overview_text
        label = assert_native_label(text)
        assert label.GetLabelText() == frame.translation.gettext("Installation status")
        assert text.GetWindowStyleFlag() & wx.TE_READONLY
        assert text.IsMultiLine() and not text.IsEditable() and text.IsEnabled()
        text.SetFocus()
        text.SelectAll()
        assert text.GetStringSelection() == text.GetValue()
        assert "WinFsp:" in text.GetValue()
        text.SetSelection(0, 6)
        events = []
        text.Bind(wx.EVT_TEXT, lambda event: events.append(event.GetString()))
        owner.render_selected()
        assert text.GetSelection() == (0, 6)
        assert wx.Window.FindFocus() == text
        config_status = frame.translation.gettext(
            "Use Tools > Configuration to select or create a configuration."
        )
        assert config_status in text.GetValue()
        frame.set_overview_status("configuration", "configuration fixture")
        assert "configuration fixture" in text.GetValue()
        assert config_status not in text.GetValue()
        assert text.GetSelection() == (0, 6)
        assert wx.Window.FindFocus() == text
        assert not events
        frame.summary_details.SetFocus()
        assert view.Close()
        app.Yield()
        assert not view.IsShown() and not cancel.is_set()
        assert wx.Window.FindFocus() == frame.summary_details
        # Repeated start calls and the former global shortcuts leave it closed.
        owner.start()
        discover = Mock(wraps=service.discover)
        monkeypatch.setattr(service, "discover", discover)
        for key, modifiers in (
            (win32con.VK_F5, ()),
            (ord("R"), (win32con.VK_CONTROL,)),
        ):
            with keyboard_modifiers(modifiers):
                post_key(frame.summary_details, key)
                processed = after_native_messages(app.ExitMainLoop)
                app.MainLoop()
                processed.Stop()
            assert not owner.busy
            discover.assert_not_called()
            assert not view.IsShown()
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        frame.summary_details.SetFocus()
        menu("installations")
        assert frame.installation_window is view and view.IsShown()
        app.Yield()
        view.rclone_list.SetFocus()
        assert wx.Window.FindFocus() == view.rclone_list
        with keyboard_modifiers():
            post_key(view.rclone_list, win32con.VK_F5)
            pump(app, lambda: discover.called and not owner.busy)
        discover.assert_called_once_with(rescan=True)
        view.Close()
        app.Yield()
        assert wx.Window.FindFocus() == frame.summary_details
        menu("activity")
        assert frame.notebook.GetCurrentPage() == frame.activity
        assert wx.Window.FindFocus() == frame.activity_text
        view_preferences = frame.preferences_window
        inspected_preferences = []

        def inspect_preferences():
            assert view_preferences.IsModal()
            assert wx.Window.FindFocus() == view_preferences.language
            inspected_preferences.append(True)
            view_preferences.EndModal(wx.ID_CANCEL)

        wx.CallLater(10, inspect_preferences)
        menu("preferences")
        assert inspected_preferences
        assert frame.notebook.GetCurrentPage() == frame.activity
        assert wx.Window.FindFocus() == frame.activity_text
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        frame.summary_details.SetFocus()
        inspected = []

        def inspect():
            modal = next(
                (
                    item
                    for item in wx.GetTopLevelWindows()
                    if isinstance(item, wx.Dialog) and item.IsModal()
                ),
                None,
            )
            if modal is None:
                wx.CallLater(10, inspect)
                return
            children = list(modal.GetChildren())
            text = next(child for child in children if isinstance(child, wx.TextCtrl))
            assert isinstance(children[children.index(text) - 1], wx.StaticText)
            assert text.GetWindowStyleFlag() & wx.TE_READONLY
            text.SelectAll()
            assert text.GetStringSelection() == text.GetValue()
            inspected.append(text.GetValue())
            modal.EndModal(wx.ID_OK)

        wx.CallLater(10, inspect)
        frame.summary_details.GetEventHandler().ProcessEvent(
            wx.CommandEvent(wx.EVT_BUTTON.typeId, frame.summary_details.GetId())
        )
        assert inspected and owner.winfsp_details in inspected[0]
        assert wx.Window.FindFocus() == frame.summary_details
        assert not view.IsShown()
    finally:
        owner.timer.Stop()
        owner.executor.shutdown(wait=True)
        frame.Destroy()
        for handler in logger.handlers:
            handler.close()
        app.Yield()
        app.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "state", [State.READY, State.MISSING, State.INVALID, State.FAILED]
)
def test_saved_selection_startup_only_opens_when_unusable(
    workspace, external_rclone, language, state, monkeypatch
):
    cancel = threading.Event()
    store = SqliteSettings(workspace)
    initial = PreferencesService(store, WindowsDependencies(cancel))
    selected = initial.select(external_rclone)
    if state in {State.MISSING, State.INVALID}:
        path = workspace / "unusable-rclone.exe"
        if state == State.INVALID:
            path.write_bytes(b"Invalid executable fixture")
        selected = replace(selected, path=str(path))
        store.save(replace(store.load(), selected=selected))
    # Recreate both repository and service to exercise persisted startup state.
    probe = WindowsDependencies(cancel)
    if state == State.FAILED:
        monkeypatch.setattr(
            probe,
            "rclone",
            lambda path: Assessment(State.FAILED, Issue.TIMEOUT, path=path),
        )
    searches = []

    def candidates():
        searches.append(True)
        return (external_rclone,)

    monkeypatch.setattr(probe, "candidates", candidates)
    # Missing WinFsp alone must not summon the rclone selector.
    monkeypatch.setattr(probe, "winfsp", lambda: Assessment(State.MISSING))
    service = PreferencesService(SqliteSettings(workspace), probe)
    logger = activity_logger(workspace)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, service, logger, cancel, ())
    owner.remotes = SimpleNamespace(
        refresh=lambda: pytest.fail(
            "Startup must check dependencies on the Remotes tab"
        ),
        enable=lambda: None,
    )
    view = frame.installation_window
    frame.Show()
    try:
        assert frame.notebook.GetCurrentPage() == frame.remotes
        frame.remotes.SetFocus()
        focus = wx.Window.FindFocus()
        owner.start()
        assert not view.IsShown()  # Wait for the actual revalidation result.
        pump(app, lambda: not owner.busy)
        assert owner.selected.state == state
        assert view.IsShown() == (state != State.READY)
        assert owner.selected.path == selected.path
        assert store.load().selected.path == selected.path
        if state == State.MISSING:
            assert searches == [True]
            assert owner.candidates[0] == owner.selected
            assert len(owner.candidates) == 2
            assert owner.candidates[1].path == external_rclone
            assert owner.candidates[1].state == State.READY
        else:
            assert not searches
        if state == State.READY:
            assert wx.Window.FindFocus() == focus
        else:
            assert store.load().selected == selected
            view.Close()
            app.Yield()
        owner.start()
        assert not view.IsShown()
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        event = wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions["installations"])
        frame.GetEventHandler().ProcessEvent(event)
        assert view.IsShown() and frame.installation_window is view
    finally:
        owner.timer.Stop()
        owner.executor.shutdown(wait=True)
        frame.Destroy()
        for handler in logger.handlers:
            handler.close()
        app.Yield()
        app.Destroy()
