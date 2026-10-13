"""Native startup/menu navigation, focus and on-demand installation evidence."""

import threading
import time

import pytest
import wx

from rclone_manager.application.services import PreferencesService
from rclone_manager.domain.models import Language
from rclone_manager.infrastructure.activity import activity_logger
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.localization import Translation
from rclone_manager.infrastructure.settings import SqliteSettings
from rclone_manager.ui.controller import Controller
from rclone_manager.ui.frame import MainFrame


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_selector_once_per_start_menu_reuse_and_selectable_details(workspace, language):
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = MainFrame(Translation(language), language)
    owner = Controller(frame, service, logger, cancel, ())
    view = frame.installation_window
    frame.Show()

    def pump(condition):
        deadline = time.monotonic() + 8

        def check():
            if condition() or time.monotonic() >= deadline:
                app.ExitMainLoop()
            else:
                wx.CallLater(10, check)

        wx.CallLater(10, check)
        app.MainLoop()
        assert condition()

    def menu(key):
        event = wx.CommandEvent(wx.EVT_MENU.typeId, frame.actions[key])
        frame.GetEventHandler().ProcessEvent(event)

    try:
        assert frame.notebook.GetCurrentPage() == frame.remotes
        assert frame.notebook.GetPage(0) == frame.remotes
        frame.notebook.SetSelection(1)
        frame.summary_details.SetFocus()
        assert not view.IsShown()
        owner.start()
        assert view.IsShown()
        pump(lambda: not owner.busy)
        assert not any(isinstance(child, wx.TextCtrl) for child in view.GetChildren())
        assert not any(
            isinstance(child, wx.TextCtrl) for child in frame.overview.GetChildren()
        )
        assert view.Close()
        app.Yield()
        assert not view.IsShown() and not cancel.is_set()
        assert wx.Window.FindFocus() == frame.summary_details
        # Rechecks and repeated start calls must not summon the selector again.
        owner.start()
        menu("refresh")
        pump(lambda: not owner.busy)
        assert not view.IsShown()
        frame.notebook.SetSelection(3)
        frame.language.SetFocus()
        menu("installations")
        assert frame.installation_window is view and view.IsShown()
        view.Close()
        app.Yield()
        assert wx.Window.FindFocus() == frame.language
        menu("activity")
        assert frame.notebook.GetCurrentPage() == frame.activity
        assert wx.Window.FindFocus() == frame.activity_text
        menu("preferences")
        assert frame.notebook.GetCurrentPage() == frame.preferences
        assert wx.Window.FindFocus() == frame.language
        frame.notebook.SetSelection(1)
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
        menu("details")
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
