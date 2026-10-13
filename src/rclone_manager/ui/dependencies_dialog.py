"""Reusable modeless installation selector; hiding it never cancels a worker."""

import wx

from rclone_manager.infrastructure.localization import Translation
from rclone_manager.ui.summary import Summary


class DependenciesDialog(wx.Dialog):
    def __init__(self, parent: wx.Frame, translation: Translation) -> None:
        _ = translation.gettext
        super().__init__(
            parent,
            title=_("Installations"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.return_focus: wx.Window | None = None
        layout = wx.BoxSizer(wx.VERTICAL)
        margin = self.FromDIP(12)
        layout.Add(
            wx.StaticText(self, label=_("&Rclone installations")), 0, wx.ALL, margin
        )
        self.rclone_list = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for index, (caption, width) in enumerate(
            ((_("Executable path"), 390), (_("Version"), 100), (_("State"), 180))
        ):
            self.rclone_list.InsertColumn(index, caption, width=self.FromDIP(width))
        layout.Add(self.rclone_list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        self.buttons: dict[str, wx.Button] = {}
        row = wx.WrapSizer(wx.HORIZONTAL)
        for key, label in (
            ("select", _("&Use selected rclone")),
            ("browse", _("&Browse...")),
            ("refresh", _("&Check again")),
            ("details", _("&Details...")),
        ):
            button = wx.Button(self, label=label)
            self.buttons[key] = button
            row.Add(button, 0, wx.ALL, self.FromDIP(4))
        layout.Add(row, 0, wx.ALL, self.FromDIP(8))
        self.selected_status = Summary(self, _("No rclone selected."))
        layout.Add(self.selected_status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        layout.Add(wx.StaticLine(self), 0, wx.EXPAND | wx.ALL, margin)
        self.winfsp = Summary(self, _("WinFsp: checking..."))
        layout.Add(self.winfsp, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        notice = Summary(self, _("WinFsp is required only for mounting."))
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, margin)
        row = wx.WrapSizer(wx.HORIZONTAL)
        for key, label in (
            ("install_rclone", _("Install rclone...")),
            ("install_winfsp", _("Install WinFsp...")),
            ("cancel_install", _("Cancel download")),
        ):
            button = wx.Button(self, label=label)
            button.Disable()
            button.Hide()
            self.buttons[key] = button
            row.Add(button, 0, wx.ALL, self.FromDIP(4))
        layout.Add(row, 0, wx.LEFT | wx.RIGHT, self.FromDIP(8))
        self.installation_status = Summary(self)
        layout.Add(self.installation_status, 0, wx.EXPAND | wx.ALL, margin)
        close = wx.Button(self, wx.ID_CANCEL, _("&Close"))
        close.Bind(wx.EVT_BUTTON, self._hide)
        layout.Add(close, 0, wx.ALL | wx.ALIGN_RIGHT, margin)
        self.SetSizer(layout)
        self.SetSize(self.FromDIP((780, 570)))
        self.SetMinSize(self.FromDIP((620, 480)))
        self.Bind(wx.EVT_CLOSE, self._hide)

    def open(self) -> None:
        if not self.IsShown():
            self.return_focus = wx.Window.FindFocus()
            self.CentreOnParent()
            self.Show()
            self.rclone_list.SetFocus()
        self.Raise()

    def _hide(self, event: wx.Event) -> None:
        self.Hide()
        if self.return_focus and not self.return_focus.IsBeingDeleted():
            self.return_focus.SetFocus()
