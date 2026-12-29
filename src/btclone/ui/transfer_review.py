"""Selectable native destructive-operation review with a conservative default."""

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event
from typing import TYPE_CHECKING, Literal

import wx

from btclone.domain.models import Issue
from btclone.domain.transfers import TransferProfile, TransferRun
from btclone.ui.transfer_text import review_text

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


@dataclass
class TransferLaunch:
    """Keep the original cancellation target across a modal dialog and startup."""

    profile: TransferProfile
    temporary: bool = False
    parallel_cancel: Event | None = None
    run_id: str | None = None


def restore_profile_focus(
    controller: TransferController, *, after_modal: bool = False
) -> None:
    """Return to the visible list after a modal closes in the active frame."""
    frame, table = controller.owner.frame, controller.view.table
    if controller.owner.closing or not (
        frame and table and not table.IsBeingDeleted() and table.IsShownOnScreen()
    ):
        return
    if not frame.IsActive():
        # Windows can reactivate the frame only after the modal stack unwinds.
        if not after_modal:
            wx.CallAfter(restore_profile_focus, controller, after_modal=True)
        return
    if after_modal and wx.Window.FindFocus() not in (
        None,
        frame,
        frame.notebook,
    ):
        # Leave focus on a control that already received it during reactivation.
        return
    if table.IsEnabled():
        table.SetFocus()


def discard_review(controller: TransferController, run: TransferRun) -> None:
    """Serialize dismissal before enabling another manual or scheduled launch."""
    if controller.owner.closing:
        controller.preparing = False
        return
    controller.preparing = True

    def released(_: None) -> None:
        controller.preparing = False
        controller.next_poll = 0
        controller.enable()

    controller.owner.submit(
        lambda: controller.service.revoke_review(run.run_id),
        released,
        "transfer",
        failed=controller.failed,
    )


def review_and_start(
    controller: TransferController,
    run: TransferRun,
    confirm: Callable[..., bool | Literal["queue"] | None],
) -> None:
    """Release the modal review before dispatching the confirmed start."""
    result = False
    try:
        controller.preparing = True
        result = confirm(
            controller.owner.frame,
            controller._("Review and start transfer"),
            review_text(
                run,
                controller._,
                controller.view.translation.language,
                controller.view.size_unit,
            ),
            controller._,
            controller,
        )
    finally:
        controller.preparing = result is True or result == "queue"
        controller.review_id = ""
        if not run.temporary:
            restore_profile_focus(controller)
        controller.enable()
        if result is False:
            discard_review(controller, run)
    if result == "queue":
        controller.queue.approve(run)
    elif result is None and run.temporary and controller.queue.reviewing:
        wx.CallAfter(controller.queue.review, controller.queue.reviewing)
    elif result is None:
        wx.CallAfter(
            controller.start,
            **({"bisync_resync": run.bisync_resync} if run.bisync_resync else {}),
            **({"draft": run.profile} if run.temporary else {}),
        )
    elif result:
        start_reviewed(controller, run)


def start_reviewed(controller: TransferController, run: TransferRun) -> None:
    """Dispatch the explicit start from the optional preview."""
    owner, service = controller.owner, controller.service
    if owner.closing or controller.scheduling.launch_paused or service.cancel.is_set():
        discard_review(controller, run)
        return
    controller.preparing = True
    controller.launch = TransferLaunch(run.profile, temporary=run.temporary)
    if run.temporary:
        controller.progress.set_run(run)

    def execute() -> TransferRun | Issue:
        try:
            # Shutdown can arrive after the dialog closes, before the worker
            # admits the start. Use the same gate as scheduled transfers.
            with controller.scheduling.dispatch() as admitted:
                if not admitted:
                    return Issue.CANCELLED
                return service.execute(run.run_id, confirmed=True)
        finally:
            service.revoke_review(run.run_id)

    def failed(issue: Issue) -> None:
        if run.temporary:
            controller.progress.launch_issue = issue
        controller.failed(issue)

    def complete(result: TransferRun | Issue) -> None:
        if isinstance(result, Issue):
            failed(result)
        else:
            controller.started(result)

    owner.submit(execute, complete, "transfer", failed=failed)
    controller.enable()


def confirm_transfer(
    parent: wx.Window,
    title: str,
    message: str,
    _: Callable[[str], str],
    controller: TransferController,
) -> bool | Literal["queue"] | None:
    """Return None only for a deliberate request to create a fresh preview."""
    from btclone.ui.transfer_review_dialog import TransferReviewDialog

    focus = wx.Window.FindFocus()
    dialog = TransferReviewDialog(
        parent, title, message, _, controller, controller.current
    )
    try:
        result = dialog.ShowModal()
        if result == wx.ID_ADD:
            return "queue"
        return None if result == wx.ID_APPLY else result == wx.ID_YES
    finally:
        dialog.stop()
        dialog.Destroy()
        if focus and not focus.IsBeingDeleted():
            focus.SetFocus()
