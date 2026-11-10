"""Native review of nonsecret work-file metadata; filesystem work stays on worker."""

from datetime import datetime
from typing import TYPE_CHECKING

import wx

from btclone.application.config_work import ConfigurationWorkFiles
from btclone.domain.config_work import ConfigWorkItem, WorkKind, WorkRemoval, WorkState
from btclone.domain.models import Issue
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.config_controller import ConfigurationController


class ConfigurationWorkActions:
    def __init__(self, parent: ConfigurationController) -> None:
        self.parent = parent
        self.service = ConfigurationWorkFiles(parent.service)

    def show(
        self, event: wx.Event | None = None, *, parent: wx.Window | None = None
    ) -> None:
        focus = (
            wx.Window.FindFocus() if parent else self.parent.view.buttons["work_files"]
        )
        self._load(parent or self.parent.view, focus)

    def _load(self, parent: wx.Window, focus: wx.Window | None) -> None:
        self.parent.owner.submit(
            self.service.inventory,
            lambda items: self.review(parent, focus, items),
            "configuration",
            failed=lambda issue: self.restore_focus(focus),
        )

    @staticmethod
    def restore_focus(focus: wx.Window | None) -> None:
        """Return to the initiating control when it can still receive focus."""
        if (
            focus
            and not focus.IsBeingDeleted()
            and focus.IsShownOnScreen()
            and focus.IsEnabled()
        ):
            focus.SetFocus()

    def review(
        self,
        parent: wx.Window,
        focus: wx.Window | None,
        items: tuple[ConfigWorkItem, ...],
    ) -> None:
        if not parent or parent.IsBeingDeleted() or not parent.IsShown():
            return
        _ = self.parent._
        dialog = wx.Dialog(
            parent,
            title=_("Configuration work files"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        try:
            display = wx.Display.GetFromWindow(parent)
            area = wx.Display(max(0, display)).GetClientArea()
            inset = dialog.FromDIP(8)
            preferred = dialog.FromDIP((860, 540))
            width = min(preferred.width, area.width - 2 * inset)
            height = min(preferred.height, area.height - 2 * inset)
            minimum = dialog.FromDIP((600, 420))
            min_width = min(minimum.width, width)
            dialog.SetMinSize((min_width, min(minimum.height, height)))
            dialog.SetSize(
                area.x + (area.width - width) // 2,
                area.y + (area.height - height) // 2,
                width,
                height,
            )
            layout = wx.BoxSizer(wx.VERTICAL)
            margin = dialog.FromDIP(8)
            delete = wx.Button(dialog, wx.ID_DELETE, _("&Remove selected files..."))
            refresh = wx.Button(dialog, wx.ID_REFRESH, _("Re&fresh"))
            close = wx.Button(dialog, wx.ID_CANCEL, _("&Close"))
            row = wx.WrapSizer(wx.HORIZONTAL)
            for button in (delete, refresh, close):
                row.Add(button, 0, wx.RIGHT, margin)
                button.Bind(wx.EVT_BUTTON, lambda event: dialog.EndModal(event.GetId()))
            layout.Add(row, 0, wx.EXPAND | wx.ALL, margin)
            explanation = _(
                "Use Shift+Arrow to select a range, or Ctrl+Arrow and Ctrl+Space to select individual files. The list shows up to 1,000 entries. Removal does not guarantee secure erasure."
            )
            hint = wx.StaticText(dialog, label=explanation)
            border = width - dialog.GetClientSize().width
            hint.Wrap(max(1, min_width - border - 2 * margin))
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
                style=wx.LB_EXTENDED | wx.LB_HSCROLL,
            )
            choices.SetMinSize((1, dialog.FromDIP(50)))
            layout.Add(choices, 1, wx.EXPAND | wx.ALL, margin)
            layout.Add(
                wx.StaticText(dialog, label=_("Selection &details")),
                0,
                wx.LEFT | wx.RIGHT,
                margin,
            )
            details = wx.TextCtrl(dialog, style=wx.TE_MULTILINE | wx.TE_READONLY)
            details.SetMinSize((1, dialog.FromDIP(50)))
            layout.Add(details, 1, wx.EXPAND | wx.ALL, margin)
            first_eligible = next(
                (index for index, item in enumerate(items) if item.can_remove), None
            )

            def selected(event: wx.Event | None = None) -> None:
                selection = tuple(items[index] for index in choices.GetSelections())
                can_remove = bool(selection) and all(
                    item.can_remove for item in selection
                )
                delete.Enable(can_remove)
                text = "\n\n".join(
                    "\n".join(
                        line
                        for line in (self.describe(item), item.path, item.payload)
                        if line
                    )
                    for item in selection
                )
                if first_eligible is None:
                    message = _(
                        "This list contains no work files eligible for removal."
                    )
                elif not can_remove:
                    message = _(
                        "Select only work files marked as eligible for removal."
                    )
                else:
                    message = ""
                details.ChangeValue(
                    "\n\n".join(part for part in (message, text) if part)
                )

            if items:
                choices.SetSelection(
                    first_eligible if first_eligible is not None else 0
                )
            choices.Bind(wx.EVT_LISTBOX, selected)
            selected()
            close.SetDefault()
            dialog.SetSizer(layout)
            dialog.Layout()
            choices.SetFocus()
            result = dialog.ShowModal()
            selection = tuple(items[index] for index in choices.GetSelections())
        finally:
            dialog.Destroy()
            self.restore_focus(focus)
        if result == wx.ID_REFRESH:
            self._load(parent, focus)
        elif (
            result == wx.ID_DELETE
            and selection
            and all(item.can_remove for item in selection)
        ):
            self.remove(parent, focus, selection)

    def remove(
        self,
        parent: wx.Window,
        focus: wx.Window | None,
        selection: tuple[ConfigWorkItem, ...],
    ) -> None:
        _ = self.parent._
        count = len(selection)
        question = self.parent.view.translation.catalog.ngettext(
            "Remove the selected work file and its empty operation folder?",
            "Remove the %(count)s selected work files and their empty operation folders?",
            count,
        ) % {"count": count}
        unverified = any(item.state == WorkState.UNVERIFIED for item in selection)
        if unverified:
            question += "\n\n" + _(
                "Some selected work files have no matching record of their contents. Close other btClone or rclone sessions using these files and confirm only if you no longer need them."
            )
        if confirmation(
            parent,
            _("Remove unverified work files")
            if unverified
            else _("Remove configuration work files"),
            question
            + "\n\n"
            + _("Each selected entry will be checked again before removal."),
        ):
            self.parent.owner.submit(
                lambda: self.service.remove_many(
                    selection, allow_unverified=unverified
                ),
                lambda results: self.removed(parent, focus, results),
                "configuration",
                failed=lambda issue: self.restore_focus(focus),
            )

    def removed(
        self,
        parent: wx.Window,
        focus: wx.Window | None,
        results: tuple[WorkRemoval, ...],
    ) -> None:
        _ = self.parent._
        lines = []
        for result in results:
            if result.issue == Issue.NONE:
                line = _("Cleaned up %(path)s") % {"path": result.path}
            else:
                line = _("Cleanup incomplete for %(path)s") % {"path": result.path}
                line += "\n" + _("Safe diagnostic code: %(code)s") % {
                    "code": result.issue.value,
                }
            lines.append(line)
        self.restore_focus(focus)
        can_refresh = bool(parent and not parent.IsBeingDeleted() and parent.IsShown())
        show_details(
            parent if can_refresh else self.parent.owner.frame,
            _("Work file cleanup results"),
            "\n\n".join(lines),
        )
        if can_refresh:
            self._load(parent, focus)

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
            WorkState.UNVERIFIED: _(
                "Missing or outdated receipt; removable after explicit confirmation"
            ),
            WorkState.ACTIVE: _("Active or locked; preserved"),
            WorkState.RECOVERY: _("Referenced by configuration or recovery; preserved"),
            WorkState.UNKNOWN: _("Unrecognized or unsafe work entry; preserved"),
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
