"""Real Windows focus and read-only remote-name regressions; no NVDA claim."""

import pytest
import win32con
import win32gui
import wx
from test_remote_assistant import click, editor

from rclone_manager.domain.models import Language
from rclone_manager.infrastructure.localization import Translation
from rclone_manager.ui.remote_form import RemoteForm


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("editing", [False, True])
def test_remote_name_focus_tab_order_and_read_only_state(app, language, editing):
    parent = wx.Frame(None)
    translation = Translation(language).gettext
    form = RemoteForm(parent, editor(editing=editing), translation)
    failures = []

    def inspect():
        try:
            assert wx.Window.FindFocus() == form.name
            assert form.name.AcceptsFocusFromKeyboard()
            assert form.name.IsEnabled()
            assert form.name.IsEditable() == (not editing)
            handle = form.name.GetHandle()
            assert win32gui.GetClassName(handle) == "Edit"
            style = win32gui.GetWindowLong(handle, win32con.GWL_STYLE)
            assert style & win32con.WS_TABSTOP
            assert bool(style & win32con.ES_READONLY) == editing
            children = list(form.pages[0].GetChildren())
            label = children[children.index(form.name) - 1]
            assert isinstance(label, wx.StaticText)
            assert label.GetLabel() == translation("&Remote name")
            # Tab out and Shift+Tab back must reach the edit, never its panel.
            assert form.name.Navigate(wx.NavigationKeyEvent.IsForward)
            assert wx.Window.FindFocus() != form.pages[0]
            assert wx.Window.FindFocus().Navigate(wx.NavigationKeyEvent.IsBackward)
            assert wx.Window.FindFocus() == form.name
            if editing:
                original = form.name.GetValue()
                win32gui.SendMessage(handle, win32con.WM_CHAR, ord("x"), 0)
                assert form.name.GetValue() == original
            else:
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
