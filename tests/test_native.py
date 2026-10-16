"""Automated native control/worker tests; these are not manual NVDA acceptance."""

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
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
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
    frame.Show()
    app.Yield()
    try:
        assert frame.notebook.GetPageCount() == 5
        assert frame.notebook.GetPageText(
            frame.notebook.FindPage(frame.preferences)
        ) == ("Einstellungen" if language == Language.GERMAN else "Preferences")
        # Inputs have a native StaticText immediately before them in child order.
        for panel, control in (
            (frame.installation_window, frame.installation_window.rclone_list),
            (frame.activity, frame.activity_text),
            (frame.preferences, frame.language),
        ):
            children = list(panel.GetChildren())
            label = children[children.index(control) - 1]
            assert isinstance(label, wx.StaticText) and label.GetLabel()
        focus = frame.language
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.preferences))
        focus.SetFocus()
        frame.language.SetSelection(2)
        controller.save(wx.CommandEvent())
        pump(app, lambda: not controller.busy)
        assert store.load().language == Language.GERMAN
        assert frame.notebook.GetCurrentPage() == frame.preferences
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
        assert frame.installation_window.buttons["select"].IsEnabled()
        assert controller.selected.path == external_rclone
        assert controller.selected.version in frame.rclone_status.text
        assert not any(
            isinstance(child, wx.TextCtrl) for child in frame.overview.GetChildren()
        )
        assert frame.activity_text.GetValue()
        assert frame.notebook.GetCurrentPage() == frame.preferences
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
    monkeypatch.setenv("PATH", "")
    store = SqliteSettings(workspace)
    cancel = threading.Event()
    service = PreferencesService(store, WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    controller = Controller(frame, service, logger, cancel, ())
    try:
        controller.refresh()
        pump(app, lambda: not controller.busy)
        assert controller.candidates == ()
        assert not frame.installation_window.buttons["select"].IsEnabled()
        assert frame.installation_window.buttons["browse"].IsEnabled()
        assert store.load().selected is None
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
