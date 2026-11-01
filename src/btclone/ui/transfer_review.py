"""Selectable native destructive-operation review with a conservative default."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from btclone.domain.transfers import TransferRun
from btclone.ui.config_dialog import confirmation
from btclone.ui.transfer_text import review_text

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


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
        controller.view.table.SetFocus()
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
            controller.view.table.SetFocus()
            controller.enable()

    def check_mounts() -> bool:
        try:
            return service.running_mounts()
        except Exception:
            service.revoke_review(run.run_id)
            raise

    owner.submit(check_mounts, checked, "transfer", failed=controller.failed)


def confirm_transfer(
    parent, title: str, message: str, _, controller=None
) -> bool | None:
    """Return None only for a deliberate request to create a fresh preview."""
    focus = wx.Window.FindFocus()
    if controller is not None:
        from btclone.ui.transfer_review_dialog import TransferReviewDialog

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
    dialog = wx.Dialog(
        parent, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
    )
    try:
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(
            wx.StaticText(
                dialog, label=_("Review the operation and its possible changes")
            ),
            0,
            wx.ALL,
            12,
        )
        details = wx.TextCtrl(
            dialog, value=message, style=wx.TE_MULTILINE | wx.TE_READONLY
        )
        layout.Add(details, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        start = wx.Button(dialog, wx.ID_YES, label=_("&Start this transfer"))
        cancel = wx.Button(dialog, wx.ID_CANCEL, label=_("&Cancel"))
        cancel.SetDefault()
        buttons.Add(start, 0, wx.ALL, 8)
        buttons.Add(cancel, 0, wx.ALL, 8)
        layout.Add(buttons, 0, wx.ALIGN_RIGHT | wx.ALL, 4)
        dialog.SetSizer(layout)
        dialog.SetSize(dialog.FromDIP((720, 600)))
        dialog.SetMinSize(dialog.FromDIP((560, 380)))
        dialog.CentreOnParent()
        details.SetFocus()
        start.Bind(wx.EVT_BUTTON, lambda event: dialog.EndModal(wx.ID_YES))
        return dialog.ShowModal() == wx.ID_YES
    finally:
        dialog.Destroy()
        if focus and not focus.IsBeingDeleted():
            focus.SetFocus()
