"""Failure presentation and cancellation against real native widgets."""

import threading
import time

import pytest
import wx
from transfer_link_helpers import junction

from btclone.application.services import PreferencesService
from btclone.application.transfer_safety import local_path
from btclone.domain.models import Issue, Language, OperationError
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.paths import verify_leaf
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.dialogs import show_details, show_error
from btclone.ui.frame import MainFrame
from btclone.ui.messages import issue_text


@pytest.mark.native
@pytest.mark.parametrize("extended", [False, True])
@pytest.mark.parametrize("active", [False, True])
def test_error_dialog_requests_summary_on_open(monkeypatch, extended, active):
    """Check the requested field without measuring Windows keyboard focus."""
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    requests = []
    monkeypatch.setattr(wx.TextCtrl, "SetFocus", lambda field: requests.append(field))

    def initialize(dialog):
        summary = next(c for c in dialog.GetChildren() if isinstance(c, wx.TextCtrl))
        assert summary.GetValue() == "Failure" and not summary.IsEditable()
        assert dialog.GetDefaultItem().GetId() == wx.ID_OK
        assert requests == [summary]
        requests.clear()
        dialog.IsModal = lambda: True
        dialog.IsActive = lambda: active
        dialog.InitDialog()
        app.Yield()
        assert requests == ([summary] if active else [])
        return wx.ID_OK

    monkeypatch.setattr(wx.Dialog, "ShowModal", initialize)
    try:
        if extended:
            show_details(
                None, "Error", "Failure", technical_details="Code", rclone_message="Raw"
            )
        else:
            show_error(None, "Error", "Failure", "Code", "Details")
    finally:
        app.Destroy()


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
def test_error_dialog_has_selectable_details(workspace, language, issue):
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
            if issue == Issue.TRANSFER_INPUT:
                local_path("\\\\?\\" + str(workspace))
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
        assert inspected[0][1][0] == issue_text(issue, controller._)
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
