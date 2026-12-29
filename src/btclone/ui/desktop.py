"""Desktop lifetime, explicit preferences and login continuation."""

from typing import TYPE_CHECKING

import wx

from btclone.application.login_mounts import LoginMounts, LoginResult
from btclone.domain.configuration import ConfigView
from btclone.domain.models import Issue, NotificationMode, QueueSettingsUpdate, Settings
from btclone.domain.transfer_queue import QueueSnapshot
from btclone.infrastructure.windows_shutdown import session_is_ending
from btclone.ui.desktop_hotkey import DesktopHotkey
from btclone.ui.messages import issue_text
from btclone.ui.preferences_dialog import PreferencesDialog
from btclone.ui.session_shutdown import SessionShutdown
from btclone.ui.tray import TrayIcon

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class DesktopIntegration:
    def __init__(self, owner: Controller, login: bool) -> None:
        self.owner, self.login = owner, login
        self.login_pending = login
        self.login_ready = False
        self.login_config_id = ""
        self.exit_requested = False
        self.preferences_used = False
        self.last_focus = None
        self.login_mounts = LoginMounts(owner.mounts.service) if owner.mounts else None
        self.shutdown = SessionShutdown(owner, owner.mounts) if owner.mounts else None
        self.tray = TrayIcon(self)
        frame = owner.frame
        self._bind_preferences()
        self.hotkey = DesktopHotkey(self)
        frame.Bind(wx.EVT_MENU, lambda event: self.hide(), id=frame.actions["hide"])
        if not self.tray.installed:
            frame.GetMenuBar().Enable(frame.actions["hide"], False)

    def _bind_preferences(self) -> None:
        view = self.owner.frame.preferences_window
        view.ok.Bind(wx.EVT_BUTTON, lambda event: self.save(close=True))
        view.apply.Bind(wx.EVT_BUTTON, lambda event: self.save())

    def render_preferences(self) -> None:
        view = self.owner.frame.preferences_window
        if not self.tray.installed:
            view.desktop_status.set_text(issue_text(Issue.TRAY, self.owner._))
        else:
            view.desktop_status.set_text(
                self.owner._(
                    "Hiding keeps mounts and supervision running. Exit application stops mounts safely or lets you cancel."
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
        if self.owner.mounts:
            self.owner.mounts.tray_action(identity, action)

    def configuration_loaded(self, view: ConfigView) -> None:
        if not self.login_pending:
            return
        self.login_pending = False
        self.login_config_id = view.binding.config_id if view.binding else ""
        self.login_ready = self.login_mounts is not None

    def poll(self) -> bool:
        """Return whether the Windows session end owns the mount worker's idle time."""
        if self.shutdown and self.shutdown.poll():
            return self.shutdown.awaiting_end or self.shutdown.waiting is not None
        if self.owner.transfers and self.owner.transfers.exit.poll():
            return True
        mounts, login = self.owner.mounts, self.login_mounts
        if (
            self.login_ready
            and not self.owner.busy
            and not self.owner.closing
            and login is not None
            and mounts is not None
            and not session_is_ending()
        ):
            self.login_ready = False
            mounts.starting = True
            self.owner.submit(
                lambda: login.run(
                    self.login_config_id,
                    profiles_ready=lambda profiles: wx.CallAfter(
                        mounts.render_login_profiles, profiles
                    ),
                ),
                self.login_completed,
                "login",
                failed=mounts.start_failed,
            )
        return False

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
        queue = owner.transfers.service.queue if owner.transfers else None
        view.load(owner.service.settings, queue.snapshot if queue else None)
        view.available = not owner.busy or owner.background
        self.render_preferences()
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
        if not view.changed():
            if close:
                view.EndModal(wx.ID_OK)
            return
        notifications = list(NotificationMode)[view.notifications.GetSelection()]
        values = view.values()
        queue = owner.transfers.service.queue if owner.transfers else None
        flags = view.queue_values()
        change_queue = flags != view.queue_baseline
        language, size_unit, close_to_tray, hotkey, appearance, default_parent = values
        limits = view.read_limits()
        if limits is None:
            return
        if not view.validate_mount_parent(default_parent):
            return
        if not self.hotkey.prepare(hotkey):
            self.render_preferences()
            return
        view.pending = True
        view.status.set_text(owner._("Working..."))
        view.update_buttons()

        def work() -> tuple[Settings, QueueSnapshot | None]:
            # Jobs may have advanced while the dialog was open.
            update = (
                QueueSettingsUpdate(queue.snapshot.revision, *flags)
                if queue and change_queue
                else None
            )
            saved = owner.service.desktop(
                language,
                close_to_tray,
                hotkey,
                size_unit,
                notifications,
                appearance,
                default_mount_parent=default_parent,
                transfer_limits=limits,
                queue=update,
            )
            if queue:
                queue.configure(saved.transfer_limits, update)
            return saved, queue.snapshot if queue else None

        def complete(result: tuple[Settings, QueueSnapshot | None]) -> None:
            settings, snapshot = result
            self.hotkey.commit()
            view.load(settings, snapshot)
            frame.transfers.size_unit = settings.size_unit
            frame.transfers.render(frame.transfers.rows, frame.transfers.latest_runs)
            if owner.transfers and snapshot and change_queue:
                owner.transfers.queue.render(snapshot)
            self.render_preferences()
            message = owner._(
                "Preferences saved. Use Exit application, then reopen to apply the language and appearance."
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
            self.render_preferences()

        owner.submit(work, complete, "preferences", failed=failed)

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
