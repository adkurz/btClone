"""Resizable native dialogs with selectable errors and persistent labels."""

from collections.abc import Callable

import wx


def focus_text_on_show(
    dialog: wx.Dialog, text: wx.TextCtrl, *, select: bool = False
) -> None:
    """Keep the preferred field when Windows initializes the default button."""
    text.SetFocus()

    def focus() -> None:
        if dialog and dialog.IsModal() and dialog.IsActive():
            text.SetFocus()
            if select:
                text.SelectAll()

    def initialize(event: wx.InitDialogEvent) -> None:
        event.Skip()
        wx.CallAfter(focus)

    dialog.Bind(wx.EVT_INIT_DIALOG, initialize)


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


def _details_field(
    dialog: wx.Dialog, label: str, value: str, visible_lines: int
) -> wx.TextCtrl:
    field = wx.TextCtrl(dialog, value=value, style=wx.TE_MULTILINE | wx.TE_READONLY)
    field.SetName(label)
    # Reserve readable space without relying on wx's default multiline best height.
    field.SetMinSize((-1, visible_lines * field.GetCharHeight() + dialog.FromDIP(8)))
    return field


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
        text = _details_field(dialog, title, details, visible_lines=3)
        layout.Add(text, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        technical = None
        if technical_details:
            label = _("Technical details")
            layout.Add(wx.StaticText(dialog, label=label), 0, wx.ALL, margin)
            technical = _details_field(
                dialog, label, technical_details, visible_lines=3
            )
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
            original = _details_field(dialog, label, display, visible_lines=6)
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
        # Every text field needs positive height for Windows to lay out its text.
        fitting = layout.ComputeFittingWindowSize(dialog)
        minimum = wx.Size(
            max(fitting.width, dialog.FromDIP(500)),
            max(fitting.height, dialog.FromDIP(300)),
        )
        dialog.SetMinSize(minimum)
        dialog.SetSize(
            wx.Size(
                max(minimum.width, dialog.FromDIP(680)),
                max(minimum.height, dialog.FromDIP(420)),
            )
        )
        dialog.Layout()
        if parent is None:
            dialog.CentreOnScreen()
        else:
            dialog.CentreOnParent()
        focus_text_on_show(dialog, text)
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

        def add_field(label: str, value: str) -> wx.TextCtrl:
            layout.Add(wx.StaticText(dialog, label=label), 0, wx.ALL, 8)
            text = wx.TextCtrl(
                dialog, value=value, style=wx.TE_MULTILINE | wx.TE_READONLY
            )
            layout.Add(text, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
            return text

        message = add_field(title, summary)
        add_field(details_label, details)
        layout.Add(dialog.CreateButtonSizer(wx.OK), 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        dialog.SetSizer(layout)
        dialog.SetMinSize((550, 300))
        dialog.SetSize((650, 350))
        focus_text_on_show(dialog, message)
        dialog.ShowModal()
    finally:
        dialog.Destroy()
