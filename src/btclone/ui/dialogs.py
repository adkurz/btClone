"""Resizable native dialogs with selectable errors and persistent labels."""

from collections.abc import Callable

import wx


def copy_text(text: str) -> bool:
    """Transfer the selected text to the Windows clipboard on the GUI thread."""
    if not wx.TheClipboard.Open():
        return False
    try:
        return (
            wx.TheClipboard.SetData(wx.TextDataObject(text)) and wx.TheClipboard.Flush()
        )
    finally:
        wx.TheClipboard.Close()


def show_details(
    parent: wx.Window | None,
    title: str,
    details: str,
    *,
    action: str | None = None,
    technical_details: str = "",
    rclone_message: str = "",
    _: Callable[[str], str] = str,
) -> bool:
    """Keep technical evidence selectable on demand and restore the caller's focus."""
    focus = wx.Window.FindFocus() if parent is not None else None
    style = wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
    if parent is None:
        style |= wx.DIALOG_NO_PARENT
    dialog = wx.Dialog(parent, title=title, style=style)
    try:
        layout = wx.BoxSizer(wx.VERTICAL)
        margin = dialog.FromDIP(12)
        layout.Add(wx.StaticText(dialog, label=title), 0, wx.ALL, margin)
        text = wx.TextCtrl(
            dialog, value=details, style=wx.TE_MULTILINE | wx.TE_READONLY
        )
        text.SetName(title)
        layout.Add(text, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        technical = None
        if technical_details:
            label = _("Technical details")
            layout.Add(wx.StaticText(dialog, label=label), 0, wx.ALL, margin)
            technical = wx.TextCtrl(
                dialog, value=technical_details, style=wx.TE_MULTILINE | wx.TE_READONLY
            )
            technical.SetName(label)
            layout.Add(technical, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        copy_button = None
        if technical is not None:
            copy_button = wx.Button(dialog, label=_("&Copy details"))

            def copy_details(event: wx.Event) -> None:
                if not copy_text(technical_details):
                    wx.MessageBox(
                        _(
                            "The details could not be copied. You can select and copy the text from the technical details field."
                        ),
                        title,
                        wx.OK | wx.ICON_WARNING,
                        dialog,
                    )
                    technical.SetFocus()

            copy_button.Bind(wx.EVT_BUTTON, copy_details)
        if rclone_message:
            if copy_button is not None:
                layout.Add(copy_button, 0, wx.ALIGN_RIGHT | wx.TOP | wx.RIGHT, margin)
            label = _("Original rclone error output")
            layout.Add(wx.StaticText(dialog, label=label), 0, wx.ALL, margin)
            # The native control cannot represent embedded NULs or lone surrogates.
            display = (
                rclone_message.encode("utf-8", errors="backslashreplace")
                .decode("utf-8")
                .replace("\x00", "\\x00")
            )
            original = wx.TextCtrl(
                dialog, value=display, style=wx.TE_MULTILINE | wx.TE_READONLY
            )
            original.SetName(label)
            layout.Add(original, 2, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        action_button = None
        if action:
            action_button = wx.Button(dialog, label=action)
            action_button.Bind(
                wx.EVT_BUTTON, lambda event: dialog.EndModal(wx.ID_APPLY)
            )
        # Create the standard OK button last so Tab follows the reading order.
        buttons = dialog.CreateButtonSizer(wx.OK)
        if action_button is not None:
            buttons.Prepend(
                action_button, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, margin
            )
        if copy_button is not None and not rclone_message:
            buttons.Prepend(copy_button, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, margin)
        layout.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, margin)
        dialog.SetSizer(layout)
        dialog.SetMinSize(dialog.FromDIP((500, 300)))
        dialog.SetSize(dialog.FromDIP((680, 420)))
        if parent is None:
            dialog.CentreOnScreen()
        else:
            dialog.CentreOnParent()
        text.SetFocus()
        return dialog.ShowModal() == wx.ID_APPLY
    finally:
        dialog.Destroy()
        if focus and not focus.IsBeingDeleted():
            focus.SetFocus()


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
