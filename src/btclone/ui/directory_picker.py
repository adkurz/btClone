"""Own one modal selection and serialize its work with other rclone operations."""

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass

import wx

from btclone.application.remote_browsing import DirectorySession
from btclone.application.remotes import RemoteService
from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_directory import Direction, Directory
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation


@dataclass(frozen=True)
class Request:
    path: str
    direction: Direction = Direction.OPEN
    refresh: bool = False
    create: str = ""
    from_field: bool = False


class DirectoryWorker:
    """One running call and, during navigation, at most one newer destination."""

    def __init__(self, executor: ThreadPoolExecutor, session: DirectorySession) -> None:
        self.executor = executor
        self.session = session
        self.active: Request | None = None
        self.next: Request | None = None
        self.stopping = False
        self.closing = False
        self.disposed = False

    def load(
        self, request: Request, done: Callable[[Request, Future[Directory]], None]
    ) -> None:
        if self.closing or self.stopping:
            return
        if self.active:
            if not self.active.create and not request.create:
                self.next = request
            return
        self.active = request
        self.session.cancel.clear()
        if request.create:
            job = self.executor.submit(
                self.session.create, request.path, request.create
            )
        else:
            job = self.executor.submit(
                self.session.read, request.path, refresh=request.refresh
            )

        def finish() -> None:
            self.active = None
            if self.closing:
                return
            if self.next:
                target, self.next = self.next, None
                self.load(target, done)
            else:
                done(request, job)

        def deliver(future: Future[Directory]) -> None:
            if not self.disposed:
                wx.CallAfter(finish)

        job.add_done_callback(deliver)

    def stop(self) -> None:
        self.next = None
        self.stopping = True
        self.session.cancel.set()

    def close(
        self, done: Callable[[Issue], None] | None = None, *, accept: bool = False
    ) -> None:
        """Queue teardown after any in-flight call, even on forced frame shutdown."""
        self.disposed = done is None
        if self.closing:
            return
        self.closing = True
        if accept:
            # A stopped navigation leaves the last successful listing selectable.
            self.session.cancel.clear()
        else:
            self.stop()

        def teardown() -> None:
            try:
                if accept:
                    self.session.verify_selection()
            finally:
                self.session.close()

        job = self.executor.submit(teardown)

        def finish(future: Future[None]) -> None:
            failure = future.exception()
            issue = Issue.NONE
            if failure:
                issue = (
                    failure.issue
                    if isinstance(failure, OperationError)
                    else Issue.UNEXPECTED
                )
            if done and not self.disposed:
                wx.CallAfter(done, issue)

        job.add_done_callback(finish)


class DirectoryPicker:
    """Only copy a confirmed result into the invoking field."""

    def __init__(
        self,
        executor: ThreadPoolExecutor,
        service: RemoteService,
        translation: Translation,
    ) -> None:
        self.executor = executor
        self.service = service
        self.translation = translation
        self.worker: DirectoryWorker | None = None

    def choose(
        self,
        field: wx.TextCtrl,
        remote: Remote,
        title: str,
        *,
        transfer: bool = False,
        optional: bool = False,
    ) -> None:
        from btclone.ui.remote_directory_dialog import DirectoryDialog

        if self.worker:
            return
        worker = DirectoryWorker(self.executor, DirectorySession(self.service, remote))
        dialog = DirectoryDialog(
            wx.GetTopLevelParent(field),
            self.translation,
            worker,
            title,
            field.GetValue(),
            transfer=transfer,
        )
        self.worker = worker
        try:
            if dialog.ShowModal() == wx.ID_OK:
                field.ChangeValue(dialog.result or ("/" if optional else ""))
        finally:
            self.shutdown()
            dialog.Destroy()
            if field and not field.IsBeingDeleted():
                field.SetFocus()

    def shutdown(self) -> None:
        if self.worker:
            self.worker.close()
            self.worker = None
