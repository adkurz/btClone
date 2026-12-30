"""Keep transfer supervision alive through exit confirmation and cancellation."""

from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_queue import QueueSnapshot
from btclone.ui.config_dialog import confirmation
from btclone.ui.transfer_review_dialog import TransferReviewDialog

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


class TransferExit:
    def __init__(self, transfers: TransferController) -> None:
        self.transfers = transfers
        self.prompting = self.waiting = False
        self._discard_revision: int | None = None

    def request(self) -> bool:
        """Allow immediate exit only if there is no transfer work to stop."""
        if self.prompting or self.waiting:
            return False
        transfers = self.transfers
        scheduling = transfers.scheduling
        if not (scheduling.pause_for_exit() or transfers.blocks_exit()):
            # Keep dispatch paused through the caller's mount and close checks.
            return self._pending_queue()
        accepted = False
        try:
            accepted = self.confirm_stop(shutdown=False)
        finally:
            self.waiting = accepted
            if not accepted:
                self.release()
        return False

    def _pending_queue(self) -> bool:
        """A pending queue edit must settle before offering to discard jobs."""
        transfers = self.transfers
        queue = transfers.queue
        if queue.pending:
            self.waiting = True
            return False
        if not queue.view.snapshot.manual:
            return True
        revision = queue.view.snapshot.revision
        owner = transfers.owner
        _ = owner._
        self.prompting = True
        try:
            dialog = wx.MessageDialog(
                owner.frame,
                _(
                    "The queue still contains manual jobs. Keep them for the next start of btClone?"
                ),
                _("Exit application"),
                wx.YES_NO | wx.CANCEL | wx.YES_DEFAULT | wx.ICON_QUESTION,
            )
            try:
                dialog.SetYesNoCancelLabels(
                    _("Keep queue and exit"), _("Discard queue and exit"), _("Cancel")
                )
                answer = dialog.ShowModal()
            finally:
                dialog.Destroy()
        finally:
            self.prompting = False
        if answer == wx.ID_YES:
            return True
        if answer != wx.ID_NO:
            self.release()
            return False

        # A modal dialog can also return while foreground work owns the worker.
        # Controller.submit would drop the request without either callback.
        if owner.busy:
            self._discard_revision = revision
            self.waiting = True
        else:
            self._discard_queue(revision)
        return False

    def _discard_queue(self, revision: int) -> None:
        transfers = self.transfers
        self.prompting = True

        def clear() -> QueueSnapshot:
            queue = transfers.service.queue
            if queue.snapshot.revision != revision:
                raise OperationError(Issue.QUEUE_CHANGED)
            return queue.change("clear")

        def done(snapshot: QueueSnapshot) -> None:
            self.prompting = False
            transfers.queue.render(snapshot)
            self.waiting = True

        def failed(issue: Issue) -> None:
            self.prompting = False
            self.release()

        transfers.owner.submit(clear, done, "transfer", failed=failed)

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
        if len(self.transfers.active_runs) > 1:
            message = _(
                "Several transfers are running. Completed changes cannot be undone. Cancel all active transfers?"
            )
            if shutdown:
                message += "\n\n" + _(
                    "Start Windows shutdown again after all transfers have stopped."
                )
        else:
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
            return False
        if any(
            isinstance(window, wx.Dialog) and window.IsModal()
            for window in wx.GetTopLevelWindows()
        ):
            return False
        self.waiting = False
        if self._discard_revision is not None:
            revision, self._discard_revision = self._discard_revision, None
            self._discard_queue(revision)
        else:
            owner.desktop.exit()
        return True
