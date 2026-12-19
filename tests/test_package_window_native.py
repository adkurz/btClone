"""Identify actual native package windows independently of changing captions."""

import ctypes
import os
import sys
from pathlib import Path
from threading import current_thread, main_thread

import pytest
import win32gui
import wx
import wx.adv
from test_native import app as app
from test_native import pump

from btclone.domain.models import Language
from btclone.infrastructure import documentation, live_region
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
@pytest.mark.parametrize("version", ["2.3.4rc2", None])
def test_help_about_uses_wx_dialog_with_running_version(app, monkeypatch, version):
    shown = []
    monkeypatch.setattr(
        wx.adv, "AboutBox", lambda info, parent: shown.append((info, parent))
    )
    frame = frame_module.MainFrame(
        Translation(Language.ENGLISH), Language.ENGLISH, version=version
    )
    try:
        menus = frame.GetMenuBar()
        separator, about = menus.GetMenu(menus.FindMenu("Help")).GetMenuItems()[-2:]
        assert separator.IsSeparator()
        assert about.GetId() == wx.ID_ABOUT and about.IsEnabled()
        assert frame.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, wx.ID_ABOUT))
        [(info, parent)] = shown
        assert parent is frame
        assert isinstance(info, wx.adv.AboutDialogInfo)
        assert info.GetName() == "btClone"
        assert info.GetVersion() == (version or frame.translation.gettext("Unknown"))
        assert info.GetDevelopers() and info.GetCopyright() and info.GetLicence()
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.native
def test_about_read_only_fields_expose_their_pane_names(app):
    frame = frame_module.MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    fields = []

    def inspect_about():
        dialog = next(
            w
            for w in wx.GetTopLevelWindows()
            if isinstance(w, wx.Dialog) and w.IsModal()
        )
        try:
            panes = [
                pane
                for panel in dialog.GetChildren()
                for pane in panel.GetChildren()
                if isinstance(pane, wx.CollapsiblePane)
            ]
            for pane in panes:
                pane.Expand()
                for field in pane.GetPane().GetChildren():
                    if isinstance(field, wx.TextCtrl):
                        fields.append(
                            (
                                pane.GetLabelText(),
                                _accessible_name(field),
                                field.IsEditable(),
                            )
                        )
        finally:
            dialog.EndModal(wx.ID_OK)

    try:
        wx.CallAfter(inspect_about)
        assert frame.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, wx.ID_ABOUT))
        assert len(fields) == len({caption for caption, _, _ in fields}) == 2
        for caption, name, editable in fields:
            assert caption and name == caption
            assert not editable
    finally:
        frame.Destroy()
        app.Yield()


def _accessible_name(field):
    """Read MSAA's name for CHILDID_SELF, independent of the wx window name."""
    get_name = ctypes.WINFUNCTYPE(
        ctypes.c_long, live_region._Variant, ctypes.POINTER(ctypes.c_void_p)
    )(10, "get_accName")
    accessible = ctypes.c_void_p()
    name = ctypes.c_void_p()
    with live_region._com_apartment():
        live_region._check_hresult(
            live_region._accessible_from_window(
                field.GetHandle(),
                live_region._OBJID_CLIENT,
                ctypes.byref(live_region._IID_ACCESSIBLE),
                ctypes.byref(accessible),
            )
        )
        try:
            child = live_region._Variant(vt=live_region._VT_I4)
            live_region._check_hresult(get_name(accessible, child, ctypes.byref(name)))
            return ctypes.wstring_at(name) if name else None
        finally:
            live_region._free_bstr(name)
            live_region._release(accessible)


@pytest.mark.native
@pytest.mark.parametrize("document", ["manual", "changelog"])
@pytest.mark.parametrize("frozen", [False, True])
@pytest.mark.parametrize("missing", [False, True])
def test_help_menu_opens_document_or_shows_error(
    app, monkeypatch, tmp_path, document, frozen, missing
):
    root = tmp_path / "btClone ä"
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    if frozen:
        bundle = root / "_internal"
        monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
        directory = bundle / "docs"
    else:
        monkeypatch.setattr(
            documentation,
            "__file__",
            str(root / "src/btclone/infrastructure/documentation.py"),
        )
        directory = root / "target/documentation"
    path = directory / f"{document}-en.html"
    path.parent.mkdir(parents=True)
    (path.parent / f"{document}-de.html").touch()
    if not missing:
        path.touch()
    opened, errors = [], []

    def startfile(path):
        opened.append((path, current_thread()))

    monkeypatch.setattr(os, "startfile", startfile)
    monkeypatch.setattr(frame_module, "show_details", lambda *args: errors.append(args))
    frame = frame_module.MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    try:
        menus = frame.GetMenuBar()
        help_menu = menus.GetMenu(menus.FindMenu("Help"))
        manual, changelog, separator, *_ = help_menu.GetMenuItems()
        assert manual.GetId() == frame.actions["manual"]
        assert changelog.GetId() == frame.actions["changelog"]
        assert separator.IsSeparator()
        command_id = frame.actions[document]
        assert frame.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, command_id))
        assert not menus.IsEnabled(command_id)
        pump(app, lambda: menus.IsEnabled(command_id))
        assert bool(errors) == missing
        if missing:
            assert not opened
            assert errors[0][0] is frame
        else:
            [(opened_path, thread)] = opened
            assert opened_path == path
            assert thread is not main_thread()
    finally:
        frame.Destroy()
        app.Yield()
