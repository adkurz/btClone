"""Native name entry keeps validation errors correctable before provider selection."""

import pytest
import win32con
import win32gui
import wx
from test_remote_assistant import click

from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_name_dialog import RemoteNameDialog


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
def test_new_remote_name_focus_and_validation(app, monkeypatch):
    parent = wx.Frame(None)
    unrelated_ok = wx.Button(parent, wx.ID_OK, "Other dialog action")
    translation = Translation(Language.ENGLISH).gettext
    dialog = RemoteNameDialog(parent, {"existing-remote"}, translation)
    failures = []
    errors = []
    ok = dialog.FindWindow(wx.ID_OK)
    monkeypatch.setattr(
        "btclone.ui.remote_name_dialog.show_details",
        lambda parent, title, message: errors.append(message),
    )

    def inspect():
        try:
            assert wx.Window.FindFocus() == dialog.entry
            assert dialog.entry.AcceptsFocusFromKeyboard()
            assert dialog.entry.IsEnabled()
            assert dialog.entry.IsEditable()
            handle = dialog.entry.GetHandle()
            assert win32gui.GetClassName(handle) == "Edit"
            style = win32gui.GetWindowLong(handle, win32con.GWL_STYLE)
            assert style & win32con.WS_TABSTOP
            assert not style & win32con.ES_READONLY
            children = list(dialog.GetChildren())
            label = children[children.index(dialog.entry) - 1]
            assert isinstance(label, wx.StaticText)
            assert label.GetLabel() == translation("&Remote name")
            assert unrelated_ok.GetLabel() == "Other dialog action"
            assert dialog.entry.Navigate(wx.NavigationKeyEvent.IsForward)
            assert wx.Window.FindFocus() == ok
            click(ok)
            assert dialog.IsModal() and not dialog.name and len(errors) == 1
            dialog.entry.ChangeValue("existing-remote")
            click(ok)
            assert dialog.IsModal() and not dialog.name and len(errors) == 2
            assert errors[0] != errors[1]
            assert wx.Window.FindFocus() == dialog.entry
            assert dialog.entry.GetValue() == "existing-remote"
            assert dialog.entry.GetSelection() == (0, len("existing-remote"))
            dialog.entry.ChangeValue("new-remote")
            click(ok)
        except BaseException as error:
            failures.append(error)
            dialog.EndModal(wx.ID_CANCEL)

    try:
        wx.CallAfter(inspect)
        response = dialog.ShowModal()
        if failures:
            raise failures[0]
        assert response == wx.ID_OK and dialog.name == "new-remote"
    finally:
        dialog.Destroy()
        parent.Destroy()
        app.Yield()
