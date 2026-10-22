"""Native labelled transfer profile editor; every option affects the real job."""

from uuid import uuid4

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.transfers import (
    Endpoint,
    TransferDefaults,
    TransferKind,
    TransferProfile,
)
from btclone.infrastructure.localization import Translation


class TransferForm(wx.Dialog):
    def __init__(
        self,
        parent,
        translation: Translation,
        config_id: str,
        remotes,
        profile: TransferProfile | None = None,
        *,
        defaults: TransferDefaults,
    ) -> None:
        self._ = _ = translation.gettext
        super().__init__(
            parent,
            title=_("Transfer profile"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.config_id, self.remotes, self.profile = config_id, remotes, profile
        self.result = None
        self.fields = {}
        self.locations = {}
        self.browse_buttons = {}
        self.SetSize(self.FromDIP((660, 700)))
        self.SetMinSize(self.FromDIP((560, 420)))
        body = scrolled.ScrolledPanel(self)
        layout = wx.BoxSizer(wx.VERTICAL)

        def text(key, caption, value="", multiline=False):
            label = wx.StaticText(body, label=caption)
            label.Wrap(self.FromDIP(520))
            layout.Add(label, 0, wx.LEFT | wx.TOP, 10)
            control = wx.TextCtrl(
                body, value=value, style=wx.TE_MULTILINE if multiline else 0
            )
            layout.Add(control, 0, wx.EXPAND | wx.ALL, 10)
            self.fields[key] = control
            return control

        text("name", _("Profile &name"), profile.name if profile else "")
        layout.Add(wx.StaticText(body, label=_("&Operation")), 0, wx.LEFT | wx.TOP, 10)
        self.kind = wx.Choice(
            body,
            choices=[
                _("Copy"),
                _("Move (remove source files)"),
                _("One-way sync (delete destination-only files)"),
            ],
        )
        self.kind.SetSelection(list(TransferKind).index(profile.kind) if profile else 0)
        layout.Add(self.kind, 0, wx.EXPAND | wx.ALL, 10)

        def limit_value(key: str) -> str:
            value = getattr(profile, key) if profile else None
            return str(value if value is not None else getattr(defaults, key))

        for key, caption, path_caption, browse_caption in (
            (
                "source",
                _("&Source location"),
                _("Source &directory"),
                _("Choose source folder..."),
            ),
            (
                "destination",
                _("Destination &location"),
                _("Destination d&irectory"),
                _("Choose destination folder..."),
            ),
            (
                "backup",
                _("&Backup location"),
                _("Backup director&y (empty disables version backups)"),
                _("Choose backup folder..."),
            ),
        ):
            endpoint = getattr(profile, key) if profile else None
            layout.Add(wx.StaticText(body, label=caption), 0, wx.LEFT | wx.TOP, 10)
            location = wx.Choice(
                body, choices=[_("Local folder"), *(r.name for r in remotes)]
            )
            selected = next(
                (
                    i + 1
                    for i, r in enumerate(remotes)
                    if endpoint and endpoint.remote_id == r.remote_id
                ),
                0,
            )
            location.SetSelection(selected)
            self.locations[key] = location
            layout.Add(location, 0, wx.EXPAND | wx.ALL, 10)
            text(key, path_caption, endpoint.path if endpoint else "")
            browse = wx.Button(body, label=browse_caption)
            layout.Add(browse, 0, wx.ALL, 10)
            self.browse_buttons[key] = browse
            browse.Show(selected == 0)
            browse.Bind(wx.EVT_BUTTON, lambda event, key=key: self.browse(key))
            location.Bind(
                wx.EVT_CHOICE, lambda event, key=key: self.update_location(key)
            )
        for key, caption, value in (
            (
                "includes",
                _("Include patterns (one per line; empty includes all)"),
                "\n".join(profile.includes) if profile else "",
            ),
            (
                "excludes",
                _("Exclude patterns (one per line)"),
                "\n".join(profile.excludes) if profile else "",
            ),
            (
                "bandwidth",
                _("Bandwidth limit (bytes/second; 0 is unlimited)"),
                limit_value("bandwidth"),
            ),
            (
                "transfers",
                _("Concurrent file transfers (1 to 16)"),
                limit_value("transfers"),
            ),
            (
                "checkers",
                _("Concurrent checks (1 to 32)"),
                limit_value("checkers"),
            ),
            (
                "max_delete",
                _(
                    "Maximum destination deletions per sync (-1 is unlimited; 0 blocks deletions)"
                ),
                limit_value("max_delete"),
            ),
        ):
            text(key, caption, value, key in {"includes", "excludes"})
        self.checksum = wx.CheckBox(
            body,
            label=_("Compare with &checksums where supported (otherwise size only)"),
        )
        self.checksum.SetValue(profile.checksum if profile else defaults.checksum)
        layout.Add(self.checksum, 0, wx.ALL, 10)
        defaults_notice = wx.StaticText(
            body,
            label=_(
                "New profiles start with defaults read from the selected rclone installation. Saved profiles keep their values."
            ),
        )
        defaults_notice.Wrap(self.FromDIP(520))
        layout.Add(defaults_notice, 0, wx.EXPAND | wx.ALL, 10)
        notice = wx.StaticText(
            body,
            label=_(
                "Directories transfer their contents. Remote directories are relative to the selected remote. Backups must use a separate directory on the destination filesystem. Rclone verifies supported checksums after copying; providers differ. Every start requires a preview and confirmation."
            ),
        )
        notice.Wrap(self.FromDIP(580))
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, 10)
        layout.Add(
            wx.StaticText(body, label=_("Validation details")), 0, wx.LEFT | wx.TOP, 10
        )
        self.error = wx.TextCtrl(body, style=wx.TE_READONLY | wx.TE_MULTILINE)
        layout.Add(self.error, 0, wx.EXPAND | wx.ALL, 10)
        body.SetSizer(layout)
        body.SetupScrolling(scroll_x=False)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(body, 1, wx.EXPAND)
        outer.Add(
            self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 10
        )
        self.SetSizer(outer)
        self.Bind(wx.EVT_BUTTON, self.save, id=wx.ID_OK)
        self.CentreOnParent()
        self.fields["name"].SetFocus()

    def update_location(self, key: str) -> None:
        """Offer the native directory picker only for local endpoints."""
        button = self.browse_buttons[key]
        button.Show(self.locations[key].GetSelection() == 0)
        body = button.GetParent()
        body.Layout()
        body.FitInside()

    def browse(self, key: str) -> None:
        if self.locations[key].GetSelection() != 0:
            return
        dialog = wx.DirDialog(self, self._("Choose a local directory"))
        try:
            if dialog.ShowModal() == wx.ID_OK:
                self.locations[key].SetSelection(0)
                self.fields[key].ChangeValue(dialog.GetPath())
        finally:
            dialog.Destroy()
            self.fields[key].SetFocus()

    def collect(self) -> TransferProfile:
        def endpoint(key: str) -> Endpoint:
            index = self.locations[key].GetSelection()
            return Endpoint(
                self.fields[key].GetValue(),
                self.remotes[index - 1].remote_id if index > 0 else "",
            )

        return TransferProfile(
            self.profile.profile_id if self.profile else str(uuid4()),
            self.config_id,
            self.fields["name"].GetValue(),
            endpoint("source"),
            endpoint("destination"),
            list(TransferKind)[self.kind.GetSelection()],
            tuple(self.fields["includes"].GetValue().splitlines()),
            tuple(self.fields["excludes"].GetValue().splitlines()),
            *(
                int(self.fields[key].GetValue())
                for key in ("bandwidth", "transfers", "checkers", "max_delete")
            ),
            self.checksum.GetValue(),
            endpoint("backup") if self.fields["backup"].GetValue() else None,
        )

    def save(self, event: wx.Event | None = None) -> None:
        try:
            self.result = self.collect()
        except ValueError, IndexError:
            self.error.ChangeValue(
                self._(
                    "Review the directories, filters and numeric limits. Source and destination must differ; backup must use the destination location."
                )
            )
            self.error.GetParent().Layout()
            self.fields["name"].SetFocus()
            return
        self.EndModal(wx.ID_OK)
