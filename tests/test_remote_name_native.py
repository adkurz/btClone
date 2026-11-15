"""Real Windows focus and keyboard navigation for the new-remote name."""

import pytest
import win32con
import win32gui
import wx
from test_remote_assistant import click, editor

from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui.remote_form import RemoteForm


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_new_remote_name_focus_and_tab_order(app, language):
    parent = wx.Frame(None)
    translation = Translation(language).gettext
    changes = []
    form = RemoteForm(parent, editor(), translation, on_change_type=changes.append)
    failures = []

    def inspect():
        try:
            assert wx.Window.FindFocus() == form.name
            assert form.name.AcceptsFocusFromKeyboard()
            assert form.name.IsEnabled()
            assert form.name.IsEditable()
            handle = form.name.GetHandle()
            assert win32gui.GetClassName(handle) == "Edit"
            style = win32gui.GetWindowLong(handle, win32con.GWL_STYLE)
            assert style & win32con.WS_TABSTOP
            assert not style & win32con.ES_READONLY
            children = list(form.pages[0].GetChildren())
            label = children[children.index(form.name) - 1]
            assert isinstance(label, wx.StaticText)
            assert label.GetLabel() == translation("&Remote name")
            # Tab reaches the type action and then the first setting.
            assert form.name.Navigate(wx.NavigationKeyEvent.IsForward)
            change_type = wx.Window.FindFocus()
            assert isinstance(change_type, wx.Button)
            click(change_type)
            assert changes == [form]
            assert change_type.Navigate(wx.NavigationKeyEvent.IsForward)
            url = form.inputs["url", ""].control
            assert wx.Window.FindFocus() == url and url.IsShownOnScreen()
            assert url.Navigate(wx.NavigationKeyEvent.IsBackward)
            assert wx.Window.FindFocus() == change_type
            assert change_type.Navigate(wx.NavigationKeyEvent.IsBackward)
            assert wx.Window.FindFocus() == form.name
            form.name.ChangeValue("new-remote")
            url.ChangeValue("https://example.invalid")
            click(form.next)
            assert form.step == 1
            click(form.back)
            assert form.step == 0
            assert wx.Window.FindFocus() == form.name
        except BaseException as error:
            failures.append(error)
        finally:
            form.EndModal(wx.ID_CANCEL)

    try:
        wx.CallAfter(inspect)
        assert form.ShowModal() == wx.ID_CANCEL
        if failures:
            raise failures[0]
    finally:
        form.dispose()
        parent.Destroy()
        app.Yield()
