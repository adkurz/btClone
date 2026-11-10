"""Selectable native destructive-operation review with a conservative default."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from btclone.domain.transfers import TransferRun
from btclone.ui.config_dialog import confirmation
from btclone.ui.transfer_text import review_text

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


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
        controller.view.notebook,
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
    confirm: Callable[..., bool | None],
) -> None:
    """End modal review ownership before beginning the asynchronous mount check."""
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
        controller.preparing = False
        controller.review_id = ""
        restore_profile_focus(controller)
        controller.enable()
        if result is False:
            discard_review(controller, run)
    if result is None:
        wx.CallAfter(
            controller.start,
            **({"bisync_resync": run.bisync_resync} if run.bisync_resync else {}),
        )
    elif result:
        start_reviewed(controller, run)


def start_reviewed(controller: TransferController, run: TransferRun) -> None:
    """Check live mounts off-thread, then request consent only for this start."""
    owner, service, _ = controller.owner, controller.service, controller._
    controller.preparing = True

    def checked(running: bool) -> None:
        try:
            if owner.closing or service.cancel.is_set():
                controller.preparing = False
                if not owner.closing:
                    controller.selection_changed()
                discard_review(controller, run)
                return
            if running and not confirmation(
                owner.frame,
                _("Transfer while mounts are running"),
                _(
                    "At least one mount is running. Parallel transfers can conflict with open files or pending mount uploads. Overwrites, moves and deletions can cause data loss, and changes may appear in the mount with a delay. Avoid changing the same files through the mount during this transfer.\n\nStart this transfer anyway?"
                ),
            ):
                discard_review(controller, run)
                return
            service.cancel.clear()

            def execute() -> TransferRun:
                try:
                    return service.execute(
                        run.run_id, confirmed=True, mounts_confirmed=running
                    )
                finally:
                    service.revoke_review(run.run_id)

            owner.submit(
                execute,
                controller.started,
                "transfer",
                failed=controller.failed,
            )
        except Exception:
            discard_review(controller, run)
            raise
        finally:
            # Review dismissal already restored focus. The worker can finish
            # after the user navigated elsewhere; never focus a hidden profile
            # list or replace that newer keyboard destination on delivery.
            controller.enable()

    def check_mounts() -> bool:
        try:
            return service.running_mounts()
        except Exception:
            service.revoke_review(run.run_id)
            raise

    owner.submit(check_mounts, checked, "transfer", failed=controller.failed)


def confirm_transfer(
    parent: wx.Window,
    title: str,
    message: str,
    _: Callable[[str], str],
    controller: TransferController,
) -> bool | None:
    """Return None only for a deliberate request to create a fresh preview."""
    from btclone.ui.transfer_review_dialog import TransferReviewDialog

    focus = wx.Window.FindFocus()
    dialog = TransferReviewDialog(
        parent, title, message, _, controller, controller.current
    )
    try:
        result = dialog.ShowModal()
        return None if result == wx.ID_APPLY else result == wx.ID_YES
    finally:
        dialog.stop()
        dialog.Destroy()
        if focus and not focus.IsBeingDeleted():
            focus.SetFocus()
