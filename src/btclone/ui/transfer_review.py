"""Selectable native destructive-operation review with a conservative default."""

from typing import TYPE_CHECKING

import wx

from btclone.domain.transfers import TransferRun
from btclone.ui.config_dialog import confirmation

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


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
                return
            if running and not confirmation(
                owner.frame,
                _("Transfer while mounts are running"),
                _(
                    "At least one mount is running. Parallel transfers can conflict with open files or pending mount uploads. Overwrites, moves and deletions can cause data loss, and changes may appear in the mount with a delay. Avoid changing the same files through the mount during this transfer.\n\nStart this transfer anyway?"
                ),
            ):
                controller.preparing = False
                return
            service.cancel.clear()
            owner.submit(
                lambda: service.execute(
                    run.run_id, confirmed=True, mounts_confirmed=running
                ),
                controller.started,
                "transfer",
                failed=controller.failed,
            )
        finally:
            controller.view.table.SetFocus()
            controller.enable()

    owner.submit(service.running_mounts, checked, "transfer", failed=controller.failed)


def confirm_transfer(parent, title: str, message: str, _) -> bool:
    focus = wx.Window.FindFocus()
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
