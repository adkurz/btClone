"""Native remote actions retain availability, dispatch and keyboard access."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
import win32con
import wx
from native_keyboard_helpers import dispatch_shortcut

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


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    ("state", "backend"),
    [
        ("writable", "sftp"),
        ("writable", "local"),
        ("writable", "alias"),
        ("read_only", "sftp"),
        ("unavailable", "sftp"),
        ("no_rclone", "sftp"),
        ("busy", "sftp"),
        ("closing", "sftp"),
    ],
)
def test_remote_context_actions_and_keyboard_mouse_parity(
    app, monkeypatch, language, state, backend
):
    frame = MainFrame(Translation(language), language)
    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=state == "busy",
        background=False,
        closing=state == "closing",
        configuration=SimpleNamespace(rclone_ready=lambda: state != "no_rclone"),
    )
    controller = RemoteController(owner, SimpleNamespace())
    controller.ready = state not in {"unavailable", "no_rclone"}
    controller.writable = state != "read_only"
    config_id = str(uuid4())
    frame.remotes.render(
        (Remote(str(uuid4()), config_id, "a" * 64, "fixture", backend),)
    )
    frame.remotes.table.Select(0)
    controller.enable()
    expected_actions = [
        "remote_create",
        "remote_edit",
        "remote_test",
        "remote_trust",
        "remote_authorize",
        "remote_dependencies",
        "remote_duplicate",
        "remote_rename",
        "remote_delete",
        "remote_details",
        "remote_refresh",
    ]
    read_only_actions = {
        "remote_test",
        "remote_dependencies",
        "remote_details",
        "remote_refresh",
    }
    enabled = [
        (state == "writable" and (key != "remote_trust" or backend != "local"))
        or (state == "read_only" and key in read_only_actions)
        or (state == "unavailable" and key == "remote_refresh")
        for key in expected_actions
    ]
    captured = []
    invoked = []
    controller.handlers = {
        key: lambda event, key=key: invoked.append(key) for key in controller.captions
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
        create = frame.new_menu.FindItemById(frame.actions["remote_create"])
        assert create.IsEnabled() == enabled[0]
        expected = [controller.captions[key] for key in expected_actions]
        controller.context(wx.ContextMenuEvent())
        rectangle = frame.remotes.table.GetItemRect(0)
        position = frame.remotes.table.ClientToScreen(
            wx.Point(rectangle.x + 8, rectangle.y + 8)
        )
        controller.context(wx.ContextMenuEvent(pos=position))
        context_items = [
            (label, active)
            for key, label, active in zip(
                expected_actions, expected, enabled, strict=True
            )
            if key != "remote_trust" or backend in {"sftp", "alias"}
        ]
        assert captured == [context_items, context_items]
        assert (
            invoked
            == [
                key
                for key, active in zip(expected_actions, enabled, strict=True)
                if active and (key != "remote_trust" or backend in {"sftp", "alias"})
            ]
            * 2
        )
        invoked.clear()
        frame.remotes.table.Focus(0)
        position = frame.remotes.table.ClientToScreen(wx.Point(-1, -1))
        controller.context(wx.ContextMenuEvent(pos=position))
        assert frame.remotes.selected() is None
        empty_items = [(expected[0], enabled[0]), (expected[-1], enabled[-1])]
        assert captured[-1] == empty_items
        assert invoked == [
            key
            for key, active in zip(expected_actions, enabled, strict=True)
            if active and key in {"remote_create", "remote_refresh"}
        ]
        controller.context(wx.ContextMenuEvent())
        assert captured[-1] == captured[-2]
        assert frame.remotes.selected() is None
        frame.remotes.render(())
        controller.context(wx.ContextMenuEvent())
        assert captured[-1] == empty_items
    finally:
        frame.Destroy()
        app.Yield()


def test_remote_list_and_visible_actions(app):
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    panel = frame.remotes
    try:
        frame.Show()
        frame.notebook.SetSelection(frame.notebook.FindPage(panel))
        app.Yield()
        assert panel.table.GetWindowStyle() & wx.LC_REPORT
        assert set(panel.buttons) == {"create", "details"}
        assert {
            child
            for child in panel.GetChildren()
            if isinstance(child, wx.Button) and child.IsShown()
        } == set(panel.buttons.values())
    finally:
        frame.Destroy()
        app.Yield()


@pytest.mark.parametrize("language", [Language.ENGLISH])
@pytest.mark.parametrize(
    "state",
    ["writable", "read_only", "unavailable", "unselected", "busy", "closing", "editor"],
)
def test_f2_rename_respects_action_and_editor_state(app, monkeypatch, language, state):
    frame = MainFrame(Translation(language), language)
    submitted = []
    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=state == "busy",
        background=False,
        closing=state == "closing",
        submit=lambda *args, **kwargs: submitted.append(args),
    )
    controller = RemoteController(owner, SimpleNamespace())
    controller.ready = state != "unavailable"
    controller.writable = state != "read_only"
    frame.remotes.render(
        (Remote(str(uuid4()), str(uuid4()), "a" * 64, "fixture", "local"),)
    )
    if state != "unselected":
        frame.remotes.table.Select(0)
    controller.enable()
    dialogs = []
    show_modal = wx.TextEntryDialog.ShowModal

    def cancel(dialog):
        dialogs.append((dialog.GetTitle(), dialog.GetValue()))
        # Exercise native modal ownership and restoration, not a hidden dialog
        # whose construction leaves its Button focused when ShowModal is mocked.
        wx.CallAfter(dialog.EndModal, wx.ID_CANCEL)
        return show_modal(dialog)

    monkeypatch.setattr(wx.TextEntryDialog, "ShowModal", cancel)
    frame.Show()
    frame.Raise()
    app.Yield()
    focus = frame.remotes.table
    if state == "editor":
        focus = frame.activity_text
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
        app.Yield()
    focus.SetFocus()
    app.Yield()
    try:
        event = wx.KeyEvent(wx.EVT_CHAR_HOOK.typeId)
        event.SetKeyCode(wx.WXK_F2)
        focus.GetEventHandler().ProcessEvent(event)
        assert dialogs == (
            [(frame.translation.gettext("Rename remote"), "fixture")]
            if state == "writable"
            else []
        )
        assert not submitted, "Cancelling F2 rename must not submit a config operation"
    finally:
        frame.Destroy()
        app.Yield()


def test_reload_commands_remain_available_without_a_configuration(app, monkeypatch):
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    owner = SimpleNamespace(
        frame=frame,
        _=frame.translation.gettext,
        busy=False,
        closing=False,
        configuration=SimpleNamespace(rclone_ready=lambda: True),
    )
    controller = RemoteController(owner, SimpleNamespace())
    table = frame.remotes.table
    invoked = []
    monkeypatch.setitem(
        controller.handlers, "remote_refresh", lambda event: invoked.append("reload")
    )

    def choose(menu):
        enabled = [item for item in menu.GetMenuItems() if item.IsEnabled()]
        assert [item.GetItemLabel() for item in enabled] == [
            controller.captions["remote_refresh"]
        ]
        menu.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, enabled[0].GetId()))

    monkeypatch.setattr(table, "PopupMenu", choose)
    frame.Show()
    try:
        table.SetFocus()
        app.Yield()
        for key in (wx.WXK_F10, wx.WXK_WINDOWS_MENU):
            event = wx.KeyEvent(wx.EVT_CHAR_HOOK.typeId)
            event.SetKeyCode(key)
            event.SetShiftDown(key == wx.WXK_F10)
            assert table.ProcessWindowEvent(event)
            assert invoked == ["reload"]
            invoked.clear()
        for key, ctrl in ((win32con.VK_F5, False), (ord("R"), True)):
            dispatch_shortcut(app, table, key, ctrl=ctrl)
            assert invoked == ["reload"]
            invoked.clear()
    finally:
        frame.Destroy()
        app.Yield()


def test_remote_edit_shortcuts_follow_the_active_tab(app, monkeypatch):
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    owner = SimpleNamespace(
        frame=frame, _=frame.translation.gettext, busy=False, closing=False
    )
    controller = RemoteController(owner, SimpleNamespace())
    controller.ready = controller.writable = True
    frame.remotes.render(
        (Remote(str(uuid4()), str(uuid4()), "a" * 64, "fixture", "local"),)
    )
    frame.remotes.table.Select(0)
    controller.enable()
    invoked = []
    monkeypatch.setattr(controller.workflows, "basic", invoked.append)
    monkeypatch.setitem(
        controller.handlers, "remote_edit", lambda event: invoked.append("edit")
    )

    frame.Show()
    try:
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.mounts))
        frame.mounts.table.SetFocus()
        app.Yield()
        assert frame.remotes.selected() is not None
        dispatch_shortcut(app, frame.mounts.table, win32con.VK_F2)
        dispatch_shortcut(app, frame.mounts.table, ord("E"), ctrl=True)
        assert not invoked

        frame.notebook.SetSelection(frame.notebook.FindPage(frame.remotes))
        table = frame.remotes.table
        table.SetFocus()
        app.Yield()
        dispatch_shortcut(app, table, win32con.VK_F2, ctrl=True)
        dispatch_shortcut(app, table, win32con.VK_F2, shift=True)
        assert not invoked
        dispatch_shortcut(app, table, win32con.VK_F2)
        assert invoked == ["rename"]
        dispatch_shortcut(app, table, ord("E"), ctrl=True)
        assert invoked == ["rename", "edit"]
    finally:
        frame.Destroy()
        app.Yield()
