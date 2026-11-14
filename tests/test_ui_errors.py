"""Failure presentation and cancellation against real native widgets."""

import threading
import time

import pytest
import wx
from transfer_link_helpers import junction

from btclone.application.services import PreferencesService
from btclone.application.transfer_safety import local_path
from btclone.domain.models import Issue, Language, OperationError
from btclone.domain.remotes import RemoteDraftCleanupError
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.paths import verify_leaf
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.messages import issue_text


@pytest.mark.native
@pytest.mark.parametrize(
    "language,issue",
    [
        (Language.ENGLISH, Issue.VERSION),
        (Language.ENGLISH, Issue.MOUNT_IDENTITY),
        (Language.ENGLISH, Issue.STATE_STORAGE),
        (Language.ENGLISH, Issue.TRANSFER_INPUT),
        (Language.ENGLISH, Issue.RC),
    ],
)
def test_error_dialog_selectable_and_focus_restored(workspace, language, issue):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    logger = activity_logger(workspace)
    frame = MainFrame(Translation(language), language)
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
        assert all(not text.IsEditable() for text in texts)
        inspected.append((dialog.GetTitle(), [text.GetValue() for text in texts]))
        dialog.EndModal(wx.ID_OK)

    try:

        def failed():
            if issue == Issue.RC:
                raise RemoteDraftCleanupError(issue)
            if issue == Issue.TRANSFER_INPUT:
                local_path("\\\\?\\" + str(workspace), ())
                pytest.fail("Unsupported namespace reached the success path")
            if issue == Issue.STATE_STORAGE:
                target = workspace / "outside"
                target.mkdir()
                (target / "preserved").write_bytes(b"native storage canary")
                with junction(workspace / "linked.sqlite3", target) as link:
                    verify_leaf(link)
                    pytest.fail("Unsafe storage reached the success path")
            raise OperationError(issue)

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
        assert inspected and inspected[0][0] == controller._("Error")
        expected_issues = (issue, Issue.CLEANUP) if issue == Issue.RC else (issue,)
        assert inspected[0][1][0] == "\n\n".join(
            issue_text(expected, controller._) for expected in expected_issues
        )
        assert issue.value in inspected[0][1][1]
        assert controller.events[-1].issue == issue
        if issue == Issue.STATE_STORAGE:
            assert (
                workspace / "outside" / "preserved"
            ).read_bytes() == b"native storage canary"
        assert ("failed") in frame.activity_text.GetValue()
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
