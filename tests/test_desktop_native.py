"""Native tray/main-window dispatch, persistence, restoration and safe lifetime."""

import threading
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import ANY, Mock
from uuid import uuid4

import pytest
import win32con
import wx
import wx.adv
from native_keyboard_helpers import keyboard_modifiers, post_key
from test_native import app as app
from test_native import pump

from btclone.application.services import PreferencesService
from btclone.domain.models import Issue, Language
from btclone.domain.mounts import (
    MountObservation,
    MountProfile,
    MountState,
    WriteStatus,
)
from btclone.domain.remotes import Remote
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.mount_controller import MountController
from btclone.ui.mount_form import MountForm
from btclone.ui.tray import TrayIcon


@pytest.mark.native
def test_tray_timer_refreshes_while_main_window_is_hidden(app, monkeypatch):
    tooltips = []

    def record_tooltip(tray, icon, tooltip):
        tooltips.append(tooltip)
        return wx.adv.TaskBarIcon.SetIcon(tray, icon, tooltip)

    monkeypatch.setattr(TrayIcon, "SetIcon", record_tooltip)
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH, version="1.2")
    tray = TrayIcon(SimpleNamespace(owner=SimpleNamespace(frame=frame)))
    timer = tray.timer
    try:
        assert tray.installed, "A real Windows notification area is required"
        assert timer.IsRunning() and timer.GetInterval() == 1000
        initial = tray.tooltip
        assert tooltips == ["", initial]
        assert initial.startswith("btClone 1.2 – ")
        frame.mounts.observations["mounted"] = MountObservation(
            "mounted",
            MountState.MOUNTED,
            pid=123,
            ready=True,
            writes=WriteStatus(uploading=1),
        )
        pump(app, lambda: tray.tooltip != initial)
        assert tray.installed and not frame.IsShown()
        assert len(tray.tooltip.splitlines()) == 2
        assert tray.tooltip.startswith("btClone 1.2 – ")
        mounted = tray.tooltip
        frame.mounts.observations.clear()
        pump(app, lambda: tray.tooltip == initial)
        assert tooltips == ["", initial, mounted, initial]
        assert tray.installed and not frame.IsShown()
    finally:
        tray.dispose()
        assert not timer.IsRunning()
        frame.Destroy()
        app.Yield()


