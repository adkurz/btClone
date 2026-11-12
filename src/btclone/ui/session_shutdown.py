"""Handle Windows session end without routing it through close-to-tray."""

from concurrent.futures import Future, TimeoutError
from threading import Event
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue
from btclone.infrastructure.windows_shutdown import ShutdownReason
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text

if TYPE_CHECKING:
    from btclone.ui.controller import Controller
    from btclone.ui.mount_controller import MountController

# Keep the native reply below even the one-second forced-shutdown timeout.
# Slow work continues on the application worker after Windows receives a veto.
_QUERY_WAIT = 0.5


class SessionShutdown:
    """Coordinate one stop attempt with Windows and the serialized mount worker."""

    def __init__(self, owner: Controller, mounts: MountController) -> None:
        self.owner, self.mounts, self._ = owner, mounts, owner._
        self.app = wx.GetApp()
        self.reason = ShutdownReason(owner.frame.GetHandle())
        self.waiting: bool | None = None
        self.result: Future[Issue] | None = None
        self.blocked = self.reviewing = self.disposed = False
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
        """Veto until the worker verifies clean stops, including in the tray."""
        if not event.CanVeto():
            return
        transfers = self.owner.transfers
        if transfers and not transfers.request_exit():
            self._veto(
                event,
                self._("Cancel shutdown to let btClone finish its active transfer."),
            )
            return
        if self.result is None and not self.reviewing:
            if not self._needs_stop():
                self.waiting = None
                self.reason.clear()
                return
            if not self.owner.closing:
                if self.waiting is None:
                    self.waiting = False
                self.poll()
                if self._verified_stop(_QUERY_WAIT):
                    self.reason.clear()
                    return
        elif self._verified_stop(0):
            self.reason.clear()
            return
        self.blocked = True
        self._veto(
            event, self._("Cancel shutdown to let btClone safely unmount its drives.")
        )

    def _veto(self, event: wx.CloseEvent, reason: str) -> None:
        if not self.reason.show(reason):
            # Windows can disregard a veto from an application without a
            # visible window if it could not register its native reason.
            self.owner.frame.ShowWithoutActivating()
        event.Veto()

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
        if self.waiting is not None and not self.owner.busy and not self.owner.closing:
            writers_closed, self.waiting = self.waiting, None
            self._begin(writers_closed)
        if self.result is not None or self.waiting is not None or self.reviewing:
            return True
        self._clear_if_idle()
        return False

    def _clear_if_idle(self) -> None:
        transfers = self.owner.transfers
        if (
            self.reason.registered
            and not self._needs_stop()
            and not (transfers and transfers.blocks_exit())
        ):
            self.reason.clear()

    def _begin(self, writers_closed: bool) -> None:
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
            if blocked:
                self.mounts.view.status.set_text(
                    self._("Mounts are safely unmounted. Start Windows shutdown again.")
                )
        else:
            self.mounts.operation_failed(issue)
            if review:
                self.reviewing = True
                wx.CallAfter(self._review, issue)

    def _review(self, issue: Issue) -> None:
        if self.disposed or self.owner.closing:
            return
        parent = next(
            (
                window
                for window in wx.GetTopLevelWindows()
                if isinstance(window, wx.Dialog) and window.IsModal()
            ),
            None,
        )
        if parent is None:
            self.owner.desktop.show_page(self.mounts.view)
            parent = self.owner.frame
        try:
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

    def end(self, event: wx.CloseEvent) -> None:
        """Windows committed session end. Avoid starting any further stop work."""
        self.owner.cancel.set()
        if self.mounts.stop_cancel is not None:
            self.mounts.stop_cancel.set()
        event.Skip()  # wxWidgets performs its committed-session exit.

    def _destroyed(self, event: wx.WindowDestroyEvent) -> None:
        if event.GetEventObject() is self.owner.frame:
            self.disposed = True
            self.reason.clear()
            self.app.Unbind(wx.EVT_QUERY_END_SESSION, handler=self.query)
            self.app.Unbind(wx.EVT_END_SESSION, handler=self.end)
        event.Skip()
