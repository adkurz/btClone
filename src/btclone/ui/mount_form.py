"""Native labelled mount profile editor; every setting changes launch options."""

from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import (
    PRESETS,
    CacheMode,
    MountMode,
    MountProfile,
    VfsSettings,
)
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.ui.dialogs import show_error
from btclone.ui.mount_drive_choice import MountDriveChoice


class MountForm(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        translation: Translation,
        remotes: tuple[Remote, ...],
        profile: MountProfile | None = None,
        selected: Remote | None = None,
    ) -> None:
        _ = translation.gettext
        super().__init__(
            parent,
            title=_("Mount profile"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._, self.remotes, self.profile = _, remotes, profile
        self.result: MountProfile | None = None
        self.SetSize(self.FromDIP((620, 680)))
        self.SetMinSize(self.FromDIP((560, 420)))
        self.body = body = scrolled.ScrolledPanel(self)
        layout = wx.BoxSizer(wx.VERTICAL)
        self.fields: dict[str, wx.TextCtrl] = {}

        def text(
            key: str, caption: str, value: str, *, parent: wx.Window = body
        ) -> None:
            section = parent.GetSizer() if parent is not body else layout
            section.Add(
                wx.StaticText(parent, label=caption), 0, wx.TOP | wx.LEFT | wx.RIGHT, 10
            )
            control = wx.TextCtrl(parent, value=value)
            section.Add(control, 0, wx.EXPAND | wx.ALL, 10)
            self.fields[key] = control

        text(
            "name",
            _("Profile &name"),
            profile.name if profile else (selected.name if selected else ""),
        )
        layout.Add(wx.StaticText(body, label=_("&Remote")), 0, wx.ALL, 10)
        self.remote = wx.Choice(body, choices=[r.name for r in remotes])
        binding = (
            (profile.config_id, profile.remote_id)
            if profile
            else ((selected.config_id, selected.remote_id) if selected else None)
        )
        index = next(
            (i for i, r in enumerate(remotes) if (r.config_id, r.remote_id) == binding),
            wx.NOT_FOUND,
        )
        if index == wx.NOT_FOUND:
            index = self.remote.Append(_("(Remote unavailable)")) if profile else 0
        self.remote.SetSelection(index)
        layout.Add(self.remote, 0, wx.EXPAND | wx.ALL, 10)
        text(
            "subpath",
            _("Remote &directory (empty for root)"),
            profile.subpath if profile else "",
        )
        layout.Add(wx.StaticText(body, label=_("Mount &target type")), 0, wx.ALL, 10)
        self.target_type = wx.Choice(
            body,
            choices=[
                _("Automatic drive letter"),
                _("Drive letter"),
                _("Folder (must not exist)"),
            ],
        )
        self.target_type.SetSelection(
            0
            if not profile or profile.target == "auto"
            else 1
            if len(profile.target) == 2
            else 2
        )
        layout.Add(self.target_type, 0, wx.EXPAND | wx.ALL, 10)
        self.target_label = wx.StaticText(body, label=_("Target &path"))
        layout.Add(self.target_label, 0, wx.TOP | wx.LEFT | wx.RIGHT, 10)
        target = wx.TextCtrl(
            body,
            value=profile.target
            if profile and len(profile.target) > 2 and profile.target != "auto"
            else "",
        )
        self.fields["target"] = target
        layout.Add(target, 0, wx.EXPAND | wx.ALL, 10)
        self.drive = MountDriveChoice(
            body,
            translation,
            profile.target if profile and len(profile.target) == 2 else "",
        )
        layout.Add(self.drive, 0, wx.EXPAND | wx.ALL, 10)
        self.browse_button = wx.Button(body, label=_("Choose parent &folder..."))
        layout.Add(self.browse_button, 0, wx.ALL, 10)
        self.browse_button.Bind(wx.EVT_BUTTON, self.browse)
        layout.Add(wx.StaticText(body, label=_("Mount &mode")), 0, wx.ALL, 10)
        self.mode = wx.Choice(body, choices=[_("Fixed disk"), _("Network drive")])
        self.mode.SetSelection(list(MountMode).index(profile.mode) if profile else 0)
        layout.Add(self.mode, 0, wx.EXPAND | wx.ALL, 10)
        layout.Add(wx.StaticText(body, label=_("VFS pre&set")), 0, wx.ALL, 10)
        self.preset = wx.Choice(
            body,
            choices=[
                _("Conservative"),
                _("General purpose"),
                _("Read-only"),
                _("Custom"),
            ],
        )
        layout.Add(self.preset, 0, wx.EXPAND | wx.ALL, 10)
        self.advanced = wx.CheckBox(body, label=_("Show advanc&ed settings"))
        layout.Add(self.advanced, 0, wx.ALL, 10)
        self.advanced_settings = advanced = wx.Panel(body)
        settings = wx.BoxSizer(wx.VERTICAL)
        advanced.SetSizer(settings)
        layout.Add(advanced, 0, wx.EXPAND)
        settings.Add(wx.StaticText(advanced, label=_("VFS cac&he mode")), 0, wx.ALL, 10)
        cache_labels = {
            CacheMode.OFF: _("Off"),
            CacheMode.MINIMAL: _("Minimal"),
            CacheMode.WRITES: _("Writes only"),
            CacheMode.FULL: _("Full"),
        }
        self.cache_mode = wx.Choice(
            advanced, choices=[cache_labels[m] for m in CacheMode]
        )
        settings.Add(self.cache_mode, 0, wx.EXPAND | wx.ALL, 10)
        self.read_only = wx.CheckBox(advanced, label=_("Read-onl&y filesystem"))
        settings.Add(self.read_only, 0, wx.ALL, 10)
        text(
            "cache_root",
            _("Private cache d&irectory (empty for application default)"),
            profile.cache_root if profile else "",
            parent=advanced,
        )
        for key, caption in (
            ("max_size_mib", _("Cache maximum size (MiB)")),
            ("max_age_s", _("Cache maximum age (seconds)")),
            ("min_free_mib", _("Minimum free disk space (MiB)")),
            ("cache_poll_s", _("Cache cleanup interval (seconds)")),
            ("write_back_s", _("Write-back delay (seconds)")),
            ("dir_cache_s", _("Directory cache duration (seconds)")),
            ("poll_s", _("Remote polling interval (seconds; 0 disables)")),
            ("buffer_mib", _("Buffer per open file (MiB; maximum 1024)")),
            ("read_ahead_mib", _("Read ahead (MiB; full cache only)")),
        ):
            text(key, caption, "", parent=advanced)
        self.automount = wx.CheckBox(
            advanced, label=_("Mount &automatically when btClone starts with Windows")
        )
        self.automount.SetValue(profile.automount if profile else False)
        settings.Add(self.automount, 0, wx.ALL, 10)
        settings.Add(
            wx.StaticText(
                advanced,
                label=_(
                    "Enable automatic startup in btClone Setup as well. Only selected profiles for this configuration start. Review interrupted mounts separately."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            10,
        )
        self.automatic_recovery = wx.CheckBox(advanced, label=_("Automatic reco&very"))
        self.automatic_recovery.SetValue(
            profile.automatic_recovery if profile else False
        )
        settings.Add(self.automatic_recovery, 0, wx.ALL, 10)
        settings.Add(
            wx.StaticText(
                advanced,
                label=_(
                    "Save automatic recovery for this profile. Each regular mount or confirmed resume allows up to five recovery attempts with increasing delays. Retained writes may overwrite newer cloud changes. After an application restart, interrupted mounts still require review; this setting does not mount profiles at startup."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            10,
        )
        self.apply_vfs(profile.vfs if profile else PRESETS["general"])
        self.preset.Bind(wx.EVT_CHOICE, self.choose_preset)
        for key in asdict(VfsSettings()):
            if key in self.fields:
                self.fields[key].Bind(
                    wx.EVT_TEXT, lambda event: self.preset.SetSelection(3)
                )
        self.cache_mode.Bind(wx.EVT_CHOICE, lambda event: self.preset.SetSelection(3))
        self.read_only.Bind(wx.EVT_CHECKBOX, lambda event: self.preset.SetSelection(3))
        self.target_type.Bind(wx.EVT_CHOICE, self.target_changed)
        layout.Add(
            wx.StaticText(
                body,
                label=_(
                    "Mounts run in your current unelevated Windows session. Cache limits are soft limits; open or pending files may exceed them. Close applications before unmounting. VFS caching is not offline synchronization."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            10,
        )
        body.SetSizer(layout)
        for child in (*body.GetChildren(), *advanced.GetChildren()):
            if isinstance(child, wx.StaticText):
                child.Wrap(self.FromDIP(520))
        advanced.Hide()
        body.SetupScrolling(scroll_x=False)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(body, 1, wx.EXPAND)
        outer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 12)
        self.SetSizer(outer)
        self.target_changed()
        self.advanced.Bind(wx.EVT_CHECKBOX, self.update_advanced)
        self.Bind(wx.EVT_BUTTON, self.save, id=wx.ID_OK)
        self.fields["name"].SetFocus()

    def update_advanced(self, event: wx.CommandEvent | None = None) -> None:
        self.advanced_settings.Show(self.advanced.GetValue())
        self.body.Layout()
        self.body.FitInside()

    def target_changed(self, event: wx.Event | None = None) -> None:
        kind = self.target_type.GetSelection()
        self.target_label.Show(kind == 2)
        self.fields["target"].Show(kind == 2)
        self.browse_button.Show(kind == 2)
        self.drive.Show(kind == 1)
        if kind == 1:
            self.drive.refresh()
        if kind == 2:
            self.mode.SetSelection(0)
        self.mode.Enable(kind != 2)
        self.fields["target"].GetParent().Layout()
        self.fields["target"].GetParent().FitInside()

    def browse(self, event: wx.Event) -> None:
        dialog = wx.DirDialog(
            self,
            self._(
                "Choose the existing parent; append a new folder name in Target path."
            ),
        )
        try:
            if dialog.ShowModal() == wx.ID_OK:
                self.target_type.SetSelection(2)
                self.target_changed()
                self.fields["target"].ChangeValue(
                    dialog.GetPath().rstrip("\\") + "\\btClone-mount"
                )
                self.fields["target"].SetFocus()
        finally:
            dialog.Destroy()

    def apply_vfs(self, settings: VfsSettings) -> None:
        """Fill every VFS control without emitting user-edit text events.

        Persisted values are authoritative, including for profiles saved before
        preset recognition existed. Derive the label from the complete settings
        rather than storing a second, potentially contradictory preset identity.
        """
        self.cache_mode.SetSelection(list(CacheMode).index(settings.cache_mode))
        self.read_only.SetValue(settings.read_only)
        for key, value in asdict(settings).items():
            if key in self.fields:
                self.fields[key].ChangeValue(str(value))
        self.preset.SetSelection(
            next(
                (i for i, preset in enumerate(PRESETS.values()) if preset == settings),
                len(PRESETS),
            )
        )

    def choose_preset(self, event: wx.Event) -> None:
        index = self.preset.GetSelection()
        if 0 <= index < len(PRESETS):
            self.apply_vfs(tuple(PRESETS.values())[index])
        elif index == len(PRESETS):
            self.advanced.SetValue(True)
            self.update_advanced()

    def input_error(self, message: str, control: wx.Window) -> None:
        show_error(
            self,
            self._("Invalid mount profile"),
            message,
            self._("Safe diagnostic code: %(code)s")
            % {"code": Issue.MOUNT_INPUT.value},
            self._("Details"),
        )
        if control.GetParent() == self.advanced_settings:
            self.advanced.SetValue(True)
            self.update_advanced()
        control.SetFocus()

    def save(self, event: wx.Event) -> None:
        remote_index = self.remote.GetSelection()
        if not 0 <= remote_index < len(self.remotes):
            show_error(
                self,
                self._("Invalid mount profile"),
                self._("The saved remote is unavailable. Choose an available remote."),
                self._("Safe diagnostic code: %(code)s")
                % {"code": Issue.REMOTE_STALE.value},
                self._("Details"),
            )
            self.remote.SetFocus()
            return
        kind = self.target_type.GetSelection()
        if kind == 1:
            try:
                self.drive.value()
            except ValueError:
                wx.MessageBox(
                    self._(
                        "Select a free drive letter. Wait for the check to finish or refresh the list."
                    ),
                    self._("Invalid mount profile"),
                    wx.OK | wx.ICON_ERROR,
                    self,
                )
                return
        values: dict[str, int] = {}
        for key in asdict(VfsSettings()):
            if key not in self.fields:
                continue
            control = self.fields[key]
            try:
                values[key] = int(control.GetValue())
            except ValueError:
                self.input_error(
                    self._("Enter a whole number for this setting."), control
                )
                return
        try:
            settings = VfsSettings(
                cache_mode=list(CacheMode)[self.cache_mode.GetSelection()],
                read_only=self.read_only.GetValue(),
                **values,
            )
        except OperationError:
            self.input_error(
                self._("Review the numeric VFS settings and cache mode."),
                self.cache_mode,
            )
            return
        cache_root = self.fields["cache_root"].GetValue()
        if cache_root and not Path(cache_root).is_absolute():
            self.input_error(
                self._("Enter an absolute cache directory or leave it empty."),
                self.fields["cache_root"],
            )
            return
        try:
            remote = self.remotes[remote_index]
            target = "auto" if kind == 0 else self.fields["target"].GetValue().strip()
            if kind == 1:
                target = self.drive.value()
            self.result = MountProfile(
                self.profile.profile_id if self.profile else str(uuid4()),
                remote.config_id,
                remote.remote_id,
                self.fields["name"].GetValue(),
                self.fields["subpath"].GetValue(),
                target,
                list(MountMode)[self.mode.GetSelection()],
                cache_root,
                settings,
                automatic_recovery=self.automatic_recovery.GetValue(),
                automount=self.automount.GetValue(),
            )
        except ValueError, IndexError, OperationError:
            wx.MessageBox(
                self._(
                    "Review the profile name and mount target. Folder targets require fixed disk mode."
                ),
                self._("Invalid mount profile"),
                wx.OK | wx.ICON_ERROR,
                self,
            )
            return
        self.EndModal(wx.ID_OK)
