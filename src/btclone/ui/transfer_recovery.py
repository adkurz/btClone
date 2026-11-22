"""Automatic, bounded transfer recovery without granting execution authority."""

from typing import TYPE_CHECKING

import wx

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, State
from btclone.ui.config_dialog import configuration_status
from btclone.ui.dependency_text import rclone_summary
from btclone.ui.dialogs import show_details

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
            or owner.frame.notebook.GetCurrentPage() not in (ui.view, ui.history_view)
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

    def help(self) -> None:
        ui = self.controller
        show_details(
            ui.owner.frame,
            ui._("Transfer help"),
            ui._(
                "Create a profile with Ctrl+T or File > New > Transfer profile. "
                "Edit profiles from the list context menu. Run now starts rclone "
                "with the saved profile and the current configuration. Review and start "
                "runs a cancellable dry-run and opens the review. Choose Start this transfer "
                "in the review. If the preview is more than five minutes old, choose whether "
                "to refresh it, run the transfer anyway or cancel. Cancelling the preview "
                "or review never starts a transfer. Copy can overwrite files, move removes "
                "source files, and one-way sync can delete files that exist only at the "
                "destination. For one-way sync, a deletion limit of 0 blocks deletions "
                "and -1 allows unlimited deletions. Changes completed before cancellation "
                "remain.\n\n"
                "If a configuration check leaves the transfer unavailable, open "
                "Configuration or Installations from the profile list context menu "
                "or the Tools menu. Enter opens "
                "details. Delete removes the selected profile after confirmation. "
                "Shift+F10 or the Menu key opens row actions."
            )
            + "\n\n"
            + ui._(
                "For a one-time transfer, choose File > New > Temporary transfer or press Ctrl+Shift+T. OK opens the preview. The run appears in Transfer history."
            )
            + "\n\n"
            + ui._(
                "Choose Schedule in the profile's context menu to run it at an interval, daily, at "
                "Windows sign-in or after a successful transfer. Run transfers "
                "automatically without confirmation starts the scheduled transfer directly "
                "with the current configuration. Profile filters, backups and deletion "
                "limits apply. With that option off, the schedule runs a dry-run. Inspect "
                "its report in Transfer history. btClone must stay running, including in "
                "the notification area. Failed or interrupted runs can pause the schedule. "
                "Review the result before enabling it again. Transfers can run alongside "
                "mounts. Parallel access can conflict with open files or pending uploads, "
                "and changes may appear in the mount with a delay."
            )
            + "\n\n"
            + ui._(
                "Bisync synchronizes changes and deletions in both directions. Source is Path1 and destination is Path2. Initialize / resync Bisync starts a one-time baseline rebuild with your choice of winning version. Later manual and scheduled runs use ordinary Bisync. Missing listings, failures and interruptions never enable resync automatically. The Dry-run report tab contains rclone's sanitized report; directional counts and the one-way Planned changes list are unavailable for Bisync. Dry-run deletions may be apparent when a skipped copy would have created the file. Empty Bisync options preserve rclone defaults, including its deletion percentage, conflict handling and recovery policy. Force, recovery and conflict overrides are available in the profile. Optional version backups can be selected separately for each side. Private per-profile comparison state survives restart and profile deletion; changed paths or filters require a new baseline. After cancellation, rclone may retain a lock; verify that no job is running before using a deliberate lock-expiry override. Automatic schedules also authorize Bisync changes on both sides and pause on errors."
            )
            + "\n\n"
            + ui._(
                "The review includes Summary and Planned changes tabs. Ctrl+F opens the name/path search. Filter by action, item type or affected side; Name is the first column and Changes on identifies Source or Destination. Enter or Item details shows a selected entry. Directory grouping rows only mean Contains changes. Refresh preview runs a new dry-run for review. Incomplete lists cannot authorize a start."
            ),
        )
