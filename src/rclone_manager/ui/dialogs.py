"""Resizable native dialogs with selectable errors and persistent labels."""

import wx


def show_error(
    parent: wx.Window | None, title: str, summary: str, details: str, details_label: str
) -> None:
    dialog = wx.Dialog(
        parent, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
    )
    try:
        layout = wx.BoxSizer(wx.VERTICAL)
        for label, value in ((title, summary), (details_label, details)):
            layout.Add(wx.StaticText(dialog, label=label), 0, wx.ALL, 8)
            text = wx.TextCtrl(
                dialog, value=value, style=wx.TE_MULTILINE | wx.TE_READONLY
            )
            layout.Add(text, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        layout.Add(dialog.CreateButtonSizer(wx.OK), 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        dialog.SetSizer(layout)
        dialog.SetMinSize((550, 300))
        dialog.SetSize((650, 350))
        dialog.ShowModal()
    finally:
        dialog.Destroy()