@pytest.mark.native
def test_tray_removes_unnamed_icon_if_initial_tooltip_fails(app, monkeypatch):
    def reject_tooltip(tray, icon, tooltip):
        if tooltip:
            assert tray.IsIconInstalled()
            return False
        return wx.adv.TaskBarIcon.SetIcon(tray, icon, tooltip)

    monkeypatch.setattr(TrayIcon, "SetIcon", reject_tooltip)
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    tray = TrayIcon(SimpleNamespace(owner=SimpleNamespace(frame=frame)))
    try:
        assert not tray.installed
        assert not tray.IsIconInstalled()
        assert not tray.timer.IsRunning()
    finally:
        tray.dispose()
        frame.Destroy()
        app.Yield()


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_tray_and_main_window_lifetime_preferences_and_profile_save(
    app, workspace, language, monkeypatch
):
    cancel = threading.Event()
    store = SqliteSettings(workspace)
    store.save(replace(store.load(), toggle_window_hotkey="CTRL+SHIFT+ALT+F23"))
    service = PreferencesService(store, WindowsDependencies(cancel))
    frame = MainFrame(Translation(language), language)
    logger = activity_logger(workspace)
    owner = Controller(frame, service, logger, cancel, ())
    frame.Show()
    app.Yield()
    tray = owner.desktop.tray
    try:
        assert tray.installed, "A real Windows notification area is required"
        assert owner.desktop.hotkey.issue == Issue.NONE, "Test shortcut unavailable"
        assert "diagnostics" not in frame.actions
        menu_bar = frame.GetMenuBar()
        assert [
            menu_bar.GetMenuLabelText(i) for i in range(menu_bar.GetMenuCount())
        ] == ["File", "Tools", "Help"]
        file_index = menu_bar.FindMenu(frame.translation.gettext("&File"))
        assert file_index != wx.NOT_FOUND
        file_menu = menu_bar.GetMenu(file_index)
        hide_id = frame.actions["hide"]
        new, hide, exit_item = file_menu.GetMenuItems()
        new_menu = new.GetSubMenu()
        assert new_menu is not None
        create_ids = [
            frame.actions[key]
            for key in (
                "remote_create",
                "mount_create",
                "transfer_create",
                "transfer_temporary",
            )
        ]
        assert [item.GetId() for item in new_menu.GetMenuItems()] == create_ids
        assert not any(item.IsEnabled() for item in new_menu.GetMenuItems())
        for index in range(menu_bar.GetMenuCount()):
            if index != file_index:
                menu = menu_bar.GetMenu(index)
                assert all(
                    menu.FindItemById(identity) is None for identity in create_ids
                )
        assert [hide.GetId(), exit_item.GetId()] == [
            hide_id,
            frame.actions["exit"],
        ]
        assert file_menu.FindItemById(hide_id).IsEnabled()
        help_menu = menu_bar.GetMenu(menu_bar.GetMenuCount() - 1)
        assert [
            item.GetId() for item in help_menu.GetMenuItems() if not item.IsSeparator()
        ] == [
            frame.actions[key]
            for key in ("manual", "changelog", "rclone_help", "winfsp_help", "about")
        ]
        manual = help_menu.FindItemById(frame.actions["manual"])
        assert manual.GetAccel().GetKeyCode() == wx.WXK_F1
        tools_index = next(
            i
            for i in range(menu_bar.GetMenuCount())
            if menu_bar.GetMenu(i).FindItemById(frame.actions["installations"])
        )
        assert menu_bar.GetMenuLabel(tools_index) == frame.translation.gettext("&Tools")
        tools = menu_bar.GetMenu(tools_index)
        assert [item.GetId() for item in tools.GetMenuItems()] == [
            frame.actions[key]
            for key in (
                "installations",
                "configuration",
                "preferences",
            )
        ]
        assert frame.GetMenuBar().FindItemById(
            frame.actions["exit"]
        ).GetItemLabel() == ("E&xit application\tCtrl+Q")
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        app.Yield()
        frame.summary_details.SetFocus()
        app.Yield()
        opened_documents = []
        monkeypatch.setattr(frame, "_open_document", opened_documents.append)
        with keyboard_modifiers():
            post_key(frame.summary_details, win32con.VK_F1)
            pump(app, lambda: opened_documents == ["manual"])
        owner.open_installations()
        app.Yield()
        with keyboard_modifiers():
            post_key(frame.installation_window.rclone_list, win32con.VK_F1)
            pump(app, lambda: opened_documents == ["manual", "manual"])
        frame.installation_window.Close()
        app.Yield()
        with keyboard_modifiers((win32con.VK_CONTROL,)):
            post_key(frame.summary_details, ord("L"))
            pump(app, lambda: frame.notebook.GetCurrentPage() == frame.activity)
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.overview))
        frame.summary_details.SetFocus()

        def save_preferences():
            view = frame.preferences_window
            view.close_to_tray.SetValue(True)
            event = wx.CommandEvent(wx.EVT_BUTTON.typeId, wx.ID_OK)
            view.ok.GetEventHandler().ProcessEvent(event)

        wx.CallLater(10, save_preferences)
        owner.desktop.open_preferences()
        assert service.store.load().close_to_tray
        frame.installation_window.Show()
        frame.Close()
        app.Yield()
        assert not frame.IsShown() and not frame.installation_window.IsShown()
        assert not owner.closing
        errors = []
        monkeypatch.setattr(
            "btclone.ui.controller.show_error", lambda *args: errors.append(args)
        )
        owner.error(Issue.CHECK_FAILED)
        assert not errors and not frame.IsShown()
        assert frame.GetStatusBar().GetStatusText()
        owner.desktop.restore()
        frame.Close()
        app.Yield()
        assert not frame.IsShown() and not owner.closing
        owner.desktop.restore()
        app.Yield()
        assert frame.IsShown() and not owner.closing
        # Default icon activation and the existing double-click both restore
        # the hidden window without changing the selected page or its focus.
        for event_type in (
            wx.adv.wxEVT_TASKBAR_LEFT_UP,
            wx.adv.wxEVT_TASKBAR_LEFT_DCLICK,
        ):
            assert frame.ProcessEvent(wx.CommandEvent(wx.EVT_MENU.typeId, hide_id))
            assert not frame.IsShown()
            assert tray.ProcessEvent(wx.adv.TaskBarIconEvent(event_type, tray))
            app.Yield()
            assert frame.IsShown() and not frame.IsIconized() and not owner.closing
            assert frame.notebook.GetCurrentPage() == frame.overview
        owner.closing = True
        try:
            assert owner.desktop.hide()
            tray.ProcessEvent(
                wx.adv.TaskBarIconEvent(wx.adv.wxEVT_TASKBAR_LEFT_UP, tray)
            )
            app.Yield()
            assert not frame.IsShown()
        finally:
            owner.closing = False
            owner.desktop.restore()
        # A lost tray icon must make close behave as safe Exit, never hide.
        tray.installed = False
        assert not owner.desktop.hide() and frame.IsShown()
        tray.installed = True

        profile = MountProfile(
            *(str(uuid4()) for _ in range(3)), "native & profile", automount=True
        )
        frame.mounts.render(
            (profile,),
            (
                MountObservation(
                    profile.profile_id, MountState.MOUNTED, pid=123, ready=True
                ),
            ),
            {},
        )
        assert frame.mounts.table.GetItemText(0, 7) == frame.translation.gettext("On")
        remote = Remote(profile.config_id, profile.remote_id, "a" * 64, "disk", "local")
        form = MountForm(frame, frame.translation, (remote,), profile)
        try:
            assert form.automount.GetValue()
            assert form.automount.GetLabel() == frame.translation.gettext(
                "Mount &automatically when btClone starts with Windows"
            )
            form.automount.SetValue(False)
            wx.CallAfter(form.save, wx.CommandEvent())
            assert form.ShowModal() == wx.ID_OK
            assert not form.result.automount
        finally:
            form.Destroy()
        # Explicit Exit must bypass close-to-tray even from a native text input.
        frame.notebook.SetSelection(frame.notebook.FindPage(frame.activity))
        frame.activity_text.SetFocus()
        app.Yield()
        with keyboard_modifiers((win32con.VK_CONTROL,)):
            post_key(frame.activity_text, ord("Q"))
            pump(app, lambda: owner.closing)
    finally:
        owner.mounts = None
        owner.remotes = None
        owner.desktop.exit()
        app.Yield()
        assert owner.closing
        for handler in logger.handlers:
            handler.close()


