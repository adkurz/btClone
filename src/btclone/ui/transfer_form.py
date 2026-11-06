"""Native labelled transfer profile editor; every option affects the real job."""

from collections.abc import Callable
from uuid import uuid4

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.bisync import BisyncOptions
from btclone.domain.transfers import (
    Endpoint,
    TransferDefaults,
    TransferKind,
    TransferProfile,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.bisync_options import BisyncOptionError, BisyncOptionsPanel
from btclone.ui.dialogs import show_error


class TransferInputError(ValueError):
    """A safe, translated validation message and its correction target."""

    def __init__(self, message: str, control: wx.Window) -> None:
        super().__init__(message)
        self.control = control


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
        submit: Callable[[TransferProfile], None] | None = None,
    ) -> None:
        self._ = _ = translation.gettext
        super().__init__(
            parent,
            title=_("Transfer profile"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.config_id, self.remotes, self.profile = config_id, remotes, profile
        self.profile_id = profile.profile_id if profile else str(uuid4())
        self.submit = submit
        self.pending = False
        self.result = None
        self.fields = {}
        self.locations = {}
        self.browse_buttons = {}
        self.endpoint_controls = {}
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
                _("Bisync (bidirectional synchronization)"),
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
            (
                "source_backup",
                _("Path1 backup location (Bisync)"),
                _("Path1 backup directory (empty disables version backups)"),
                _("Choose Path1 backup folder..."),
            ),
        ):
            before = len(body.GetChildren())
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
                wx.NOT_FOUND,
            )
            if selected == wx.NOT_FOUND:
                selected = (
                    location.Append(_("(Remote unavailable)"))
                    if endpoint and endpoint.remote_id
                    else 0
                )
            location.SetSelection(selected)
            self.locations[key] = location
            layout.Add(location, 0, wx.EXPAND | wx.ALL, 10)
            path = endpoint.path if endpoint else ""
            if endpoint and not path and key in {"backup", "source_backup"}:
                # Keep an existing remote-root backup distinct from a cleared field.
                path = "/"
            text(key, path_caption, path)
            browse = wx.Button(body, label=browse_caption)
            layout.Add(browse, 0, wx.ALL, 10)
            self.browse_buttons[key] = browse
            browse.Show(selected == 0)
            browse.Bind(wx.EVT_BUTTON, lambda event, key=key: self.browse(key))
            location.Bind(
                wx.EVT_CHOICE, lambda event, key=key: self.update_location(key)
            )
            self.endpoint_controls[key] = list(body.GetChildren())[before:]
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
                _("Concurrent file transfers (positive integer)"),
                limit_value("transfers"),
            ),
            (
                "checkers",
                _("Concurrent checks (positive integer)"),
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
            if key == "max_delete":
                self.deletion_controls = list(body.GetChildren())[-2:]
        self.bisync_options = BisyncOptionsPanel(
            body, _, profile.bisync if profile else BisyncOptions(), defaults.bisync
        )
        layout.Add(self.bisync_options, 0, wx.EXPAND | wx.ALL, 8)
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
                "Directories transfer their contents. Remote directories are relative to the selected remote: /test means test, and / means its root. Backups must use a separate directory on the destination filesystem. Rclone verifies supported checksums after copying; providers differ. Every start requires a preview and confirmation."
            ),
        )
        notice.Wrap(self.FromDIP(580))
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, 10)
        body.SetSizer(layout)
        body.SetupScrolling(scroll_x=False)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(body, 1, wx.EXPAND)
        outer.Add(
            self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 10
        )
        self.SetSizer(outer)
        self.Bind(wx.EVT_BUTTON, self.save, id=wx.ID_OK)
        self.Bind(wx.EVT_BUTTON, self.cancel, id=wx.ID_CANCEL)
        self.Bind(wx.EVT_CLOSE, self.close)
        self.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.kind.Bind(wx.EVT_CHOICE, self.update_kind)
        self.update_kind()
        self.CentreOnParent()
        self.fields["name"].SetFocus()

    def update_kind(self, event=None) -> None:
        bisync = list(TransferKind)[self.kind.GetSelection()] == TransferKind.BISYNC
        self.bisync_options.Show(bisync)
        for control in self.endpoint_controls["source_backup"]:
            control.Show(bisync)
        if bisync:
            self.update_location("source_backup")
        for control in self.deletion_controls:
            control.Show(not bisync)
        body = self.kind.GetParent()
        body.Layout()
        body.FitInside()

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
            location = self.locations[key]
            index = location.GetSelection()
            if not 0 <= index <= len(self.remotes):
                raise TransferInputError(
                    self._(
                        "The saved remote is unavailable. Choose an available remote or a local folder."
                    ),
                    location,
                )
            path = self.fields[key].GetValue()
            # The editor accepts /folder and / as remote-relative notation.
            # Keep the domain/persisted representation relative and reject //.
            if index > 0:
                path = path.removeprefix("/")
            try:
                return Endpoint(
                    path, self.remotes[index - 1].remote_id if index > 0 else ""
                )
            except ValueError, IndexError:
                raise TransferInputError(
                    self._(
                        "Review this directory. Local directories must be absolute and below the drive root. Remote directories use forward slashes; / means the selected remote's root. Parent traversal and inline remote names are not allowed."
                    ),
                    self.fields[key],
                ) from None

        limits = []
        for key in ("bandwidth", "transfers", "checkers", "max_delete"):
            try:
                limits.append(int(self.fields[key].GetValue()))
            except ValueError:
                raise TransferInputError(
                    self._("Enter a whole number within the range shown in the label."),
                    self.fields[key],
                ) from None
        source, destination = endpoint("source"), endpoint("destination")
        kind = list(TransferKind)[self.kind.GetSelection()]
        backup = endpoint("backup") if self.fields["backup"].GetValue() else None
        if (
            backup
            and kind != TransferKind.BISYNC
            and backup.remote_id != destination.remote_id
        ):
            raise TransferInputError(
                self._("The backup must use the same location as the destination."),
                self.locations["backup"],
            )

        source_backup = (
            endpoint("source_backup")
            if kind == TransferKind.BISYNC and self.fields["source_backup"].GetValue()
            else None
        )
        try:
            bisync = (
                self.bisync_options.collect()
                if kind == TransferKind.BISYNC
                else BisyncOptions()
            )
        except BisyncOptionError as exc:
            raise TransferInputError(str(exc), exc.control) from None
        except ValueError:
            raise TransferInputError(
                self._(
                    "Review the Bisync options. The deletion percentage must be between 0 and 100, or empty for the rclone default."
                ),
                self.bisync_options.controls["max_delete"],
            ) from None

        return TransferProfile(
            self.profile_id,
            self.config_id,
            self.fields["name"].GetValue(),
            source,
            destination,
            kind,
            tuple(self.fields["includes"].GetValue().splitlines()),
            tuple(self.fields["excludes"].GetValue().splitlines()),
            *limits,
            self.checksum.GetValue(),
            backup,
            bisync,
            source_backup,
        )

    def save(self, event: wx.Event | None = None) -> None:
        if self.pending:
            return
        try:
            result = self.collect()
        except (ValueError, IndexError) as exc:
            message = (
                str(exc)
                if isinstance(exc, TransferInputError)
                else self._(
                    "Review the profile name, directories, filters and numeric limits. Source and destination must differ."
                )
            )
            show_error(
                self,
                self._("Error"),
                message,
                self._("Safe diagnostic code: %(code)s") % {"code": "transfer_input"},
                self._("Details"),
            )
            control = (
                exc.control
                if isinstance(exc, TransferInputError)
                else self.fields["name"]
            )
            control.SetFocus()
            return
        if self.submit is not None:
            self.set_pending(True)
            self.submit(result)
        else:
            self.saved(result)

    def set_pending(self, pending: bool) -> None:
        """Freeze the draft and dismissal until the worker returns its outcome."""
        self.pending = pending
        for control in (
            *self.fields.values(),
            *self.locations.values(),
            *self.browse_buttons.values(),
            self.kind,
            self.checksum,
            self.bisync_options,
            self.FindWindowById(wx.ID_OK, self),
            self.FindWindowById(wx.ID_CANCEL, self),
        ):
            control.Enable(not pending)

    def saved(self, result: TransferProfile) -> None:
        """Close only after validation and durable storage have succeeded."""
        self.result = result
        self.set_pending(False)
        self.EndModal(wx.ID_OK)

    def save_failed(self) -> None:
        """Keep all controls and the draft identity for correction or cancellation."""
        self.set_pending(False)
        self.fields["name"].SetFocus()

    def cancel(self, event: wx.CommandEvent) -> None:
        if not self.pending:
            self.EndModal(wx.ID_CANCEL)

    def close(self, event: wx.CloseEvent) -> None:
        if self.pending and event.CanVeto():
            event.Veto()
        elif self.IsModal():
            self.EndModal(wx.ID_CANCEL)
        else:
            event.Skip()

    def key(self, event: wx.KeyEvent) -> None:
        if not (self.pending and event.GetKeyCode() == wx.WXK_ESCAPE):
            event.Skip()
