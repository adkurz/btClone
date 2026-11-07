"""Automated native control/worker tests; these are not manual NVDA testing."""

import threading
import time

import pytest
import wx
from native_focus_helpers import focus_state

from btclone.application.services import PreferencesService
from btclone.domain.models import Language, State
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


def pump(app, condition, timeout=8):
    deadline = time.monotonic() + timeout

    def check():
        if condition() or time.monotonic() >= deadline:
            app.ExitMainLoop()
        else:
            wx.CallLater(10, check)

    wx.CallLater(10, check)
    app.MainLoop()
    assert condition(), "Native worker/UI event delivery timed out"


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_real_views_preferences_background_discovery(
    app, workspace, external_rclone, language
):
    store = SqliteSettings(workspace)
    cancel = threading.Event()
    service = PreferencesService(store, WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    # Deliver native messages left pending during non-GUI fixture setup.
    app.Yield()
    frame = MainFrame(Translation(language), language)
    assert frame.GetTitle() == "btClone"
    controller = Controller(frame, service, logger, cancel, ())
    assert frame.mount_menu.FindItemById(frame.actions["mount_resolve"]) is None
    assert set(frame.installation_window.buttons) == {
        "select",
        "browse",
        "refresh",
        "details",
    }
    assert not {"maintenance", "rollback", "winfsp_maintenance"} & frame.actions.keys()
    frame.Show()
    app.Yield()
    try:
        assert frame.notebook.GetPageCount() == 5
        # Inputs have a native StaticText immediately before them in child order.
        for panel, control in (
            (frame.installation_window, frame.installation_window.rclone_list),
            (frame.activity, frame.activity_text),
            (frame.overview, frame.overview_text),
        ):
            children = list(panel.GetChildren())
            label = children[children.index(control) - 1]
            assert isinstance(label, wx.StaticText) and label.GetLabel()
        focus = frame.summary_details
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        focus.SetFocus()
        controller.submit(
            lambda: service.select(external_rclone),
            controller.selected_result,
            "selection",
        )
        pump(app, lambda: not controller.busy)
        controller.refresh()
        pump(app, lambda: not controller.busy)
        assert controller.selected.state == State.READY
        assert frame.installation_window.rclone_list.GetItemCount() == 1
        table = frame.installation_window.rclone_list
        assert table.GetFirstSelected() == 0
        assert table.GetItemText(0, 2) == external_rclone
        assert table.GetItemText(0) != controller.selected.version
        assert not frame.installation_window.buttons["select"].IsEnabled()
        assert controller.selected.path == external_rclone
        assert controller.selected.version in frame.overview_text.GetValue()
        assert not frame.overview_text.IsEditable()
        assert frame.activity_text.GetValue()
        assert frame.notebook.GetCurrentPage() == frame.overview
        assert wx.Window.FindFocus() == focus, focus_state(focus)
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


@pytest.mark.native
def test_missing_dependency_real_composition(app, workspace, monkeypatch):
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.rclone_locations", lambda cancel: ()
    )
    monkeypatch.setattr(
        "btclone.infrastructure.dependencies.current_search_path", lambda: ""
    )
    store = SqliteSettings(workspace)
    cancel = threading.Event()
    service = PreferencesService(store, WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    controller = Controller(frame, service, logger, cancel, ())
    assert frame.mount_menu.FindItemById(frame.actions["mount_resolve"]) is None
    assert set(frame.installation_window.buttons) == {
        "select",
        "browse",
        "refresh",
        "details",
    }
    assert not {"maintenance", "rollback", "winfsp_maintenance"} & frame.actions.keys()
    try:
        controller.refresh()
        pump(app, lambda: not controller.busy)
        assert controller.candidates == ()
        assert frame.installation_window.search_status.GetLabel()
        assert not frame.installation_window.buttons["select"].IsEnabled()
        assert frame.installation_window.buttons["browse"].IsEnabled()
        assert store.load().selected is None
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize("choice", ["valid", "invalid", "cancel"])
def test_existing_rclone_file_picker_selection_and_cancel(
    app, workspace, external_rclone, language, choice, monkeypatch
):
    import shutil
    from unittest.mock import MagicMock

    cancel = threading.Event()
    store = SqliteSettings(workspace)
    service = PreferencesService(store, WindowsDependencies(cancel))
    original = service.select(external_rclone)
    chosen_path = workspace / "existing rclone ä.exe"
    shutil.copyfile(external_rclone, chosen_path)
    before = store.path.read_bytes()
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, service, logger, cancel, ())
    frame.Show()
    owner.open_installations()
    errors = MagicMock()
    monkeypatch.setattr(owner, "error", errors)
    destroyed = []

    class Picker:
        def __init__(self, parent, title, *, wildcard, style):
            assert parent is owner.view
            assert title and wildcard
            assert style & wx.FD_OPEN and style & wx.FD_FILE_MUST_EXIST

        def ShowModal(self):
            return wx.ID_CANCEL if choice == "cancel" else wx.ID_OK

        def GetPath(self):
            return (
                str(chosen_path)
                if choice == "valid"
                else str(workspace / "missing.exe")
            )

        def Destroy(self):
            destroyed.append(True)

    monkeypatch.setattr("btclone.ui.controller.wx.FileDialog", Picker)
    try:
        event = wx.CommandEvent(
            wx.EVT_BUTTON.typeId, owner.view.buttons["browse"].GetId()
        )
        owner.view.buttons["browse"].GetEventHandler().ProcessEvent(event)
        pump(app, lambda: not owner.busy)
        assert destroyed == [True]
        expected = str(chosen_path) if choice == "valid" else original.path
        assert owner.selected.path == expected
        assert service.settings.selected.path == expected
        assert errors.called is (choice == "invalid")
        table = owner.view.rclone_list
        if choice == "valid":
            assert table.GetItemCount() == 1
            assert table.GetFirstSelected() == 0
            assert table.GetItemText(0, 2) == expected
            assert not owner.view.buttons["select"].IsEnabled()
        else:
            assert table.GetItemCount() == 0
        if choice == "cancel":
            assert store.path.read_bytes() == before
        assert wx.Window.FindFocus() == owner.view.rclone_list
    finally:
        owner.timer.Stop()
        owner.executor.shutdown(wait=True)
        owner.desktop.tray.dispose()
        frame.Destroy()
        for handler in logger.handlers:
            handler.close()
        app.Yield()
