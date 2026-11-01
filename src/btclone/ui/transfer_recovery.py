"""Automatic, bounded transfer recovery without granting execution authority."""

from typing import TYPE_CHECKING

import wx

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, State
from btclone.ui.config_dialog import status_text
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
            or owner.busy
            or not self.available()
            or not owner.frame.IsShown()
            or owner.frame.IsIconized()
            or owner.frame.notebook.GetCurrentPage() != ui.view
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
        # Explicit refresh can queue behind background status work. Recovery
        # must not depend on selection or configuration readiness.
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
        reason = (
            status_text(configuration.current.state, owner._) if configuration else ""
        )
        return (
            reason
            + "\n"
            + owner._(
                "Configuration-dependent actions are unavailable. The selected source is checked automatically when this page is active. If it still needs attention, the Configuration dialog opens for recovery. Press F5 to try again. Saved profiles and history are preserved."
            )
        )

    def refresh(self) -> None:
        ui = self.controller
        if ui.service.active() or (ui.owner.remotes and ui.owner.remotes.ready):
            ui.reload()
        else:
            self.check()

    def check(self) -> None:
        ui = self.controller
        owner = ui.owner
        if not self.available():
            return
        self.attempted = True
        self.pending = False
        if not owner.selected or owner.selected.state != State.READY:
            owner.open_installations()
            return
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
        if (
            view.state != ConfigState.READY
            and ui.owner.configuration
            and ui.owner.frame.IsShown()
            and ui.owner.frame.notebook.GetCurrentPage() == ui.view
        ):
            ui.owner.configuration.open()

    def help(self) -> None:
        ui = self.controller
        show_details(
            ui.owner.frame,
            ui._("Transfer help"),
            ui._(
                "Add or edit a profile from the Transfer menu. Review and start creates a fresh dry-run with a cancellable progress dialog, then opens the review automatically. Manual starts require explicit confirmation; previews expire after five minutes. Cancelling the preview or review never starts a transfer. Choose Review and start again for a fresh attempt. Copy can overwrite, move removes source files and one-way sync can delete destination-only files. New profiles start with defaults read from the selected rclone installation; saved profiles keep their values. 0 blocks sync deletions and -1 allows unlimited deletions. Changes completed before cancellation remain. Configuration problems trigger an automatic check when this page is active; unresolved prerequisites open Configuration or Installations once. F5 / Ctrl+R refresh measured state and retry an unavailable configuration. Enter opens details; Delete removes only the selected profile after confirmation. Shift+F10 / Menu key opens row actions. For manual starts, running mounts require an additional Yes/No confirmation; No is the default. Parallel access can conflict with pending uploads or open files and delay visible changes.\n\nTransfer > Schedule provides interval, daily, login and successful-transfer triggers. Run transfers automatically without confirmation authorizes the saved copy, move or one-way sync profile, including overwrites, removal from the source and deletion of extra destination files. It also permits execution while mounts run. Fresh previews and safety checks run in the background; profile filters, backups and deletion limits still apply. Without automatic execution, a successful scheduled preview pauses for Review and start. btClone must stay running, including in the notification area. Errors, interruptions or changed profile, source or remote settings pause the schedule; review the problem and enable it again. Avoid editing the same files through other programs or mounts during a run."
            )
            + "\n\n"
            + ui._(
                "Bisync synchronizes changes and deletions in both directions. Source is Path1 and destination is Path2. Initialize / resync Bisync performs a separate one-time baseline rebuild with a choice of winning version, followed by dry-run and review. Later manual and scheduled runs use ordinary Bisync. Missing listings, failures and interruptions never enable resync automatically. The Dry-run report tab contains rclone's sanitized report; directional counts and the one-way Planned changes list are unavailable for Bisync. Dry-run deletions may be apparent when a skipped copy would have created the file. Empty Bisync options preserve rclone defaults, including its deletion percentage, conflict handling and recovery policy. Force, recovery and conflict overrides are available in the profile. Optional version backups can be selected separately for each side. Private per-profile comparison state survives restart and profile deletion; changed paths or filters require a new baseline. After cancellation, rclone may retain a lock; verify that no job is running before using a deliberate lock-expiry override. Automatic schedules also authorize Bisync changes on both sides and pause on errors."
            )
            + "\n\n"
            + ui._(
                "The review includes Summary and Planned changes tabs. Ctrl+F opens the name/path search. Filter by action, item type or affected side; Name is the first column and Changes on identifies Source or Destination. Enter or Item details shows a selected entry. Directory grouping rows only mean Contains changes. Expired previews remain readable; Refresh preview creates a new dry-run and requires another explicit review. Incomplete lists cannot authorize a start."
            ),
        )
