"""Native review of nonsecret work-file metadata; filesystem work stays on worker."""

from datetime import datetime
from typing import TYPE_CHECKING

import wx

from btclone.application.config_work import ConfigurationWorkFiles
from btclone.domain.config_work import ConfigWorkItem, WorkKind, WorkState
from btclone.ui.config_dialog import confirmation

if TYPE_CHECKING:
    from btclone.ui.config_controller import ConfigurationController


class ConfigurationWorkActions:
    def __init__(self, parent: ConfigurationController) -> None:
        self.parent = parent
        self.service = ConfigurationWorkFiles(parent.service)

    def show(self, event: wx.Event | None = None) -> None:
        self.parent.owner.submit(
            self.service.inventory,
            self.review,
            "configuration",
            failed=lambda issue: self.restore_focus(),
        )

    def restore_focus(self) -> None:
        """Return to the initiating control after this foreground operation fails."""
        if self.parent.view.IsShown():
            self.parent.view.buttons["work_files"].SetFocus()

    def review(self, items: tuple[ConfigWorkItem, ...]) -> None:
        parent = self.parent
        _ = parent._
        dialog = wx.Dialog(
            parent.view,
            title=_("Configuration work files"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        try:
            layout = wx.BoxSizer(wx.VERTICAL)
            margin = dialog.FromDIP(12)
            explanation = _(
                "Review temporary files left by configuration operations. Only unused files with verified provenance can be removed. Active files, recovery candidates and unknown files are preserved. Lists up to 1,000 entries; refresh after removal to review more. Removal does not guarantee secure erasure."
            )
            hint = wx.StaticText(dialog, label=explanation)
            hint.Wrap(dialog.FromDIP(660))
            layout.Add(hint, 0, wx.EXPAND | wx.ALL, margin)
            layout.Add(
                wx.StaticText(dialog, label=_("Work f&iles")),
                0,
                wx.LEFT | wx.RIGHT,
                margin,
            )
            choices = wx.ListBox(
                dialog,
                choices=[self.describe(item) + " | " + item.path for item in items],
                style=wx.LB_SINGLE | wx.LB_HSCROLL,
            )
            layout.Add(choices, 1, wx.EXPAND | wx.ALL, margin)
            layout.Add(
                wx.StaticText(dialog, label=_("Selected file &details")),
                0,
                wx.LEFT | wx.RIGHT,
                margin,
            )
            details = wx.TextCtrl(dialog, style=wx.TE_MULTILINE | wx.TE_READONLY)
            layout.Add(details, 1, wx.EXPAND | wx.ALL, margin)
            delete = wx.Button(dialog, wx.ID_DELETE, _("&Remove selected file..."))
            refresh = wx.Button(dialog, wx.ID_REFRESH, _("Re&fresh"))
            close = wx.Button(dialog, wx.ID_CANCEL, _("&Close"))
            row = wx.BoxSizer(wx.HORIZONTAL)
            for button in (delete, refresh, close):
                row.Add(button, 0, wx.RIGHT, margin)
                button.Bind(wx.EVT_BUTTON, lambda event: dialog.EndModal(event.GetId()))
            layout.Add(row, 0, wx.ALL | wx.ALIGN_RIGHT, margin)

            def selected(event: wx.Event | None = None) -> None:
                index = choices.GetSelection()
                item = items[index] if index != wx.NOT_FOUND else None
                delete.Enable(bool(item and item.removable))
                details.ChangeValue(
                    self.describe(item) + "\n" + item.path
                    if item
                    else _("No configuration work files are listed.")
                )

            if items:
                choices.SetSelection(0)
            choices.Bind(wx.EVT_LISTBOX, selected)
            selected()
            close.SetDefault()
            dialog.SetSizer(layout)
            dialog.SetSize(dialog.FromDIP((860, 540)))
            dialog.SetMinSize(dialog.FromDIP((700, 440)))
            dialog.CentreOnParent()
            choices.SetFocus()
            result = dialog.ShowModal()
            index = choices.GetSelection()
        finally:
            dialog.Destroy()
            parent.view.buttons["work_files"].SetFocus()
        if result == wx.ID_REFRESH:
            self.show()
        elif (
            result == wx.ID_DELETE and index != wx.NOT_FOUND and items[index].removable
        ):
            item = items[index]
            if confirmation(
                parent.view,
                _("Remove configuration work file"),
                _(
                    "Remove only the reviewed work file %(path)s and its empty operation folder? The file will be checked again. Configurations, backups and required recovery files are preserved."
                )
                % {"path": item.path},
            ):
                parent.owner.submit(
                    lambda: self.service.remove(item),
                    lambda value: self.show(),
                    "configuration",
                    failed=lambda issue: self.restore_focus(),
                )

    def describe(self, item: ConfigWorkItem) -> str:
        _ = self.parent._
        purpose = {
            WorkKind.AUTH: _("Local rclone authentication"),
            WorkKind.SEED: _("New configuration seed"),
            WorkKind.DRAFT: _("Remote editor draft"),
            WorkKind.TEST: _("Connection test copy"),
            WorkKind.TRANSACTION: _("Configuration transaction candidate"),
            WorkKind.UNKNOWN: _("Unknown file or folder"),
        }[item.kind]
        state = {
            WorkState.UNUSED: _("Unused; eligible for removal"),
            WorkState.ACTIVE: _("Active or locked; preserved"),
            WorkState.RECOVERY: _("Referenced by configuration or recovery; preserved"),
            WorkState.UNKNOWN: _("Unverified provenance or contents; preserved"),
        }[item.state]
        modified = (
            self.parent.view.translation.time(datetime.fromisoformat(item.modified_at))
            if item.modified_at
            else _("File already absent")
        )
        history = (
            _("Referenced by a completed transaction")
            if item.history
            else _("No completed transaction reference")
        )
        return " | ".join((purpose, modified, state, history))
