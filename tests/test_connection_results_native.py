"""Native completion dialogs and revision-bound result columns in English."""

import threading
from dataclasses import replace
from uuid import uuid4

import pytest
import wx

from btclone.application.services import PreferencesService
from btclone.domain.models import Language
from btclone.domain.rclone_diagnostics import RcloneCause
from btclone.domain.remotes import ConnectionResult, ConnectionState, Remote
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.dialogs import show_details
from btclone.ui.frame import MainFrame
from btclone.ui.remote_text import connection_status, connection_text


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
def test_original_rclone_error_wraps_with_the_dialog_width(app, monkeypatch):
    message = (
        "The remote server returned a detailed error while listing a directory. " * 8
    )
    rendered_lines = []

    def inspect(dialog):
        summary, technical, original = (
            child for child in dialog.GetChildren() if isinstance(child, wx.TextCtrl)
        )
        fields = (summary, technical, original)
        minimum = dialog.GetMinSize()
        wider = wx.Size(minimum.width + dialog.FromDIP(220), minimum.height)

        def check_fields():
            assert all(
                field.GetClientSize().height >= field.GetCharHeight()
                for field in fields
            )
            assert original.GetSize().height > summary.GetSize().height
            assert len({field.GetSize().width for field in fields}) == 1
            lines = original.GetNumberOfLines()
            assert lines == summary.GetNumberOfLines() == technical.GetNumberOfLines()
            return lines

        check_fields()
        for size in (minimum, wider):
            dialog.SetSize(size)
            dialog.Layout()
            rendered_lines.append(check_fields())
        original.SelectAll()
        assert original.GetStringSelection() == message
        return wx.ID_OK

    monkeypatch.setattr(wx.Dialog, "ShowModal", inspect)
    show_details(
        None,
        "Operation failed",
        message,
        technical_details=message,
        rclone_message=message,
    )
    assert rendered_lines[0] > rendered_lines[1] > 1


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "state",
    [
        ConnectionState.SUCCESS,
        ConnectionState.AUTHENTICATION,
        ConnectionState.PERMISSION,
        ConnectionState.TRUST,
        ConnectionState.UNSUPPORTED,
        ConnectionState.NETWORK,
        ConnectionState.PATH,
        ConnectionState.FAILED,
        ConnectionState.LOCAL_CONTROL,
    ],
)
def test_result_dialog_and_column(app, configs, monkeypatch, language, state):
    service, root = configs
    preferences = PreferencesService(
        SqliteSettings(root / "state"), WindowsDependencies(service.cancel)
    )
    logger = activity_logger(root / "state")
    frame = MainFrame(Translation(language), language)
    owner = Controller(
        frame, preferences, logger, service.cancel, (), configurations=service
    )
    panel = frame.remotes
    remote = Remote(str(uuid4()), str(uuid4()), "a" * 64, "fixture-ä", "webdav")
    message = "Unexpected reply from provider\noriginal-canary: Konto gesperrt"
    result = ConnectionResult(
        remote,
        state,
        "2026-10-13T12:00:00+00:00",
        rclone_version="1.76.0",
        rclone_message=message if state == ConnectionState.FAILED else "",
        provider_status={
            ConnectionState.AUTHENTICATION: 401,
            ConnectionState.PERMISSION: 403,
        }.get(state),
        control_status={
            ConnectionState.AUTHENTICATION: 500,
            ConnectionState.PERMISSION: 500,
            ConnectionState.FAILED: 500,
            ConnectionState.LOCAL_CONTROL: 401,
        }.get(state),
        cause={
            ConnectionState.AUTHENTICATION: RcloneCause.AUTHENTICATION,
            ConnectionState.PERMISSION: RcloneCause.PERMISSION,
        }.get(state),
    )
    expected = connection_status(state, owner._)
    dialogs, copied = [], []
    monkeypatch.setattr(
        "btclone.ui.dialogs.copy_text", lambda value: copied.append(value) or True
    )
    gui_thread = threading.get_ident()

    def modal(dialog):
        assert threading.get_ident() == gui_thread
        # The list is updated before the automatically opened result dialog.
        assert panel.table.GetItemText(0, 2) == expected
        children = list(dialog.GetChildren())
        fields = [child for child in children if isinstance(child, wx.TextCtrl)]
        if result.rclone_message:
            *fields, original = fields
            assert original.GetValue() == message and not original.IsEditable()
            assert original.GetName() == original.GetPrevSibling().GetLabel()
            original.SelectAll()
            assert original.GetStringSelection() == message
        text = fields[0]
        assert text.GetWindowStyle() & wx.TE_READONLY
        assert text.GetWindowStyle() & wx.TE_MULTILINE
        assert children[children.index(text) - 1].GetLabel() == dialog.GetTitle()
        assert dialog.GetTitle() == ("Remote test result")
        assert remote.name in text.GetValue()
        assert expected in text.GetValue()
        assert connection_text(state, owner._) in text.GetValue()
        if state == ConnectionState.SUCCESS:
            assert fields == [text]
        else:
            _, technical = fields
            label = children[children.index(technical) - 1]
            assert technical.GetName() == label.GetLabel()
            assert not technical.IsEditable()
            copy = next(
                child
                for child in children
                if isinstance(child, wx.Button)
                and child.GetLabel() == owner._("&Copy details")
            )
            event = wx.CommandEvent(wx.EVT_BUTTON.typeId, copy.GetId())
            copy.GetEventHandler().ProcessEvent(event)
            assert copied == [technical.GetValue()]
            assert "original-canary" not in copied[0]
            assert remote.name not in copied[0] and remote.revision not in copied[0]
            assert "HTTP 500" not in text.GetValue() + copied[0]
            assert children.index(copy) > children.index(technical)
            if state == ConnectionState.AUTHENTICATION:
                assert "HTTP 401" in copied[0]
                assert copied[0].index("Reported cause:") < copied[0].index("Step:")
            if state == ConnectionState.PERMISSION:
                assert "HTTP 403" in copied[0]
            if state == ConnectionState.LOCAL_CONTROL:
                assert "HTTP 401" in copied[0]
                assert (
                    owner._("Local rclone control status: HTTP %(status)s")
                    % {"status": 401}
                    in copied[0]
                )
        dialogs.append(dialog.GetTitle())
        return wx.ID_OK

    monkeypatch.setattr(wx.Dialog, "ShowModal", modal)
    frame.Show()
    try:
        panel.render((remote,))
        panel.table.Select(0)
        panel.table.SetFocus()
        app.Yield()
        configuration_status = panel.status.text
        owner.remotes.tested(result)
        app.Yield()
        assert len(dialogs) == 1
        assert panel.selected() == remote
        assert wx.Window.FindFocus() == panel.table
        assert configuration_status and panel.status.text == configuration_status
        untested = owner._("Not tested for this configuration revision")
        for changed in (
            replace(remote, revision="b" * 64),
            replace(remote, config_id=str(uuid4())),
            replace(remote, remote_id=str(uuid4())),
        ):
            panel.render((changed,))
            assert panel.table.GetItemText(0, 2) == untested
        panel.render((remote,))
        assert panel.table.GetItemText(0, 2) == expected
        assert len(dialogs) == 1  # Rendering/reload never repeats the dialog.
    finally:
        frame.Close()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
