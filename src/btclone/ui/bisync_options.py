"""Native, labelled Bisync overrides without overriding rclone defaults."""

import wx
from wx.lib.wordwrap import wordwrap

from btclone.domain.bisync import PREFERENCES, BisyncOptions
from btclone.ui.bisync_text import access_check_notice


class BisyncOptionError(ValueError):
    """Keep correction focus on the specific native option input."""

    def __init__(self, message: str, control: wx.Window) -> None:
        super().__init__(message)
        self.control = control


class BisyncOptionsPanel(wx.Panel):
    def __init__(
        self, parent, _, options: BisyncOptions, defaults: BisyncOptions
    ) -> None:
        super().__init__(parent)
        self._ = _
        self.controls = {}
        self.choices = {}
        self.original = options
        self.defaults = defaults
        layout = wx.BoxSizer(wx.VERTICAL)
        notice = wx.StaticText(
            self,
            label=_(
                "Bisync changes both directories. Source is Path1; destination is Path2. Empty options use rclone defaults. Use Initialize / resync separately for the first run or recovery; schedules never initialize automatically."
            ),
        )
        notice.Wrap(self.FromDIP(520))
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, 8)
        for key, caption, values, labels in (
            (
                "conflict_resolve",
                _("Conflict winner"),
                PREFERENCES,
                (
                    _("Keep both versions"),
                    _("Path1"),
                    _("Path2"),
                    _("Newer"),
                    _("Older"),
                    _("Larger"),
                    _("Smaller"),
                ),
            ),
            (
                "conflict_loser",
                _("Conflict loser"),
                ("num", "pathname", "delete"),
                (_("Rename with number"), _("Rename with path name"), _("Delete")),
            ),
            (
                "check_sync",
                _("Final listing check"),
                ("true", "false", "only"),
                (_("Enabled"), _("Disabled"), _("Check only")),
            ),
        ):
            layout.Add(wx.StaticText(self, label=caption), 0, wx.LEFT | wx.TOP, 8)
            field = wx.Choice(self, choices=labels)
            self.choices[key] = values
            field.SetSelection(
                values.index(getattr(options, key) or getattr(defaults, key))
            )
            self.controls[key] = field
            layout.Add(field, 0, wx.EXPAND | wx.ALL, 8)
        for key, caption in (
            (
                "max_delete",
                _(
                    "Maximum deletions on either side (percent, 0 to 100; empty uses rclone default)"
                ),
            ),
            (
                "compare",
                _(
                    "Compare (empty uses rclone default; comma-separated size,modtime,checksum)"
                ),
            ),
            ("conflict_suffix", _("Conflict suffix (empty uses rclone default)")),
            ("check_filename", _("Access-check filename (empty uses rclone default)")),
            (
                "max_lock",
                _("Expire locks after (rclone duration; empty uses rclone default)"),
            ),
        ):
            label = wx.StaticText(self, label=caption)
            label.Wrap(self.FromDIP(520))
            layout.Add(label, 0, wx.LEFT | wx.TOP, 8)
            value = getattr(options, key)
            field = wx.TextCtrl(self, value="" if value is None else str(value))
            self.controls[key] = field
            layout.Add(field, 0, wx.EXPAND | wx.ALL, 8)
        for key, caption in (
            ("check_access", _("Check access using the test file on both sides")),
            (
                "resilient",
                _("Allow later retries after recoverable errors (--resilient)"),
            ),
            ("recover", _("Recover from interrupted listings (--recover)")),
            ("force", _("Bypass the deletion safety check (--force)")),
            ("create_empty_src_dirs", _("Synchronize empty directories")),
            ("remove_empty_dirs", _("Remove all empty directories")),
            ("no_cleanup", _("Retain working files (--no-cleanup)")),
            ("ignore_listing_checksum", _("Ignore checksums in listings")),
            ("no_slow_hash", _("Ignore slow listing checksums")),
            ("slow_hash_sync_only", _("Use slow checksums only while transferring")),
            (
                "download_hash",
                _("Download to compute unavailable hashes (may use substantial data)"),
            ),
        ):
            field = wx.CheckBox(
                self, label=wordwrap(caption, self.FromDIP(500), wx.ClientDC(self))
            )
            field.SetValue(getattr(options, key))
            self.controls[key] = field
            layout.Add(field, 0, wx.ALL, 8)
            if key == "check_access":
                self.access_notice = wx.StaticText(self, label=access_check_notice(_))
                self.access_notice.Wrap(self.FromDIP(520))
                layout.Add(self.access_notice, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(layout)

    def collect(self) -> BisyncOptions:
        values = {}
        for key, field in self.controls.items():
            value = (
                self.choices[key][field.GetSelection()]
                if key in self.choices
                else field.GetValue()
            )
            if (
                key in self.choices
                and not getattr(self.original, key)
                and value == getattr(self.defaults, key)
            ):
                # Display a concrete choice without pinning an inherited default.
                value = ""
            values[key] = (
                (int(value) if value else None) if key == "max_delete" else value
            )
            if key == "compare":
                try:
                    BisyncOptions(compare=value)
                except ValueError:
                    raise BisyncOptionError(
                        self._(
                            "Enter a comma-separated list of size,modtime,checksum, or leave the comparison empty for the rclone default."
                        ),
                        field,
                    ) from None
        return BisyncOptions(**values)


def choose_resync(parent, _) -> str:
    """One-shot preference; rclone's default is used unless explicitly changed."""
    dialog = wx.SingleChoiceDialog(
        parent,
        _(
            "Resync rebuilds the comparison baseline and can restore previously deleted files. Source is Path1; destination is Path2. Choose which version wins when a file exists on both sides. A dry-run and review follow; nothing starts when you cancel."
        ),
        _("Initialize / resync Bisync"),
        [
            _("rclone default"),
            _("Path1"),
            _("Path2"),
            _("Newer"),
            _("Older"),
            _("Larger"),
            _("Smaller"),
        ],
    )
    try:
        dialog.SetSelection(0)
        dialog.FindWindowById(wx.ID_CANCEL).SetDefault()
        return (
            ("default", *PREFERENCES[1:])[dialog.GetSelection()]
            if dialog.ShowModal() == wx.ID_OK
            else ""
        )
    finally:
        dialog.Destroy()
