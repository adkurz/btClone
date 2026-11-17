"""Native name entry before selecting a storage provider."""

from collections.abc import Callable, Collection

import wx

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import new_remote_name
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text


class RemoteNameDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        existing: Collection[str],
        _: Callable[[str], str],
    ) -> None:
        super().__init__(
            parent,
            title=_("Add remote"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.existing, self._ = existing, _
        self.name = ""
        layout = wx.BoxSizer(wx.VERTICAL)
        margin = self.FromDIP(12)
        layout.Add(wx.StaticText(self, label=_("&Remote name")), 0, wx.ALL, margin)
        self.entry = wx.TextCtrl(self)
        self.entry.SetMinSize(self.FromDIP((350, -1)))
        layout.Add(self.entry, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        layout.Add(
            self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, margin
        )
        next_button = self.FindWindow(wx.ID_OK)
        next_button.SetLabel(_("&Next"))
        next_button.SetDefault()
        next_button.MoveAfterInTabOrder(self.entry)
        self.Bind(wx.EVT_BUTTON, self.accept, id=wx.ID_OK)
        self.SetSizerAndFit(layout)
        self.SetMinSize(self.GetSize())
        self.CentreOnParent()
        self.entry.SetFocus()

    def accept(self, event: wx.CommandEvent) -> None:
        try:
            self.name = new_remote_name(self.entry.GetValue(), self.existing)
        except OperationError as exc:
            _ = self._
            message = (
                issue_text(exc.issue, _)
                if exc.issue == Issue.REMOTE_NAME_EXISTS
                else _("Enter a valid remote name with at least two characters.")
            )
            show_details(self, _("Validation details"), message)
            self.entry.SetFocus()
            self.entry.SelectAll()
            return
        self.EndModal(wx.ID_OK)
