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
    form = RemoteForm(parent, editor(), translation)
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
            # Tab out and Shift+Tab back must reach the edit, never its panel.
            assert form.name.Navigate(wx.NavigationKeyEvent.IsForward)
            assert wx.Window.FindFocus() != form.pages[0]
            assert wx.Window.FindFocus().Navigate(wx.NavigationKeyEvent.IsBackward)
            assert wx.Window.FindFocus() == form.name
            form.name.ChangeValue("new-remote")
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
