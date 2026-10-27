"""Desktop lifetime, explicit preferences, login continuation and recovery guidance."""

from typing import TYPE_CHECKING

import wx

from btclone.application.login_mounts import LoginMounts, LoginResult
from btclone.domain.configuration import ConfigView
from btclone.domain.models import Issue, NotificationMode, OperationError, Settings
from btclone.infrastructure.startup import LoginRegistration
from btclone.ui.desktop_hotkey import DesktopHotkey
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
from btclone.ui.preferences_dialog import PreferencesDialog
from btclone.ui.tray import TrayIcon

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class DesktopIntegration:
    def __init__(
        self, owner: Controller, registration: LoginRegistration | None, login: bool
    ) -> None:
        self.owner, self.registration, self.login = owner, registration, login
        self.login_pending = login
        self.login_ready = False
        self.login_config_id = ""
        self.exit_requested = False
        self.registration_issue = Issue.NONE
        self.registered = False
        self.preferences_used = False
        self.last_focus = None
        self.login_mounts = LoginMounts(owner.mounts.service) if owner.mounts else None
        self.tray = TrayIcon(self)
        frame = owner.frame
        self._bind_preferences()
        self.hotkey = DesktopHotkey(self)
        frame.Bind(wx.EVT_MENU, lambda event: self.hide(), id=frame.actions["hide"])
        frame.Bind(wx.EVT_MENU, self.guidance, id=frame.actions["desktop_help"])
        if not self.tray.installed:
            frame.GetMenuBar().Enable(frame.actions["hide"], False)
            frame.preferences_window.desktop_status.set_text(
                issue_text(Issue.TRAY, owner._)
            )

    def _bind_preferences(self) -> None:
        view = self.owner.frame.preferences_window
        view.ok.Bind(wx.EVT_BUTTON, lambda event: self.save(close=True))
        view.apply.Bind(wx.EVT_BUTTON, lambda event: self.save())

    def check_registration(self) -> None:
        """Worker-only read; never repair Windows settings without Save consent."""
        try:
            self.registered = bool(self.registration and self.registration.enabled())
            self.registration_issue = Issue.NONE
        except OperationError as exc:
            self.registration_issue = exc.issue

    def render_registration(self) -> None:
        view = self.owner.frame.preferences_window
        view.repair = (
            self.registration_issue != Issue.NONE
            or self.registered != self.owner.service.settings.login_startup
        )
        if view.repair:
            view.desktop_status.set_text(issue_text(Issue.LOGIN_STARTUP, self.owner._))
        elif not self.tray.installed:
            view.desktop_status.set_text(issue_text(Issue.TRAY, self.owner._))
        else:
            view.desktop_status.set_text(
                self.owner._(
                    "Hiding keeps mounts and supervision running. Exit application stops mounts safely or lets you cancel. Login startup opens in the notification area when available; choose automount separately in each profile."
                )
            )
        self.hotkey.render()
        view.update_buttons()

    def restore(self) -> None:
        if not self.owner.closing:
            self.owner.frame.activate()
            self.hotkey.binding.foreground()
            target = self.last_focus
            if target and not target.IsBeingDeleted() and target.IsShownOnScreen():
                target.SetFocus()

    def show_page(self, page: wx.Window) -> None:
        if self.owner.closing:
            return
        self.restore()
        self.owner._page(page)

    def hide(self) -> bool:
        frame = self.owner.frame
        for window in wx.GetTopLevelWindows():
            if isinstance(window, wx.Dialog) and window.IsModal():
                window.Raise()
                return False
        if self.tray.installed:
            focus = wx.Window.FindFocus()
            if focus and frame.IsDescendant(focus):
                self.last_focus = focus
            # Keep modeless state without leaving a floating child behind or
            # turning the user's close-to-tray preference into application Exit.
            frame.installation_window.Hide()
            if self.owner.configuration:
                self.owner.configuration.view.Hide()
            frame.Hide()
            return True
        frame.SetStatusText(issue_text(Issue.TRAY, self.owner._))
        return False

    def exit(self) -> None:
        if self.owner.closing:
            return
        if self.owner.frame.preferences_window.IsModal():
            self.owner.frame.preferences_window.Raise()
            return
        self.restore()
        self.exit_requested = True
        self.owner.frame.Close()

    def mount_action(self, identity: str, action: str) -> None:
        owner = self.owner
        if owner.closing or owner.busy or owner.mounts is None:
            return
        row = next(
            (
                i
                for i, p in enumerate(owner.frame.mounts.rows)
                if p.profile_id == identity
            ),
            None,
        )
        if row is None:
            return
        self.restore()
        table = owner.frame.mounts.table
        previous = table.GetFirstSelected()
        if previous >= 0:
            table.Select(previous, False)
        table.Select(row)
        table.Focus(row)
        owner.frame.notebook.SetSelection(
            owner.frame.notebook.FindPage(owner.frame.mounts)
        )
        table.SetFocus()
        owner.mounts.enable()
        if owner.frame.GetMenuBar().IsEnabled(owner.frame.actions["mount_" + action]):
            owner.mounts.handlers[action](None)

    def configuration_loaded(self, view: ConfigView) -> None:
        if not self.login_pending:
            return
        self.login_pending = False
        self.login_config_id = view.binding.config_id if view.binding else ""
        self.login_ready = bool(
            self.owner.service.settings.login_startup and self.login_mounts
        )

    def poll(self) -> None:
        if (
            self.login_ready
            and not self.owner.busy
            and not self.owner.closing
            and self.login_mounts
        ):
            self.login_ready = False
            if self.owner.mounts:
                self.owner.mounts.starting = True
            self.owner.submit(
                lambda: self.login_mounts.run(self.login_config_id),
                self.login_completed,
                "login",
            )
        self.tray.update()

    def login_completed(self, result: LoginResult) -> None:
        # Controller.submit already delivers the latest worker configuration
        # before this continuation. A later profile may have refreshed tokens or
        # revoked readiness; never overwrite that view with the initial snapshot.
        if self.owner.mounts:
            self.owner.mounts.starting = False
            self.owner.mounts.loaded = False
            self.owner.mounts.next_poll = 0
        self.owner.frame.SetStatusText(
            self.owner._(
                "Login automount finished. Review Mounts and Configuration for blocked profiles or recovery."
            )
        )

    def open_preferences(self) -> None:
        """Open one modal draft, restoring the invoking control on dismissal."""
        owner, frame = self.owner, self.owner.frame
        view = frame.preferences_window
        if owner.closing:
            return
        if view.IsModal():
            view.Raise()
            return
        if self.preferences_used:
            # A fresh native dialog also discards the previous modal/default-
            # button state after controls were disabled for an asynchronous save.
            view.Destroy()
            view = PreferencesDialog(
                frame, frame.translation, owner.service.settings.language
            )
            frame.preferences_window = view
            self._bind_preferences()
        self.preferences_used = True
        self.restore()
        focus = wx.Window.FindFocus()
        view.load(
            owner.service.settings,
            self.registration is not None,
            self.registration_issue != Issue.NONE
            or self.registered != owner.service.settings.login_startup,
        )
        view.available = not owner.busy or owner.background
        view.update_buttons()
        self.render_registration()
        view.CentreOnParent()
        view.language.SetFocus()
        view.ShowModal()
        if focus and not focus.IsBeingDeleted():
            focus.SetFocus()

    def save(self, *, close: bool = False) -> None:
        """Freeze the modal draft until the serialized save succeeds or fails."""
        owner, frame = self.owner, self.owner.frame
        view = frame.preferences_window
        if (
            not view.IsModal()
            or view.pending
            or owner.closing
            or (owner.busy and not owner.background)
        ):
            return
        notifications = list(NotificationMode)[view.notifications.GetSelection()]
        if (
            view.values() == view.baseline
            and not view.repair
            and notifications == view.notification_baseline
        ):
            if close:
                view.EndModal(wx.ID_OK)
            return
        language, size_unit, login, close_to_tray, hotkey = view.values()
        if not self.hotkey.prepare(hotkey):
            self.render_registration()
            return
        view.pending = True
        view.status.set_text(owner._("Working..."))
        view.update_buttons()

        def work() -> Settings:
            try:
                return owner.service.desktop(
                    language,
                    login,
                    close_to_tray,
                    self.registration,
                    hotkey,
                    size_unit,
                    notifications,
                )
            finally:
                self.check_registration()

        def complete(settings: Settings) -> None:
            self.hotkey.commit()
            view.load(settings, self.registration is not None, False)
            frame.transfers.size_unit = settings.size_unit
            frame.transfers.render(
                frame.transfers.rows, frame.transfers.runs, frame.transfers.latest_runs
            )
            self.render_registration()
            message = owner._(
                "Preferences saved. Use Exit application, then reopen to apply the language."
            )
            view.status.set_text(message)
            frame.SetStatusText(message)
            if close:
                view.EndModal(wx.ID_OK)
            else:
                view.ok.SetFocus()

        def failed(issue: Issue) -> None:
            self.hotkey.rollback()
            view.pending = False
            view.status.set_text(issue_text(issue, owner._))
            view.update_buttons()
            self.render_registration()

        owner.submit(work, complete, "preferences", failed=failed)

    def guidance(self, event: wx.Event | None = None) -> None:
        owner = self.owner
        message = owner._(
            "Hide keeps this supervisor and its mounts running. Use Show btClone in the notification area or open btClone again to restore it. Exit application asks to stop owned mounts; pending or unknown writes keep it open. Windows shutdown or a crash can interrupt writes and requires reviewed recovery.\n\nLogin startup uses this Windows user's current environment. If a shell-only RCLONE_CONFIG is unavailable at login, use Tools > Configuration > Choose configuration file to pin that file explicitly. Changed or missing sources never switch automatically. Interrupted mounts require review even with automount enabled.\n\nPortable describes deployment. Windows credentials remain local to this user and computer. On another machine, encrypted configurations need their existing password registered locally; plaintext configurations need no unlock credential. Preserve backups, settings and VFS caches for recovery. Remote polling depends on backend support; cached directories may need refresh. VFS caching is not offline synchronization."
        )
        show_details(owner.frame, owner._("Desktop and recovery guidance"), message)

    def reload_activity(self) -> None:
        owner = self.owner
        owner.submit(
            lambda: owner.operation_activity.history(owner.service.store.path.parent),
            lambda events: (
                owner.events.clear(),
                owner.events.extend(events),
                owner.render_activity(),
            ),
            "desktop",
            background=True,
        )