@pytest.mark.native
@pytest.mark.parametrize("minimized", [True, False], ids=["minimized", "hidden"])
def test_tray_mount_commands_keep_main_window_state(
    app, workspace, monkeypatch, minimized
):
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    frame = MainFrame(Translation(Language.ENGLISH), Language.ENGLISH)
    logger = activity_logger(workspace)
    owner = Controller(frame, service, logger, cancel, ())
    owner.timer.Stop()
    other = MountProfile(*(str(uuid4()) for _ in range(3)), "other profile")
    target = MountProfile(str(uuid4()), other.config_id, other.remote_id, "tray target")
    process = Mock()
    backend = SimpleNamespace(
        cancel=cancel,
        store=SimpleNamespace(path=workspace / "mounts"),
        processes={target.profile_id: process},
    )
    owner.remotes = SimpleNamespace(ready=True, config_id=target.config_id)
    owner.winfsp_ready = True
    owner.mounts = ui = MountController(owner, backend)
    mounted = MountObservation(
        target.profile_id, MountState.MOUNTED, pid=123, ready=True
    )
    ui.render(((other, target), (mounted,)))
    frame.mounts.table.Select(0)
    frame.Show()
    app.Yield()
    page = frame.notebook.GetCurrentPage()
    owner.submit = Mock()
    prompts = []
    accepted = False

    def confirm(dialog):
        # wxMSW may keep a wx parent while skipping it as the native modal owner.
        assert dialog.HasFlag(wx.DIALOG_NO_PARENT)
        assert frame.IsShown() == frame.IsIconized() == minimized
        prompts.append(dialog.GetTitle())
        return wx.ID_YES if accepted else wx.ID_NO

    monkeypatch.setattr(wx.MessageDialog, "ShowModal", confirm)
    try:
        if minimized:
            frame.Iconize(True)
        else:
            assert owner.desktop.hide()
        app.Yield()
        error_dialog = Mock()
        monkeypatch.setattr("btclone.ui.controller.show_error", error_dialog)
        owner.error(Issue.CHECK_FAILED)
        error_dialog.assert_not_called()
        assert frame.GetStatusBar().GetStatusText()
        menu = owner.desktop.tray.CreatePopupMenu()
        try:
            submenu = [
                item.GetSubMenu() for item in menu.GetMenuItems() if item.GetSubMenu()
            ][1]
            start, stop, remount, details, force = submenu.GetMenuItems()
            assert not start.IsEnabled() and stop.IsEnabled() and remount.IsEnabled()
            assert force.IsEnabled()

            def invoke(item):
                assert submenu.ProcessEvent(
                    wx.CommandEvent(wx.EVT_MENU.typeId, item.GetId())
                )
                app.Yield()
                assert frame.IsShown() == frame.IsIconized() == minimized
                assert frame.notebook.GetCurrentPage() == page
                assert frame.mounts.selected() == other

            # A menu item can become unavailable after its popup was built.
            owner.busy = True
            invoke(stop)
            assert not prompts
            invoke(force)
            process.request_force_stop.assert_not_called()
            owner.busy = False
            invoke(stop)
            invoke(remount)
            assert len(prompts) == 3
            owner.submit.assert_not_called()

            seen = []
            original_modal = wx.Dialog.ShowModal

            def review(dialog):
                def close():
                    seen.append(
                        (dialog.GetParent(), frame.IsShown(), frame.IsIconized())
                    )
                    dialog.EndModal(wx.ID_OK)

                wx.CallAfter(close)
                return original_modal(dialog)

            monkeypatch.setattr(wx.Dialog, "ShowModal", review)
            invoke(details)
            assert seen == [(None, minimized, minimized)]

            accepted = True
            backend.stop = Mock(
                return_value=replace(
                    mounted, state=MountState.BLOCKED, issue=Issue.MOUNT_WRITES
                ),
            )
            owner.submit.side_effect = lambda work, complete, code, **kwargs: complete(
                work()
            )
            ui.reload = Mock()
            invoke(stop)
            assert len(prompts) == 5
            pump(app, lambda: process.request_force_stop.called)
            process.request_force_stop.assert_called_once_with()
            backend.stop.assert_called_once_with(
                target.profile_id, writers_closed=True, cancel=ANY
            )
            ui.render(((other,), ()))
            invoke(stop)
            assert len(prompts) == 5
        finally:
            menu.Destroy()
    finally:
        owner._dispose()
        app.Yield()
        for handler in logger.handlers:
            handler.close()
