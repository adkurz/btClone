"""Native labelled transfer profile editor; every option affects the real job."""

from collections.abc import Callable
from dataclasses import replace
from uuid import uuid4

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.bisync import BisyncOptions
from btclone.domain.remotes import Remote
from btclone.domain.transfers import (
    TransferDefaults,
    TransferKind,
    TransferProfile,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.bisync_options import BisyncOptionError, BisyncOptionsPanel
from btclone.ui.dialogs import show_error
from btclone.ui.directory_picker import DirectoryPicker
from btclone.ui.transfer_endpoint import TransferEndpoint, TransferInputError


class TransferForm(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        translation: Translation,
        config_id: str,
        remotes: tuple[Remote, ...],
        profile: TransferProfile | None = None,
        *,
        defaults: TransferDefaults,
        submit: Callable[[TransferProfile], None] | None = None,
        temporary: bool = False,
        duplicate: bool = False,
        picker: DirectoryPicker | None = None,
    ) -> None:
        self._ = _ = translation.gettext
        self.temporary = temporary
        self.duplicate = duplicate
        if temporary:
            title = _("Temporary transfer")
        elif duplicate:
            title = _("Duplicate transfer profile")
        else:
            title = _("Transfer profile")
        super().__init__(
            parent,
            title=title,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.config_id = config_id
        self.profile_id = profile.profile_id if profile else str(uuid4())
        self.profile = profile
        self.submit = submit
        self.pending = False
        self.result = None
        self.fields: dict[str, wx.TextCtrl] = {}
        self.endpoints: dict[str, TransferEndpoint] = {}
        self.SetSize(self.FromDIP((660, 700)))
        self.SetMinSize(self.FromDIP((560, 420)))
        self.body = body = scrolled.ScrolledPanel(self)
        layout = wx.BoxSizer(wx.VERTICAL)
        body.SetSizer(layout)

        def text(
            key: str,
            caption: str,
            value: str = "",
            *,
            multiline: bool = False,
            parent: wx.Window = body,
        ) -> wx.StaticText:
            section = parent.GetSizer()
            label = wx.StaticText(parent, label=caption)
            label.Wrap(self.FromDIP(520))
            section.Add(label, 0, wx.LEFT | wx.TOP, 10)
            control = wx.TextCtrl(
                parent, value=value, style=wx.TE_MULTILINE if multiline else 0
            )
            section.Add(control, 0, wx.EXPAND | wx.ALL, 10)
            self.fields[key] = control
            return label

        if not temporary:
            text("name", _("Profile &name"), profile.name if profile else "")
        layout.Add(wx.StaticText(body, label=_("&Operation")), 0, wx.LEFT | wx.TOP, 10)
        operations = {
            TransferKind.COPY: _("Copy"),
            TransferKind.MOVE: _("Move (remove source files)"),
            TransferKind.SYNC: _("One-way sync (delete destination-only files)"),
        }
        if not temporary:
            operations[TransferKind.BISYNC] = _(
                "Bisync (bidirectional synchronization)"
            )
        self.operations = tuple(operations)
        self.kind = wx.Choice(body, choices=list(operations.values()))
        self.kind.SetSelection(self.operations.index(profile.kind) if profile else 0)
        layout.Add(self.kind, 0, wx.EXPAND | wx.ALL, 10)

        def limit_value(key: str) -> int:
            value = getattr(profile, key) if profile else None
            return value if value is not None else getattr(defaults, key)

        self.initial_limits = {
            key: limit_value(key)
            for key in ("bandwidth", "transfers", "checkers", "max_delete")
        }
        self.inactive_max_delete = self.initial_limits["max_delete"]

        def add_endpoint(
            key: str, parent: wx.Window, captions: tuple[str, str, str]
        ) -> None:
            endpoint = TransferEndpoint(
                parent,
                _,
                remotes,
                getattr(profile, key) if profile else None,
                captions,
                self.update_advanced,
                optional=key in {"backup", "source_backup"},
                picker=picker,
            )
            self.endpoints[key] = endpoint
            self.fields[key] = endpoint.path

        add_endpoint(
            "source",
            body,
            (
                _("&Source location"),
                _("Source &directory"),
                _("Choose source folder..."),
            ),
        )
        add_endpoint(
            "destination",
            body,
            (
                _("Destination &location"),
                _("Destination d&irectory"),
                _("Choose destination folder..."),
            ),
        )
        notice = wx.StaticText(
            body,
            label=_(
                "Directories transfer their contents. Remote directories are relative to the selected remote: /test means test, and / means its root. Manual starts require a preview and confirmation."
            ),
        )
        notice.Wrap(self.FromDIP(520))
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, 10)
        self.deletion_label = text(
            "max_delete",
            _(
                "Maximum destination deletions per sync (-1 is unlimited; 0 blocks deletions)"
            ),
            str(self.inactive_max_delete),
        )
        self.bisync_notice: wx.StaticText | None = None
        if not temporary:
            self.bisync_notice = wx.StaticText(
                body,
                label=_(
                    "Bisync changes both directories. Source is Path1 and destination is Path2. Use Initialize / resync separately for the first run or recovery. Schedules never initialize automatically."
                ),
            )
            self.bisync_notice.Wrap(self.FromDIP(520))
            layout.Add(self.bisync_notice, 0, wx.EXPAND | wx.ALL, 10)
        self.advanced = wx.CheckBox(body, label=_("Show advanc&ed settings"))
        layout.Add(self.advanced, 0, wx.ALL, 10)
        self.advanced_settings = advanced = wx.Panel(body)
        settings = wx.BoxSizer(wx.VERTICAL)
        advanced.SetSizer(settings)
        layout.Add(advanced, 0, wx.EXPAND)
        self.backup_notice = wx.StaticText(advanced)
        settings.Add(self.backup_notice, 0, wx.EXPAND | wx.ALL, 10)
        add_endpoint("backup", advanced, ("", "", ""))
        if not temporary:
            add_endpoint(
                "source_backup",
                advanced,
                (
                    _("Path1 backup location (Bisync)"),
                    _("Path1 backup directory (empty disables version backups)"),
                    _("Choose Path1 backup folder..."),
                ),
            )
        for key, caption, value in (
            (
                "includes",
                _("Include patterns (one per line; empty includes all)"),
                "\n".join(profile.includes) if profile else "",
            ),
            (
                "excludes",
                _("Exclude patterns (one per line, exclusions take precedence)"),
                "\n".join(profile.excludes) if profile else "",
            ),
            (
                "bandwidth",
                _("Bandwidth limit (bytes/second; 0 is unlimited)"),
                str(self.initial_limits["bandwidth"]),
            ),
            (
                "transfers",
                _("Concurrent file transfers (positive integer)"),
                str(self.initial_limits["transfers"]),
            ),
            (
                "checkers",
                _("Concurrent checks (positive integer)"),
                str(self.initial_limits["checkers"]),
            ),
        ):
            text(
                key,
                caption,
                value,
                multiline=key in {"includes", "excludes"},
                parent=self.advanced_settings,
            )
        self.bisync_options: BisyncOptionsPanel | None = None
        if not temporary:
            self.bisync_options = BisyncOptionsPanel(
                self.advanced_settings,
                _,
                profile.bisync if profile else BisyncOptions(),
                defaults.bisync,
            )
            settings.Add(self.bisync_options, 0, wx.EXPAND | wx.ALL, 8)
        self.checksum = wx.CheckBox(
            self.advanced_settings,
            label=_("Compare with &checksums where supported (otherwise size only)"),
        )
        self.checksum.SetValue(profile.checksum if profile else defaults.checksum)
        settings.Add(self.checksum, 0, wx.ALL, 10)
        defaults_notice = wx.StaticText(
            self.advanced_settings,
            label=_("The selected rclone installation supplies the initial settings.")
            if temporary
            else _(
                "New profiles start with defaults read from the selected rclone installation. Saved profiles keep their values."
            ),
        )
        defaults_notice.Wrap(self.FromDIP(520))
        settings.Add(defaults_notice, 0, wx.EXPAND | wx.ALL, 10)
        self.advanced_settings.Hide()
        body.SetupScrolling(scroll_x=False)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(body, 1, wx.EXPAND)
        caption = _("Save status")
        self.save_status_label = wx.StaticText(self, label=caption)
        outer.Add(self.save_status_label, 0, wx.LEFT | wx.TOP, 10)
        self.save_status = wx.TextCtrl(
            self,
            value=_("Ready"),
            style=wx.TE_READONLY | wx.TE_MULTILINE,
            size=self.FromDIP((-1, 52)),
        )
        self.save_status.SetName(caption)
        outer.Add(self.save_status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        self.save_status_label.Hide()
        self.save_status.Hide()
        if temporary:
            self.defer = wx.CheckBox(
                self, label=_("Save in the queue for later review")
            )
            outer.Add(self.defer, 0, wx.LEFT | wx.TOP, 10)
        outer.Add(
            self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALIGN_RIGHT | wx.ALL, 10
        )
        self.SetSizer(outer)
        self.Bind(wx.EVT_BUTTON, self.save, id=wx.ID_OK)
        self.Bind(wx.EVT_BUTTON, self.cancel, id=wx.ID_CANCEL)
        self.Bind(wx.EVT_CLOSE, self.close)
        self.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.kind.Bind(wx.EVT_CHOICE, self.update_kind)
        self.advanced.Bind(wx.EVT_CHECKBOX, self.update_advanced)
        self.update_kind()
        self.CentreOnParent()
        self.fields.get("name", self.kind).SetFocus()
        if duplicate:
            self.fields["name"].SelectAll()

    def operation(self) -> TransferKind:
        return self.operations[self.kind.GetSelection()]

    def update_kind(self, event: wx.CommandEvent | None = None) -> None:
        _ = self._
        bisync = self.operation() == TransferKind.BISYNC
        sync = self.operation() == TransferKind.SYNC
        if self.bisync_notice is not None:
            self.bisync_notice.Show(bisync)
        if self.bisync_options is not None:
            self.bisync_options.Show(bisync)
            self.endpoints["source_backup"].show(bisync)
        self.deletion_label.Show(sync)
        self.fields["max_delete"].Show(sync)
        backup = self.endpoints["backup"]
        backup.label.SetLabel(
            _("Path2 &backup location (Bisync)")
            if bisync
            else _("Destination &backup location")
        )
        backup.path_label.SetLabel(
            _("Path2 backup director&y (empty disables version backups)")
            if bisync
            else _("Backup director&y (empty disables version backups)")
        )
        backup.path_label.Wrap(self.FromDIP(520))
        backup.button.SetLabel(
            _("Choose Path2 backup folder...")
            if bisync
            else _("Choose backup folder...")
        )
        self.backup_notice.SetLabel(
            _("Use separate directories for Path1 and Path2 version backups.")
            if bisync
            else _("Use a separate backup directory on the destination filesystem.")
        )
        self.backup_notice.Wrap(self.FromDIP(520))
        self.update_advanced()

    def update_advanced(self, event: wx.CommandEvent | None = None) -> None:
        self.advanced_settings.Show(self.advanced.GetValue())
        self.advanced_settings.InvalidateBestSize()
        self.body.Layout()
        self.advanced_settings.Layout()
        self.body.FitInside()

    def collect(self) -> TransferProfile:
        def limit(key: str, minimum: int) -> int:
            control = self.fields[key]
            try:
                value = int(control.GetValue())
            except ValueError:
                value = None
            if value is not None and minimum <= value <= 2**63 - 1:
                return value
            raise TransferInputError(
                self._("Enter a whole number within the range shown in the label."),
                control,
            )

        source = self.endpoints["source"].collect()
        destination = self.endpoints["destination"].collect()
        kind = self.operation()
        backup = (
            self.endpoints["backup"].collect()
            if self.fields["backup"].GetValue()
            else None
        )
        if (
            backup
            and kind != TransferKind.BISYNC
            and backup.remote_id != destination.remote_id
        ):
            raise TransferInputError(
                self._("The backup must use the same location as the destination."),
                self.endpoints["backup"].location,
            )

        source_backup = (
            self.endpoints["source_backup"].collect()
            if kind == TransferKind.BISYNC and self.fields["source_backup"].GetValue()
            else None
        )
        bisync = BisyncOptions()
        if kind == TransferKind.BISYNC and self.bisync_options is not None:
            try:
                bisync = self.bisync_options.collect()
            except BisyncOptionError as exc:
                raise TransferInputError(str(exc), exc.control) from None
            except ValueError:
                raise TransferInputError(
                    self._(
                        "Review the Bisync options. The deletion percentage must be between 0 and 100, or empty for the rclone default."
                    ),
                    self.bisync_options.controls["max_delete"],
                ) from None

        result = TransferProfile(
            self.profile_id,
            self.config_id,
            self._("Temporary transfer")
            if self.temporary
            else self.fields["name"].GetValue(),
            source,
            destination,
            kind,
            tuple(self.fields["includes"].GetValue().splitlines()),
            tuple(self.fields["excludes"].GetValue().splitlines()),
            limit("bandwidth", 0),
            limit("transfers", 1),
            limit("checkers", 1),
            limit("max_delete", -1)
            if kind == TransferKind.SYNC
            else self.inactive_max_delete,
            self.checksum.GetValue(),
            backup,
            bisync,
            source_backup,
        )
        original = self.profile
        if self.duplicate and original is not None:
            # Editing another field must not pin a displayed rclone default.
            inherited = {
                key: None
                for key, initial in self.initial_limits.items()
                if getattr(original, key) is None and getattr(result, key) == initial
            }
            return replace(result, **inherited)
        # A rename alone must retain inherited limits even though the controls
        # show concrete rclone defaults for them.
        if (
            original is not None
            and result.name != original.name
            and result == replace(original, name=result.name, **self.initial_limits)
        ):
            return replace(original, name=result.name)
        return result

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
                    "Review the directories, filters and numeric limits. Source and destination must differ."
                )
                if self.temporary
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
                else self.fields.get("name", self.fields["source"])
            )
            if self.advanced_settings.IsDescendant(control):
                self.advanced.SetValue(True)
                self.update_advanced()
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
        self.save_status.ChangeValue(
            self._(
                "Saving transfer profile. Please wait; this dialog will close after the profile is saved."
            )
            if pending
            else self._("Ready")
        )
        self.save_status_label.Show(pending)
        self.save_status.Show(pending)
        self.Layout()
        if pending:
            # Move focus out of the controls being disabled, to reviewable text
            # rather than the otherwise unhelpful ScrolledPanel container.
            self.save_status.SetFocus()
        if self.bisync_options is not None:
            self.bisync_options.Enable(not pending)
        for control in (
            *self.fields.values(),
            *(endpoint.location for endpoint in self.endpoints.values()),
            *(endpoint.button for endpoint in self.endpoints.values()),
            self.kind,
            self.advanced,
            self.checksum,
            self.FindWindowById(wx.ID_OK, self),
            self.FindWindowById(wx.ID_CANCEL, self),
        ):
            control.Enable(not pending)

    def saved(self, result: TransferProfile) -> None:
        """Close only after validation and durable storage have succeeded."""
        self.result = result
        self.pending = False
        # The dialog is about to be destroyed. Re-enabling every native input
        # here adds unnecessary focus/layout work before the terminal result.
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
