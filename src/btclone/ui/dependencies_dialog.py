"""Read-only dependency discovery with explicit selection of existing rclone."""

import wx

from btclone.infrastructure.localization import Translation
from btclone.ui.summary import Summary


class DependenciesDialog(wx.Dialog):
    def __init__(self, parent: wx.Frame, translation: Translation) -> None:
        _ = translation.gettext
        super().__init__(
            parent,
            title=_("Installations"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.return_focus: wx.Window | None = None
        self.fallback_focus: wx.Window | None = None
        layout = wx.BoxSizer(wx.VERTICAL)
        margin = self.FromDIP(12)
        self.selected_status = Summary(self, _("No rclone selected."))
        layout.Add(self.selected_status, 0, wx.EXPAND | wx.ALL, margin)
        label = wx.StaticText(self, label=_("&Rclone installations"))
        layout.Add(label, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        self.rclone_list = wx.ListCtrl(
            self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, name=label.GetLabelText()
        )
        for index, (caption, width) in enumerate(
            ((_("Version"), 160), (_("State"), 120), (_("Executable path"), 360))
        ):
            self.rclone_list.InsertColumn(index, caption, width=self.FromDIP(width))
        self.rclone_list.Bind(wx.EVT_SIZE, self._resize_path_column)
        layout.Add(self.rclone_list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        self.search_status = Summary(self)
        layout.Add(self.search_status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        self.buttons: dict[str, wx.Button] = {}
        row = wx.WrapSizer(wx.HORIZONTAL)
        for key, label in (
            ("select", _("&Use selection")),
            ("browse", _("Choose rclone.e&xe...")),
            ("refresh", _("Search &again")),
            ("details", _("&Details...")),
        ):
            button = wx.Button(self, label=label)
            self.buttons[key] = button
            row.Add(button, 0, wx.ALL, self.FromDIP(4))
        layout.Add(row, 0, wx.ALL, self.FromDIP(8))
        layout.Add(wx.StaticLine(self), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        self.winfsp = Summary(self, _("WinFsp: checking..."))
        layout.Add(self.winfsp, 0, wx.EXPAND | wx.ALL, margin)
        close = wx.Button(self, wx.ID_CANCEL, _("&Close"))
        close.Bind(wx.EVT_BUTTON, self._hide)
        layout.Add(close, 0, wx.ALL | wx.ALIGN_RIGHT, margin)
        self.SetSizer(layout)
        self.SetSize(self.FromDIP((740, 450)))
        self.SetMinSize(self.FromDIP((620, 420)))
        self.Bind(wx.EVT_CLOSE, self._hide)

    def _resize_path_column(self, event: wx.SizeEvent) -> None:
        table = self.rclone_list
        available = (
            table.GetClientSize().width
            - table.GetColumnWidth(0)
            - table.GetColumnWidth(1)
        )
        table.SetColumnWidth(2, max(self.FromDIP(230), available))
        event.Skip()

    def open(self, *, fallback: wx.Window | None = None) -> None:
        if not self.IsShown():
            self.return_focus = wx.Window.FindFocus()
            self.fallback_focus = fallback
            self.CentreOnParent()
            self.Show()
            self.rclone_list.SetFocus()
        self.Raise()

    def _hide(self, event: wx.Event) -> None:
        self.Hide()
        for control in (self.return_focus, self.fallback_focus):
            if (
                control
                and not control.IsBeingDeleted()
                and control.IsShownOnScreen()
                and control.IsEnabled()
            ):
                control.SetFocus()
                break
        self.return_focus = self.fallback_focus = None
