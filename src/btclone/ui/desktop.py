"""Desktop lifetime, explicit preferences, login continuation and support export."""

import json
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from btclone.application.login_mounts import LoginMounts, LoginResult
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Assessment, Issue, Language, OperationError, Settings
from btclone.domain.mounts import MountObservation
from btclone.infrastructure.activity import history
from btclone.infrastructure.diagnostics import export_bundle, report
from btclone.infrastructure.startup import LoginRegistration
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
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
        self.winfsp: Assessment | None = None
        self.login_mounts = LoginMounts(owner.mounts.service) if owner.mounts else None
        self.tray = TrayIcon(self)
        frame = owner.frame
        frame.login_startup.SetValue(owner.service.settings.login_startup)
        frame.close_to_tray.SetValue(owner.service.settings.close_to_tray)
        frame.login_startup.Enable(registration is not None)
        frame.Bind(wx.EVT_MENU, lambda event: self.hide(), id=frame.actions["hide"])
        frame.Bind(wx.EVT_MENU, self.export, id=frame.actions["diagnostics"])
        frame.Bind(wx.EVT_MENU, self.guidance, id=frame.actions["desktop_help"])
        if not self.tray.installed:
            frame.GetMenuBar().Enable(frame.actions["hide"], False)
            frame.desktop_status.set_text(issue_text(Issue.TRAY, owner._))

    def check_registration(self) -> None:
        """Worker-only read; never repair Windows settings without Save consent."""
        try:
            self.registered = bool(self.registration and self.registration.enabled())
            self.registration_issue = Issue.NONE
        except OperationError as exc:
            self.registration_issue = exc.issue

    def render_registration(self) -> None:
        if (
            self.registration_issue != Issue.NONE
            or self.registered != self.owner.service.settings.login_startup
        ):
            self.owner.frame.desktop_status.set_text(
                issue_text(Issue.LOGIN_STARTUP, self.owner._)
            )
        elif not self.tray.installed:
            self.owner.frame.desktop_status.set_text(
                issue_text(Issue.TRAY, self.owner._)
            )
        else:
            self.owner.frame.desktop_status.set_text(
                self.owner._(
                    "Hiding keeps mounts and supervision running. Exit application stops mounts safely or lets you cancel. Login startup opens in the notification area when available; choose automount separately in each profile."
                )
            )

    def restore(self) -> None:
        if not self.owner.closing:
            self.owner.frame.activate()

    def show_page(self, page: wx.Window) -> None:
        if self.owner.closing:
            return
        self.restore()
        self.owner._page(page)

    def hide(self) -> bool:
        frame = self.owner.frame
        if self.tray.installed:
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

    def save(self) -> None:
        owner, frame = self.owner, self.owner.frame
        language = list(Language)[frame.language.GetSelection()]
        login, close = frame.login_startup.GetValue(), frame.close_to_tray.GetValue()

        def work() -> Settings:
            try:
                return owner.service.desktop(language, login, close, self.registration)
            finally:
                self.check_registration()

        def complete(settings: Settings) -> None:
            self.render_registration()
            frame.SetStatusText(
                owner._(
                    "Preferences saved. Use Exit application, then reopen to apply the language."
                )
            )

        def failed(issue: Issue) -> None:
            frame.login_startup.SetValue(owner.service.settings.login_startup)
            frame.close_to_tray.SetValue(owner.service.settings.close_to_tray)
            self.render_registration()

        owner.submit(work, complete, "preferences", failed=failed)

    def snapshot(
        self,
    ) -> tuple[
        Assessment | None, Assessment | None, ConfigView, tuple[MountObservation, ...]
    ]:
        owner = self.owner
        view = (
            owner.configuration.current
            if owner.configuration
            else ConfigView(None, ConfigState.MISSING)
        )
        observations = tuple(owner.frame.mounts.observations.values())
        return owner.selected, self.winfsp, view, observations

    def export(self, event: wx.Event | None = None) -> None:
        owner = self.owner
        if owner.busy or owner.closing:
            return
        dialog = wx.FileDialog(
            owner.frame,
            owner._("Export redacted support bundle to a new file"),
            defaultFile="btClone-support.zip",
            wildcard=owner._("ZIP files (*.zip)|*.zip"),
            style=wx.FD_SAVE,
        )
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            path = Path(dialog.GetPath())
        finally:
            dialog.Destroy()
        snapshot = self.snapshot()
        directory = owner.service.store.path.parent
        owner.submit(
            lambda: export_bundle(path, directory, *snapshot),
            lambda value: show_details(
                owner.frame,
                owner._("Support bundle exported"),
                owner._(
                    "Created %(path)s. The bundle contains only allowlisted status metadata and sanitized activity. Review it before sharing."
                )
                % {"path": str(value)},
            ),
            "diagnostics",
        )

    def guidance(self, event: wx.Event | None = None) -> None:
        owner = self.owner
        message = owner._(
            "Hide keeps this supervisor and its mounts running. Use Show btClone in the notification area or open btClone again to restore it. Exit application asks to stop owned mounts; pending or unknown writes keep it open. Windows shutdown or a crash can interrupt writes and requires reviewed recovery.\n\nLogin startup uses this Windows user's current environment. If a shell-only RCLONE_CONFIG is unavailable at login, use Tools > Configuration > Choose configuration file to pin that file explicitly. Changed or missing sources never switch automatically. Interrupted mounts require review even with automount enabled.\n\nPortable describes deployment. Windows credentials remain local to this user and computer. On another machine, encrypted configurations need their existing password registered locally; plaintext configurations need no unlock credential. Preserve backups, settings and VFS caches for recovery. Remote polling depends on backend support; cached directories may need refresh. VFS caching is not offline synchronization."
        )
        message += "\n\n" + json.dumps(report(*self.snapshot()), indent=2)
        show_details(owner.frame, owner._("Desktop and recovery guidance"), message)

    def reload_activity(self) -> None:
        owner = self.owner
        owner.submit(
            lambda: history(owner.service.store.path.parent),
            lambda events: (
                owner.events.clear(),
                owner.events.extend(events),
                owner.render_activity(),
            ),
            "desktop",
            background=True,
        )
