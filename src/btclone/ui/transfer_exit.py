"""Keep transfer supervision alive through exit confirmation and cancellation."""

from typing import TYPE_CHECKING

import wx

from btclone.ui.config_dialog import confirmation
from btclone.ui.transfer_review_dialog import TransferReviewDialog

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


class TransferExit:
    def __init__(self, transfers: TransferController) -> None:
        self.transfers = transfers
        self.prompting = self.waiting = False

    def request(self) -> bool:
        """Allow immediate exit only if there is no transfer work to stop."""
        if self.prompting or self.waiting:
            return False
        transfers = self.transfers
        scheduling = transfers.scheduling
        if not (scheduling.pause_for_exit() or transfers.blocks_exit()):
            # Keep dispatch paused through the caller's mount and close checks.
            return True
        accepted = False
        try:
            accepted = self.confirm_stop(shutdown=False)
        finally:
            self.waiting = accepted
            if not accepted:
                self.release()
        return False

    def release(self) -> None:
        """Allow new transfers when the application is staying open."""
        self.transfers.scheduling.resume_after_exit()
        self.transfers.enable()

    def confirm_stop(self, *, shutdown: bool) -> bool:
        """Only a positive answer requests cancellation of owned transfer work."""
        owner = self.transfers.owner
        frame = owner.frame
        focus = wx.Window.FindFocus()
        parent = next(
            (
                window
                for window in reversed(wx.GetTopLevelWindows())
                if isinstance(window, wx.Dialog) and window.IsModal()
            ),
            frame if frame.IsShown() and not frame.IsIconized() else None,
        )
        _ = owner._
        message = _(
            "A transfer is running or being prepared. Completed changes cannot be undone."
        )
        if shutdown:
            message += "\n\n" + _(
                "Start Windows shutdown again after the transfer has stopped."
            )
        message += "\n\n" + _("Cancel the transfer?")
        self.prompting = True
        try:
            if (
                not confirmation(
                    parent,
                    _("Windows shutdown paused") if shutdown else _("Exit application"),
                    message,
                    yes_no=(_("Yes"), _("No")),
                )
                or owner.closing
            ):
                return False
            self._cancel()
            return True
        finally:
            self.prompting = False
            if focus and not focus.IsBeingDeleted() and focus.IsShownOnScreen():
                focus.SetFocus()

    def _cancel(self) -> None:
        transfers = self.transfers
        if (preview := transfers.preview_dialog) is not None and preview.IsModal():
            preview.request_cancel()
        else:
            transfers.cancel()
        for window in wx.GetTopLevelWindows():
            if (
                isinstance(window, TransferReviewDialog)
                and window.controller is transfers
                and window.IsModal()
            ):
                window.EndModal(wx.ID_CANCEL)

    def poll(self) -> bool:
        """Continue the original Exit only after the worker releases the transfer."""
        transfers = self.transfers
        owner = transfers.owner
        if not self.waiting or self.prompting or owner.busy or owner.closing:
            return False
        if transfers.blocks_exit():
            # An already admitted scheduled launch can reset the event while
            # starting. Reapply the request once that worker has returned.
            if not transfers.service.cancel.is_set():
                self._cancel()
            return False
        if any(
            isinstance(window, wx.Dialog) and window.IsModal()
            for window in wx.GetTopLevelWindows()
        ):
            return False
        self.waiting = False
        owner.desktop.exit()
        return True
