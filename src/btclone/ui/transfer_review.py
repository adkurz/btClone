"""Selectable native destructive-operation review with a conservative default."""

import wx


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
