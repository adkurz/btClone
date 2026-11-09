"""Identify actual native package windows independently of changing captions."""

import os
import sys
from pathlib import Path

import pytest
import win32gui
import wx
from test_native import app as app

from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui import frame as frame_module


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


@pytest.mark.native
@pytest.mark.parametrize(
    ("document", "label"), [("manual", "User manual"), ("changelog", "View changelog")]
)
@pytest.mark.parametrize("missing", [False, True])
def test_packaged_help_menu_opens_document_or_shows_error(
    app, monkeypatch, tmp_path, document, label, missing
):
    bundle = tmp_path / "btClone Portable ä" / "_internal"
    path = bundle / f"docs/{document}-en.html"
    path.parent.mkdir(parents=True)
    (path.parent / f"{document}-de.html").touch()
    if not missing:
        path.touch()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    opened, errors = [], []

    def startfile(path):
        with path.open("rb"):
            opened.append(path)

    monkeypatch.setattr(os, "startfile", startfile)
    monkeypatch.setattr(frame_module, "show_details", lambda *args: errors.append(args))
    frame = frame_module.MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    try:
        menus = frame.GetMenuBar()
        command_id = menus.FindMenuItem("Help", label)
        assert command_id != wx.NOT_FOUND
        assert frame.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, command_id))
        assert opened == ([] if missing else [path])
        assert bool(errors) == missing
    finally:
        frame.Destroy()
        app.Yield()
