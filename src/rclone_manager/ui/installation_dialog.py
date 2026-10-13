"""Native, keyboard-operable consent; declining has no filesystem/network work."""

import wx

from rclone_manager.domain.installation import Dependency, Offer
from rclone_manager.ui.frame import MainFrame


def confirm_installation(frame: MainFrame, offer: Offer) -> bool:
    _ = frame.translation.gettext
    dialog = wx.Dialog(
        frame,
        title=_("Review dependency installation"),
        size=(760, 470),
        style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
    )
    layout = wx.BoxSizer(wx.VERTICAL)
    notice = wx.StaticText(
        dialog,
        label=_(
            "Installation requires your consent. The application stays unelevated and does not change the global PATH. Existing installations are preserved."
        ),
    )
    notice.Wrap(700)
    layout.Add(notice, 0, wx.ALL, 12)
    layout.Add(
        wx.StaticText(dialog, label=_("Version, source and destination")),
        0,
        wx.LEFT | wx.RIGHT,
        12,
    )
    details = wx.TextCtrl(dialog, style=wx.TE_READONLY | wx.TE_MULTILINE)
    details.SetValue(
        _(
            "Dependency: %(dependency)s\nVersion: %(version)s\nDownload source: %(source)s\nDestination: %(destination)s\nSHA-256: %(hash)s"
        )
        % {
            "dependency": offer.artifact.dependency.value,
            "version": offer.artifact.version,
            "source": offer.artifact.url,
            "destination": offer.destination,
            "hash": offer.artifact.sha256,
        }
    )
    layout.Add(details, 1, wx.EXPAND | wx.ALL, 12)
    warning = wx.StaticText(
        dialog,
        label=_(
            "WinFsp uses the signed Windows installer with its full interface and a UAC prompt. Review its license and cancel there if needed. Windows may require a restart; this application will not restart it automatically."
        )
        if offer.artifact.dependency == Dependency.WINFSP
        else _(
            "Rclone will be installed separately in your local Programs directory. Download cancellation preserves existing installations. After installation, explicitly select the verified executable."
        ),
    )
    warning.Wrap(700)
    layout.Add(warning, 0, wx.ALL, 12)
    buttons = wx.BoxSizer(wx.HORIZONTAL)
    yes = wx.Button(dialog, wx.ID_OK, label=_("Download and install"))
    no = wx.Button(dialog, wx.ID_CANCEL, label=_("Not now"))
    buttons.Add(yes, 0, wx.ALL, 8)
    buttons.Add(no, 0, wx.ALL, 8)
    layout.Add(buttons, 0, wx.ALIGN_RIGHT)
    dialog.SetSizer(layout)
    no.SetDefault()
    no.SetFocus()
    try:
        return dialog.ShowModal() == wx.ID_OK
    finally:
        dialog.Destroy()
