"""Concise native remote captions retain plural actions and menu parity."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
import wx

from btclone.domain.models import Language
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.ui.frame import MainFrame
from btclone.ui.remote_controller import RemoteController

pytestmark = pytest.mark.native


@pytest.fixture(scope="module")
def app():
    application = wx.App(False)
    application.SetExitOnFrameDelete(False)
    yield application
    application.Destroy()


@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
@pytest.mark.parametrize("state", ["writable", "read_only", "unavailable"])
def test_concise_remote_menus(app, monkeypatch, language, state):
    frame = MainFrame(Translation(language), language)
    owner = SimpleNamespace(
        frame=frame, _=frame.translation.gettext, busy=False, closing=False
    )
    controller = RemoteController(owner, SimpleNamespace())
    controller.ready = state != "unavailable"
    controller.writable = state == "writable"
    frame.remotes.render(
        (Remote(str(uuid4()), str(uuid4()), "a" * 64, "fixture", "local"),)
    )
    frame.remotes.table.Select(0)
    controller.enable()
    expected = (
        [
            "&Add...\tCtrl+N",
            "&Edit...\tCtrl+E",
            "&Test...",
            "Authorize &again...",
            "Dependent re&motes...",
            "D&uplicate...",
            "&Rename...",
            "&Remove...",
            "&Details...",
            "Re&load remotes",
        ]
        if language == Language.ENGLISH
        else [
            "&Hinzufügen...\tCtrl+N",
            "&Bearbeiten...\tCtrl+E",
            "&Testen...",
            "Erneut &autorisieren...",
            "Abhängige &Verbindungen...",
            "&Duplizieren...",
            "&Umbenennen...",
            "Ent&fernen...",
            "&Details...",
            "Verbindungen &neu laden",
        ]
    )
    enabled = {
        "writable": [True] * 10,
        "read_only": [False, False, True, False, True, False, False, False, True, True],
        "unavailable": [False] * 10,
    }[state]
    main_menu = frame.GetMenuBar().GetMenu(1)
    captured = []
    invoked = []
    controller.handlers = {
        key: lambda event, key=key: invoked.append(key) for key in frame.remote_captions
    }

    def capture(menu):
        captured.append(
            [(item.GetItemLabel(), item.IsEnabled()) for item in menu.GetMenuItems()]
        )
        for item in menu.GetMenuItems():
            if item.IsEnabled():
                menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId()))

    monkeypatch.setattr(frame.remotes.table, "PopupMenu", capture)
    frame.Show()
    app.Yield()
    try:
        assert [item.GetItemLabel() for item in main_menu.GetMenuItems()] == expected
        assert [item.IsEnabled() for item in main_menu.GetMenuItems()] == enabled
        assert frame.remote_captions["remote_delete"] == frame.mount_captions["delete"]
        controller.context(wx.ContextMenuEvent())
        rectangle = frame.remotes.table.GetItemRect(0)
        position = frame.remotes.table.ClientToScreen(
            wx.Point(rectangle.x + 8, rectangle.y + 8)
        )
        controller.context(wx.ContextMenuEvent(pos=position))
        context_items = list(
            zip([s.split("\t")[0] for s in expected], enabled, strict=True)
        )
        assert captured == [context_items, context_items]
        assert (
            invoked
            == [
                key
                for key, active in zip(controller.handlers, enabled, strict=True)
                if active
            ]
            * 2
        )
    finally:
        frame.Destroy()
        app.Yield()
