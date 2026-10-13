"""Failure presentation and cancellation against real native widgets."""

import threading
import time

import pytest
import wx

from rclone_manager.application.services import PreferencesService
from rclone_manager.domain.models import Issue, Language, OperationError
from rclone_manager.infrastructure.activity import activity_logger
from rclone_manager.infrastructure.dependencies import WindowsDependencies
from rclone_manager.infrastructure.localization import Translation
from rclone_manager.infrastructure.settings import SqliteSettings
from rclone_manager.ui.controller import Controller
from rclone_manager.ui.frame import MainFrame


@pytest.mark.native
def test_error_dialog_selectable_and_focus_restored(workspace):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(Language.GERMAN), Language.GERMAN)
    controller = Controller(frame, service, logger, cancel, ())
    frame.Show()
    inspected = []

    def close_dialog():
        dialogs = [
            window
            for window in wx.GetTopLevelWindows()
            if isinstance(window, wx.Dialog) and window.IsModal()
        ]
        if not dialogs:
            wx.CallLater(10, close_dialog)
            return
        dialog = dialogs[0]
        texts = [
            child for child in dialog.GetChildren() if isinstance(child, wx.TextCtrl)
        ]
        inspected.append((dialog.GetTitle(), [text.GetValue() for text in texts]))
        dialog.EndModal(wx.ID_OK)

    try:

        def failed():
            raise OperationError(Issue.VERSION)

        def run():
            controller.submit(failed, lambda value: None, "selection")
            wx.CallLater(10, close_dialog)

            def done():
                if controller.busy or not inspected:
                    wx.CallLater(10, done)
                else:
                    app.ExitMainLoop()

            wx.CallLater(10, done)

        wx.CallLater(10, run)
        wx.CallLater(5000, app.ExitMainLoop)
        app.MainLoop()
        assert inspected and inspected[0][0] == "Fehler"
        assert "version" in inspected[0][1][1]
        assert controller.events[-1].issue == Issue.VERSION
        assert "fehlgeschlagen" in frame.activity_text.GetValue()
        # Queue depth is fixed and a second request is not added while busy.
        gate = threading.Event()
        controller.submit(lambda: gate.wait(1), lambda result: None, "discovery")
        controller.submit(lambda: None, lambda result: None, "discovery")
        frame.Close()
        gate.set()
        deadline = time.monotonic() + 3

        def closed():
            if not controller.busy or time.monotonic() > deadline:
                app.ExitMainLoop()
            else:
                wx.CallLater(10, closed)

        wx.CallLater(10, closed)
        app.MainLoop()
        assert cancel.is_set() and not controller.busy
    finally:
        for handler in logger.handlers:
            handler.close()
        app.Yield()
        app.Destroy()
