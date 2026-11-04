"""Identify actual native package windows independently of changing captions."""

import os
from pathlib import Path

import pytest
import win32gui
import wx


@pytest.mark.native
def test_package_window_uses_owned_native_menu_and_rejects_ambiguity(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from verify_desktop_package import main_window, menu_command

    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    frame = wx.Frame(None, title="A configuration filename")
    decoy = wx.Frame(None, title=frame.GetTitle())
    dialog = wx.Dialog(frame, title=frame.GetTitle())
    menu = wx.MenuBar()
    actions = wx.Menu()
    actions.Append(wx.ID_ANY, "An inserted action")
    command = actions.Append(wx.ID_ANY, "A &target action\tCtrl+T")
    menu.Append(actions, "File")
    frame.SetMenuBar(menu)
    wx.ComboBox(frame, choices=["A saved choice"], style=wx.CB_READONLY)
    try:
        app.Yield()
        assert not frame.IsShown()
        assert main_window(os.getpid()) == frame.GetHandle()
        frame.SetTitle("Another configuration filename")
        assert main_window(os.getpid()) == frame.GetHandle()
        assert main_window(0) is None
        native_menu = win32gui.GetSubMenu(win32gui.GetMenu(frame.GetHandle()), 0)
        # wx exposes signed automatic IDs; WM_COMMAND uses the native low word.
        assert menu_command(native_menu, "A target action") == (
            command.GetId() & 0xFFFF
        )
        with pytest.raises(ValueError, match="Missing or ambiguous"):
            menu_command(native_menu, "An absent action")
        actions.Append(wx.ID_ANY, "A target action")
        with pytest.raises(ValueError, match="Missing or ambiguous"):
            menu_command(native_menu, "A target action")
        other_menu = wx.MenuBar()
        other_menu.Append(wx.Menu(), "File")
        decoy.SetMenuBar(other_menu)
        with pytest.raises(ValueError, match="Ambiguous"):
            main_window(os.getpid())
    finally:
        dialog.Destroy()
        decoy.Destroy()
        frame.Destroy()
        app.Yield()
        app.Destroy()
