"""Native, selectable SSH identity review with explicit permanent-trust consent."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from btclone.application.remote_trust import inspect_host_key, trust_host_key
from btclone.domain.remotes import Remote, RemoteResult
from btclone.domain.ssh_trust import HostKeyOffer
from btclone.ui.dialogs import show_details

if TYPE_CHECKING:
    from btclone.ui.remote_controller import RemoteController


class HostKeyDialog(wx.Dialog):
    def __init__(
        self, parent: wx.Window, offer: HostKeyOffer, _: Callable[[str], str]
    ) -> None:
        super().__init__(
            parent,
            title=_("Trust SSH host key"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        layout = wx.BoxSizer(wx.VERTICAL)
        details = _(
            "Remote: %(remote)s\nHost: %(host)s\nPort: %(port)s\nOffered fingerprint: %(fingerprint)s\nPreviously pinned fingerprints: %(previous)s"
        ) % {
            "remote": offer.remote.name,
            "host": offer.host,
            "port": offer.port,
            "fingerprint": offer.fingerprint,
            "previous": ", ".join(offer.previous_fingerprints) or _("None available"),
        }
        details += "\n\n" + _(
            "Compare this fingerprint with the server operator's information through an independent trusted channel. A changed key may indicate an attack. Saving replaces this remote's previous host-key pins. Other connections using this remote also use the new pin."
        )
        if offer.known_hosts_file:
            details += "\n\n" + _(
                "Known hosts setting: %(path)s\nSaving switches this remote from this setting to the displayed key. The known hosts file itself is not changed."
            ) % {"path": offer.known_hosts_file}
        details += "\n\n" + _("Full public host key:") + "\n" + offer.public_key
        label = _("SSH server identity")
        layout.Add(wx.StaticText(self, label=label), 0, wx.ALL, 12)
        self.details = wx.TextCtrl(
            self, value=details, style=wx.TE_MULTILINE | wx.TE_READONLY, name=label
        )
        layout.Add(self.details, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        self.consent = wx.CheckBox(
            self, label=_("I have verified this key and want to trust it permanently.")
        )
        layout.Add(self.consent, 0, wx.ALL, 12)
        buttons = wx.StdDialogButtonSizer()
        self.save = wx.Button(self, wx.ID_OK, _("&Trust permanently"))
        cancel = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
        self.save.Enable(False)
        buttons.AddButton(self.save)
        buttons.AddButton(cancel)
        buttons.Realize()
        cancel.SetDefault()
        self.consent.Bind(
            wx.EVT_CHECKBOX, lambda event: self.save.Enable(self.consent.GetValue())
        )
        layout.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 12)
        self.SetSizer(layout)
        self.SetMinSize(self.FromDIP((580, 400)))
        self.SetSize(self.FromDIP((760, 540)))
        self.CentreOnParent()
        self.details.SetFocus()


class RemoteTrust:
    def __init__(self, controller: RemoteController) -> None:
        self.controller = controller

    def review(
        self, event: wx.Event | None = None, *, remote: Remote | None = None
    ) -> None:
        controller = self.controller
        if not controller.allowed("remote_trust"):
            return
        remote = remote or controller.view.selected()
        if remote is not None:
            controller.owner.submit(
                lambda: inspect_host_key(controller.service, remote),
                lambda offer: wx.CallAfter(self.confirm, offer),
                "configuration",
            )

    def confirm(self, offer: HostKeyOffer) -> None:
        controller = self.controller
        dialog = HostKeyDialog(controller.view, offer, controller._)
        try:
            accepted = dialog.ShowModal() == wx.ID_OK and dialog.consent.GetValue()
        finally:
            dialog.Destroy()
            controller.view.table.SetFocus()
        if accepted:
            controller.owner.submit(
                lambda: trust_host_key(controller.service, offer),
                self.saved,
                "configuration",
            )

    def saved(self, result: RemoteResult) -> None:
        controller = self.controller
        controller.workflows.completed(result)
        show_details(
            controller.view,
            controller._("SSH host key saved"),
            controller._(
                "The verified key is now stored permanently in the active configuration. Automatic acceptance of new keys is disabled for this remote. Run the connection test again to check authentication and directory access."
            ),
        )
        controller.view.table.SetFocus()
