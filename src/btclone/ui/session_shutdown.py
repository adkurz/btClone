"""Handle Windows session end without routing it through close-to-tray."""

from concurrent.futures import Future, TimeoutError
from threading import Event
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue
from btclone.infrastructure.windows_shutdown import SessionMessages, ShutdownReason
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
from btclone.ui.transfer_review_dialog import TransferReviewDialog

if TYPE_CHECKING:
    from btclone.ui.controller import Controller
    from btclone.ui.mount_controller import MountController

_NORMAL_QUERY_WAIT = 30.0
# A forced session end has a one-second native response deadline.
_CRITICAL_QUERY_WAIT = 0.5


class SessionShutdown:
    """Coordinate one stop attempt with Windows and the serialized mount worker."""

    def __init__(self, owner: Controller, mounts: MountController) -> None:
        self.owner, self.mounts, self._ = owner, mounts, owner._
        self.app = wx.GetApp()
        self.reason = ShutdownReason(owner.frame.GetHandle())
        self.awaiting_end = False
        self.transfer_blocked = self.transfer_reviewing = False
        self.transfer_review_pending = False
        self.waiting: bool | None = None
        self.result: Future[Issue] | None = None
        self.blocked = self.reviewing = self.disposed = False
        self.review_issue = Issue.NONE
        self.stopped_after_veto = False
        self.messages = SessionMessages(self.cancelled)
        self.app.Bind(wx.EVT_QUERY_END_SESSION, self.query)
        self.app.Bind(wx.EVT_END_SESSION, self.end)
        owner.frame.Bind(wx.EVT_WINDOW_DESTROY, self._destroyed)

    def _needs_stop(self) -> bool:
        service = self.mounts.service
        return (
            service.active()
            or self.mounts.starting
            or service.launch_pending()
            or service.supervisor.pending()
        )

    def query(self, event: wx.CloseEvent) -> None:
        """Veto until the worker verifies the mounts stopped, including in the tray."""
        self.awaiting_end = True
        transfers = self.owner.transfers
        dispatching = transfers.scheduling.pause() if transfers else False
        if not event.CanVeto():
            return
        active_transfer = bool(transfers and transfers.blocks_exit())
        self.transfer_blocked = dispatching or active_transfer
        if self.transfer_blocked:
            self._veto(
                event,
                self._(
                    "Cancel Windows shutdown to choose whether to stop the transfer."
                )
                if active_transfer
                else self._(
                    "Cancel shutdown to let btClone finish checking transfers."
                ),
            )
            return
        if self.result is None and not self._needs_stop():
            self.waiting = None
            self.reason.clear()
            return
        if self.result is None and not self.reviewing and not self.owner.closing:
            if self.waiting is None:
                self.waiting = False
            self.poll()
        wait = (
            _CRITICAL_QUERY_WAIT if self.messages.critical_query else _NORMAL_QUERY_WAIT
        )
        if self.result is not None and not self.messages.critical_query:
            # Windows may show its shutdown UI after five seconds and can
            # terminate hidden applications without a registered reason.
            self._show_reason(self._("btClone is unmounting its drives."))
        if self._verified_stop(wait):
            self.reason.clear()
            return
        self.blocked = True
        self._veto(
            event, self._("Cancel shutdown to let btClone safely unmount its drives.")
        )

    def _veto(self, event: wx.CloseEvent, reason: str) -> None:
        self._show_reason(reason)
        event.Veto()

    def _show_reason(self, reason: str) -> None:
        if not self.reason.show(reason):
            self.owner.frame.ShowWithoutActivating()

    def _verified_stop(self, wait: float) -> bool:
        if self.result is None:
            return False
        try:
            return (
                self.result.result(timeout=wait) == Issue.NONE
                and not self._needs_stop()
            )
        except TimeoutError:
            return False

    def poll(self) -> bool:
        """Start before idle supervision or login can launch more mounts."""
        transfers = self.owner.transfers
        if (
            self.transfer_blocked
            and not self.owner.busy
            and (transfers is None or not transfers.blocks_exit())
        ):
            self.transfer_blocked = False
            self.reason.clear()
        if (
            self.transfer_review_pending
            and not self.awaiting_end
            and transfers
            and not transfers.scheduling.dispatching()
        ):
            self.transfer_review_pending = False
            if self.transfer_blocked and not self.transfer_reviewing:
                self.transfer_reviewing = True
                wx.CallAfter(self._review_transfer)
        if (
            self.waiting is not None
            and not self.owner.busy
            and not self.owner.closing
            and not self.transfer_blocked
        ):
            writers_closed, self.waiting = self.waiting, None
            self._begin(writers_closed)
        if (
            self.awaiting_end
            or self.transfer_blocked
            or self.transfer_reviewing
            or self.result is not None
            or self.waiting is not None
            or self.reviewing
        ):
            return True
        if transfers and transfers.scheduling.paused:
            transfers.scheduling.resume()
            transfers.enable()
        self._clear_if_idle()
        return False

    def cancelled(self) -> None:
        """Offer transfer cancellation after Windows returns to the desktop."""
        if not self.awaiting_end:
            return
        self.awaiting_end = False
        if self.transfer_blocked and not self.transfer_reviewing:
            self.transfer_review_pending = True
        self._present_result()

    def _review_transfer(self) -> None:
        try:
            transfers = self.owner.transfers
            if (
                self.disposed
                or self.owner.closing
                or self.awaiting_end
                or not transfers
                or transfers.exit.prompting
                or transfers.exit.waiting
                or not transfers.blocks_exit()
            ):
                return
            if (
                not transfers.exit.confirm_stop(shutdown=True)
                and not self.awaiting_end
                and not transfers.service.active()
                and any(
                    isinstance(window, TransferReviewDialog)
                    and window.controller is transfers
                    and window.IsModal()
                    for window in wx.GetTopLevelWindows()
                )
            ):
                # Keeping an open review after the cancelled shutdown must not
                # hold the pause until the user dismisses that same review.
                self.transfer_blocked = False
                self.reason.clear()
        finally:
            self.transfer_reviewing = False

    def _clear_if_idle(self) -> None:
        transfers = self.owner.transfers
        if (
            self.reason.registered
            and not self._needs_stop()
            and not (transfers and transfers.blocks_exit())
        ):
            self.reason.clear()

    def _begin(self, writers_closed: bool) -> None:
        self.review_issue = Issue.NONE
        result = self.result = Future()
        cancel = self.mounts.stop_cancel = Event()

        def work() -> Issue:
            issue = Issue.UNEXPECTED
            try:
                issue = self.mounts.service.stop_for_session(
                    cancel, writers_closed=writers_closed
                )
                return issue
            finally:
                # Publish the worker outcome without depending on a GUI event
                # while Windows is waiting for the native message to return.
                result.set_result(issue)

        def failed(issue: Issue) -> None:
            self._finished(issue, review=False)

        self.owner.submit(work, self._finished, "mount", failed=failed)

    def _finished(self, issue: Issue, *, review: bool = True) -> None:
        self.result = None
        self.mounts.stop_cancel = None
        self.mounts.loaded = False
        self.mounts.next_poll = 0.0
        blocked, self.blocked = self.blocked, False
        self._clear_if_idle()
        if issue == Issue.NONE:
            self.stopped_after_veto = blocked
        else:
            self.mounts.operation_failed(issue)
            if review:
                self.review_issue = issue
        self._present_result()

    def _present_result(self) -> None:
        if self.awaiting_end or self.disposed or self.owner.closing:
            return
        if self.stopped_after_veto:
            self.stopped_after_veto = False
            message = self._(
                "Mounts are safely unmounted. Start Windows shutdown again."
            )
            self.mounts.view.status.set_text(message)
            self.owner.frame.SetStatusText(message)
            self.mounts.notifications.session_stopped(message)
        if self.review_issue != Issue.NONE and not self.reviewing:
            self.reviewing = True
            wx.CallAfter(self._review)

    def _review(self) -> None:
        try:
            if self.awaiting_end or self.disposed or self.owner.closing:
                return
            issue, self.review_issue = self.review_issue, Issue.NONE
            parent = self._modal_parent()
            if parent is None:
                self.owner.desktop.show_page(self.mounts.view)
                parent = self.owner.frame
            retry = show_details(
                parent,
                self._("Windows shutdown paused"),
                issue_text(issue, self._)
                + "\n\n"
                + self._(
                    "Save your changes, close all files and programs using the mounts, and let uploads finish. Then retry safe unmount or use the Mounts tab. Start Windows shutdown again after the mounts are safely unmounted."
                ),
                action=self._("Retry safe unmount") if self._needs_stop() else None,
            )
        finally:
            self.reviewing = False
        if retry and not self.disposed and not self.owner.closing:
            self.blocked = True
            self.waiting = True
            self.poll()

    @staticmethod
    def _modal_parent() -> wx.Dialog | None:
        return next(
            (
                window
                for window in wx.GetTopLevelWindows()
                if isinstance(window, wx.Dialog) and window.IsModal()
            ),
            None,
        )

    def end(self, event: wx.CloseEvent) -> None:
        """Windows committed session end. Avoid starting any further stop work."""
        self.owner.cancel.set()
        if self.mounts.stop_cancel is not None:
            self.mounts.stop_cancel.set()
        self.close()
        event.Skip()  # wxWidgets performs its committed-session exit.

    def close(self) -> None:
        """Release native callbacks before the frame or wx application is destroyed."""
        if not self.disposed:
            self.disposed = True
            self.messages.close()
            self.reason.clear()
            self.app.Unbind(wx.EVT_QUERY_END_SESSION, handler=self.query)
            self.app.Unbind(wx.EVT_END_SESSION, handler=self.end)

    def _destroyed(self, event: wx.WindowDestroyEvent) -> None:
        if event.GetEventObject() is self.owner.frame:
            self.close()
        event.Skip()
