"""Automatic, bounded transfer recovery without granting execution authority."""

from typing import TYPE_CHECKING

import wx

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, State
from btclone.ui.config_dialog import configuration_status
from btclone.ui.dependency_text import rclone_summary

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


class TransferRecovery:
    """Recheck the same source on the worker; expose unresolved prerequisites."""

    def __init__(self, controller: TransferController) -> None:
        self.controller = controller
        self.attempted = False
        self.pending = False

    def request(self, issue: Issue) -> None:
        """Recheck configuration failures after the current operation/dialog ends."""
        if issue.value.startswith(("config_", "credential", "rc")) or issue in {
            Issue.CHANGED,
            Issue.REMOTE_STALE,
            Issue.REMOTE_CONTEXT,
        }:
            self.pending = True

    def poll(self) -> bool:
        """Try once per blocked episode on the visible page, outside modal work."""
        ui, owner = self.controller, self.controller.owner
        blocked = not owner.remotes or not owner.remotes.ready
        if not blocked and not self.pending:
            self.attempted = False
            return False
        if (
            (self.attempted and not self.pending)
            or not ui.loaded
            or not owner.started
            or owner.startup_discovery
            or not owner.selected
            or owner.selected.state != State.READY
            or owner.busy
            or not self.available()
            or not owner.frame.IsShown()
            or owner.frame.IsIconized()
            or owner.frame.notebook.GetCurrentPage()
            not in (ui.view, ui.history_view, owner.frame.transfer_queue)
            or (owner.configuration and owner.configuration.view.IsShown())
            or any(
                isinstance(window, wx.Dialog) and window.IsModal()
                for window in wx.GetTopLevelWindows()
            )
        ):
            return False
        self.check()
        return True

    def available(self) -> bool:
        ui = self.controller
        owner = ui.owner
        # Recovery must not depend on selection or configuration readiness.
        return (
            not owner.closing
            and not ui.service.active()
            and not ui.preparing
            and ui.preview_dialog is None
            and (not owner.busy or getattr(owner, "background", False))
        )

    def blocked_text(self) -> str:
        owner = self.controller.owner
        configuration = owner.configuration
        if not owner.selected or owner.selected.state != State.READY:
            return rclone_summary(owner.selected, owner._)
        return (
            configuration_status(configuration.current, owner._)
            if configuration
            else ""
        )

    def append_context_action(self, menu: wx.Menu) -> None:
        """Expose the relevant Tools command when transfers lack a prerequisite."""
        ui = self.controller
        owner = ui.owner
        configuration = owner.configuration
        if configuration is None:
            return
        ready = configuration.rclone_ready()
        if ready and owner.remotes and owner.remotes.ready:
            return
        frame = owner.frame
        key = "configuration" if ready else "installations"
        command = frame.GetMenuBar().FindItemById(frame.actions[key])
        menu.AppendSeparator()
        item = menu.Append(wx.ID_ANY, command.GetItemLabel())
        item.Enable(command.IsEnabled() and not owner.closing)
        # Open after the context menu has returned focus to the profile list.
        menu.Bind(
            wx.EVT_MENU,
            lambda event: wx.CallAfter(
                configuration.operations.open_recovery, ui.view.table
            ),
            id=item.GetId(),
        )

    def check(self) -> None:
        ui = self.controller
        owner = ui.owner
        if not self.available():
            return
        self.attempted = True
        self.pending = False
        ui.review_id = ""
        owner.submit(
            ui.service.recheck_configuration,
            self.checked,
            "configuration",
            failed=self.failed,
        )

    def failed(self, issue: Issue) -> None:
        """Keep readback failure reviewable without scheduling a retry loop."""
        self.controller.failed(issue)
        self.pending = False

    def checked(self, view: ConfigView) -> None:
        # Controller delivery already published the exact worker configuration.
        # A fresh read never resurrects a previous session's preview token.
        ui = self.controller
        ui.reload()
        self.attempted = view.state != ConfigState.READY
