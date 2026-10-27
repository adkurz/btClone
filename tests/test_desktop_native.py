"""Native tray/main-window dispatch, persistence, restoration and safe lifetime."""

import threading
from types import SimpleNamespace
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
from btclone.domain.mounts import MountObservation, MountProfile, MountState
from btclone.domain.remotes import Remote
from btclone.infrastructure.activity import activity_logger
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.settings import SqliteSettings
from btclone.ui.controller import Controller
from btclone.ui.frame import MainFrame
from btclone.ui.mount_form import MountForm


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_tray_and_main_window_lifetime_preferences_and_profile_save(
    app, workspace, language, monkeypatch
):
    cancel = threading.Event()
    service = PreferencesService(SqliteSettings(workspace), WindowsDependencies(cancel))
    frame = MainFrame(Translation(language), language)
    logger = activity_logger(workspace)
    owner = Controller(frame, service, logger, cancel, ())
    frame.Show()
    app.Yield()
    tray = owner.desktop.tray
    try:
        assert tray.installed, "A real Windows notification area is required"
        assert "diagnostics" not in frame.actions
        menu_bar = frame.GetMenuBar()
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
                "refresh",
                "preferences",
                "maintenance",
                "rollback",
                "winfsp_maintenance",
            )
        ]
        assert frame.GetMenuBar().FindItemById(
            frame.actions["exit"]
        ).GetItemLabel() == (
            "Anwendung &beenden\tCtrl+Q"
            if language == Language.GERMAN
            else "E&xit application\tCtrl+Q"
        )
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
        captured = []
        monkeypatch.setattr(
            "btclone.ui.desktop.show_details",
            lambda parent, title, message: captured.append((title, message)),
        )
        owner.desktop.guidance()
        assert captured[-1][0] == frame.translation.gettext(
            "Desktop and recovery guidance"
        )
        assert "RCLONE_CONFIG" in captured[-1][1]
        assert "\n\n{" not in captured[-1][1]
        assert wx.Window.FindFocus() == frame.summary_details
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
            assert owner.desktop.hide()
            assert not frame.IsShown()
            assert tray.ProcessEvent(wx.adv.TaskBarIconEvent(event_type, tray))
            app.Yield()
            assert frame.IsShown() and not frame.IsIconized() and not owner.closing
            assert frame.notebook.GetCurrentPage() == frame.overview
            assert wx.Window.FindFocus() == frame.summary_details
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
        assert frame.mounts.table.GetItemText(0, 6) == frame.translation.gettext("On")
        dispatched = []
        owner.mounts = SimpleNamespace(
            loaded=True,
            enable=lambda: None,
            availability=lambda profile: {
                "start": False,
                "stop": True,
                "remount": True,
                "details": True,
            },
            handlers={
                key: lambda event, key=key: dispatched.append(key)
                for key in ("start", "stop", "remount", "details")
            },
        )
        owner.winfsp_ready = True
        owner.remotes = SimpleNamespace(ready=True, config_id=profile.config_id)
        for action in owner.mounts.handlers:
            frame.GetMenuBar().Enable(frame.actions["mount_" + action], True)
        menu = tray.CreatePopupMenu()
        try:
            submenu = next(
                item.GetSubMenu() for item in menu.GetMenuItems() if item.GetSubMenu()
            )
            assert not submenu.GetMenuItems()[0].IsEnabled()
            assert all(item.IsEnabled() for item in list(submenu.GetMenuItems())[1:])
        finally:
            menu.Destroy()
        owner.desktop.mount_action(profile.profile_id, "stop")
        assert dispatched == ["stop"]
        assert frame.mounts.selected() == profile
        frame.GetMenuBar().Enable(frame.actions["mount_stop"], False)
        owner.desktop.mount_action(profile.profile_id, "stop")
        owner.desktop.mount_action(str(uuid4()), "stop")
        assert dispatched == ["stop"]
        owner.busy = True
        owner.desktop.mount_action(profile.profile_id, "remount")
        owner.busy = False
        assert dispatched == ["stop"]
        owner.mounts = None
        owner.remotes = None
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
        assert wx.Window.FindFocus() == frame.activity_text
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
