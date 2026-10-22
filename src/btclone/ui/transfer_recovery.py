"""Discoverable transfer recovery without granting execution authority."""

from typing import TYPE_CHECKING

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import State
from btclone.ui.config_dialog import status_text
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


class TransferRecovery:
    """Recheck the same source on the worker; expose unresolved prerequisites."""

    def __init__(self, controller: TransferController) -> None:
        self.controller = controller

    def available(self) -> bool:
        ui = self.controller
        owner = ui.owner
        # Background status work accepts a queued foreground action. Recovery
        # must not depend on loaded rows, selection or configuration readiness.
        return (
            not owner.closing
            and not ui.service.active()
            and not ui.preparing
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
                "Configuration-dependent actions are unavailable. Choose Check configuration or press F5 to recheck the selected source. If it still needs attention, the Configuration dialog opens for recovery. Saved profiles and history are preserved."
            )
        )

    def refresh(self) -> None:
        ui = self.controller
        if ui.service.active() or (ui.owner.remotes and ui.owner.remotes.ready):
            ui.reload()
        else:
            self.check()

    def check(self, event=None) -> None:
        ui = self.controller
        owner = ui.owner
        if not self.available():
            return
        if not owner.selected or owner.selected.state != State.READY:
            owner.open_installations()
            return
        ui.review_id = ""
        owner.submit(
            ui.service.recheck_configuration,
            self.checked,
            "configuration",
            failed=ui.failed,
        )

    def checked(self, view: ConfigView) -> None:
        # Controller delivery already published the exact worker configuration.
        # A fresh read never resurrects a previous session's preview token.
        ui = self.controller
        ui.reload()
        if view.state != ConfigState.READY and ui.owner.configuration:
            ui.owner.configuration.open()

    def help(self) -> None:
        ui = self.controller
        show_details(
            ui.owner.frame,
            ui._("Transfer help"),
            ui._(
                "Add or edit a profile from the Transfer menu. Review and start creates a fresh dry-run with a cancellable progress dialog, then opens the review automatically. Start requires explicit confirmation; previews expire after five minutes. Cancelling the preview or review never starts a transfer. Choose Review and start again for a fresh attempt. Copy can overwrite, move removes source files and one-way sync can delete destination-only files. New profiles start with defaults read from the selected rclone installation; saved profiles keep their values. 0 blocks sync deletions and -1 allows unlimited deletions. Changes completed before cancellation remain. F5 / Ctrl+R refresh measured state and recheck an unavailable configuration. Check configuration remains available without a selected profile; unresolved prerequisites open Configuration or Installations. Enter opens details; Delete removes only the selected profile after confirmation. Shift+F10 / Menu key opens row actions. Running mounts require an additional Yes/No confirmation before each transfer; No is the default. Parallel access can conflict with pending uploads or open files and delay visible changes. Scheduling is not available in this phase."
            ),
        )
