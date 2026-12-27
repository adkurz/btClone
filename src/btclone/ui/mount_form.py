"""Native labelled mount profile editor; every setting changes launch options."""

from collections.abc import Callable
from dataclasses import asdict
from ntpath import isreserved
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
    VfsDefaults,
    VfsSettings,
)
from btclone.domain.remotes import Remote
from btclone.infrastructure.localization import Translation
from btclone.infrastructure.mount_targets import volume_label
from btclone.ui.dialogs import show_error
from btclone.ui.directory_picker import DirectoryPicker
from btclone.ui.mount_drive_choice import MountDriveChoice
from btclone.ui.profile_copies import unused_folder


class MountForm(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        translation: Translation,
        remotes: tuple[Remote, ...],
        profile: MountProfile | None = None,
        selected: Remote | None = None,
        *,
        default_parent: str = "",
        folder_blocked: bool | None = False,
        vfs_defaults: VfsDefaults | None = None,
        picker: DirectoryPicker | None = None,
        copy_targets: tuple[str, ...] = (),
        submit: Callable[[MountProfile], None] | None = None,
    ) -> None:
        _ = translation.gettext
        super().__init__(
            parent,
            title=_("Duplicate mount profile") if copy_targets else _("Mount profile"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._, self.remotes, self.profile = _, remotes, profile
        self.copy_targets = copy_targets
        self.profile_id = profile.profile_id if profile else str(uuid4())
        self.submit = submit
        self.pending = False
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
        if picker:
            title = _("Choose remote folder...")
            self.remote_browse = wx.Button(body, label=title)
            layout.Add(self.remote_browse, 0, wx.LEFT | wx.BOTTOM, 10)

            def availability(event: wx.Event | None = None) -> None:
                self.remote_browse.Enable(
                    0 <= self.remote.GetSelection() < len(remotes)
                )
                if event:
                    event.Skip()

            def browse_remote(event: wx.Event) -> None:
                if self.remote_browse.IsEnabled():
                    picker.choose(
                        self.fields["subpath"],
                        remotes[self.remote.GetSelection()],
                        title,
                    )

            self.remote.Bind(wx.EVT_CHOICE, availability)
            self.remote_browse.Bind(wx.EVT_BUTTON, browse_remote)
            availability()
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
        self.folder_policy_notice: wx.Panel | None = None
        if folder_blocked is not False:
            message = (
                _(
                    "Windows RedirectionGuard blocks folder mounts in this session. Choose Automatic drive letter or a free drive letter."
                )
                if folder_blocked
                else _(
                    "Windows folder mount support could not be checked. It will be checked again when mounting."
                )
            )
            notice = self.folder_policy_notice = wx.Panel(body)
            notice_layout = wx.BoxSizer(wx.VERTICAL)
            caption = _("Folder mount status")
            notice_layout.Add(wx.StaticText(notice, label=caption), 0, wx.BOTTOM, 6)
            notice_layout.Add(
                wx.TextCtrl(
                    notice,
                    value=message,
                    style=wx.TE_MULTILINE | wx.TE_READONLY,
                    size=self.FromDIP((-1, 68)),
                    name=caption,
                ),
                0,
                wx.EXPAND,
            )
            notice.SetSizer(notice_layout)
            layout.Add(notice, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.drive = MountDriveChoice(
            body,
            translation,
            profile.target
            if profile and len(profile.target) == 2 and not copy_targets
            else "",
            assigned=copy_targets,
        )
        layout.Add(self.drive, 0, wx.EXPAND | wx.ALL, 10)
        saved_folder = (
            Path(profile.target)
            if profile and self.target_type.GetSelection() == 2
            else None
        )
        self.suggest_folder_name = saved_folder is None or bool(copy_targets)
        self.folder_target = folder = wx.Panel(body)
        folder_layout = wx.BoxSizer(wx.VERTICAL)
        folder.SetSizer(folder_layout)
        layout.Add(folder, 0, wx.EXPAND)
        text(
            "parent_folder",
            _("&Parent folder"),
            str(saved_folder.parent)
            if saved_folder
            else default_parent
            if profile is None
            else "",
            parent=folder,
        )
        self.browse_button = wx.Button(folder, label=_("Choose parent &folder..."))
        folder_layout.Add(self.browse_button, 0, wx.ALL, 10)
        self.browse_button.Bind(wx.EVT_BUTTON, self.browse)
        text(
            "folder_name",
            _("New f&older name"),
            saved_folder.name if saved_folder else "",
            parent=folder,
        )
        self.update_folder_name()
        self.fields["name"].Bind(wx.EVT_TEXT, self.update_folder_name)
        if copy_targets:
            self.fields["parent_folder"].Bind(wx.EVT_TEXT, self.update_folder_name)
        self.fields["folder_name"].Bind(wx.EVT_TEXT, self.folder_name_edited)
        layout.Add(wx.StaticText(body, label=_("Mount &mode")), 0, wx.ALL, 10)
        self.mode = wx.Choice(body, choices=[_("Fixed disk"), _("Network drive")])
        self.mode.SetSelection(list(MountMode).index(profile.mode) if profile else 0)
        layout.Add(self.mode, 0, wx.EXPAND | wx.ALL, 10)
        cache_labels = {
            CacheMode.OFF: _("Off"),
            CacheMode.MINIMAL: _("Minimal"),
            CacheMode.WRITES: _("Writes only"),
            CacheMode.FULL: _("Full"),
        }
        default_cache_label = (
            cache_labels[vfs_defaults.cache_mode] if vfs_defaults else _("Unknown")
        )
        layout.Add(wx.StaticText(body, label=_("VFS pre&set")), 0, wx.ALL, 10)
        self.preset = wx.Choice(
            body,
            choices=[
                _("General purpose"),
                _("Conservative"),
                _("Read-only"),
                _("Custom"),
                _("No cache (not recommended)")
                if vfs_defaults and vfs_defaults.cache_mode == CacheMode.OFF
                else _("rclone defaults (VFS cache mode: %(mode)s)")
                % {"mode": default_cache_label},
            ],
        )
        layout.Add(self.preset, 0, wx.EXPAND | wx.ALL, 10)
        self.automount = wx.CheckBox(
            body, label=_("Mount &automatically when btClone starts with Windows")
        )
        self.automount.SetValue(profile.automount if profile else False)
        layout.Add(self.automount, 0, wx.ALL, 10)
        layout.Add(
            wx.StaticText(
                body,
                label=_(
                    "Enable automatic startup in btClone Setup as well. Only selected profiles for this configuration start."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            10,
        )
        self.automatic_recovery = wx.CheckBox(body, label=_("Automatic reco&very"))
        self.automatic_recovery.SetValue(
            profile.automatic_recovery if profile else False
        )
        layout.Add(self.automatic_recovery, 0, wx.ALL, 10)
        layout.Add(
            wx.StaticText(
                body,
                label=_(
                    "Save automatic recovery for this profile. Each mount allows up to five recovery attempts with increasing delays. Rclone can resume pending uploads from the cache. Use the login setting for startup mounts."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            10,
        )
        self.advanced = wx.CheckBox(body, label=_("Show advanc&ed settings"))
        layout.Add(self.advanced, 0, wx.ALL, 10)
        self.advanced_settings = advanced = wx.Panel(body)
        settings = wx.BoxSizer(wx.VERTICAL)
        advanced.SetSizer(settings)
        layout.Add(advanced, 0, wx.EXPAND)
        settings.Add(wx.StaticText(advanced, label=_("VFS cac&he mode")), 0, wx.ALL, 10)
        self.cache_mode = wx.Choice(
            advanced,
            choices=[
                *cache_labels.values(),
                _("rclone default (%(value)s)") % {"value": default_cache_label},
            ],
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
        settings.Add(
            wx.StaticText(
                advanced,
                label=_("Clear a numeric field to restore its rclone default."),
            ),
            0,
            wx.ALL,
            10,
        )
        self.default_values: dict[str, str] = {}
        self.inherited_fields: set[str] = set()
        numeric_defaults = vfs_defaults.numeric if vfs_defaults else {}
        for key, caption in (
            ("max_size_mib", _("Cache maximum size (MiB, -1 means unlimited)")),
            ("max_age_s", _("Cache maximum age (seconds)")),
            ("min_free_mib", _("Minimum free disk space (MiB, -1 means no reserve)")),
            ("cache_poll_s", _("Cache cleanup interval (seconds)")),
            ("write_back_s", _("Write-back delay (seconds)")),
            ("dir_cache_s", _("Directory cache duration (seconds)")),
            ("poll_s", _("Remote polling interval (seconds; 0 disables)")),
            ("buffer_mib", _("Buffer per open file (MiB)")),
            ("read_ahead_mib", _("Read ahead (MiB)")),
        ):
            text(key, caption, "", parent=advanced)
            default = numeric_defaults.get(key)
            self.default_values[key] = "" if default is None else str(default)
            self.fields[key].Bind(
                wx.EVT_TEXT, lambda event, key=key: self.vfs_edited(event, key)
            )
            self.fields[key].Bind(
                wx.EVT_KILL_FOCUS,
                lambda event, key=key: self.restore_default(event, key),
            )
        self.apply_vfs(profile.vfs if profile else PRESETS["general"])
        self.preset.Bind(wx.EVT_CHOICE, self.choose_preset)
        self.cache_mode.Bind(wx.EVT_CHOICE, self.vfs_edited)
        self.read_only.Bind(wx.EVT_CHECKBOX, self.vfs_edited)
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
        self.save_status_label = wx.StaticText(self, label=_("Save status"))
        outer.Add(self.save_status_label, 0, wx.LEFT | wx.TOP, 10)
        self.save_status = wx.TextCtrl(
            self,
            value=_(
                "Saving mount profile. This dialog will close when the profile is saved."
            ),
            style=wx.TE_READONLY | wx.TE_MULTILINE,
            size=self.FromDIP((-1, 52)),
        )
        outer.Add(self.save_status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        self.save_status_label.Hide()
        self.save_status.Hide()
        outer.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 12)
        self.SetSizer(outer)
        self.target_changed()
        self.advanced.Bind(wx.EVT_CHECKBOX, self.update_advanced)
        self.Bind(wx.EVT_BUTTON, self.save, id=wx.ID_OK)
        self.Bind(wx.EVT_BUTTON, self.cancel, id=wx.ID_CANCEL)
        self.Bind(wx.EVT_CLOSE, self.close)
        self.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.fields["name"].SetFocus()
        if copy_targets:
            self.fields["name"].SelectAll()

    def update_advanced(self, event: wx.CommandEvent | None = None) -> None:
        self.advanced_settings.Show(self.advanced.GetValue())
        self.body.Layout()
        self.body.FitInside()

    def target_changed(self, event: wx.Event | None = None) -> None:
        kind = self.target_type.GetSelection()
        if self.folder_policy_notice is not None:
            self.folder_policy_notice.Show(kind == 2)
        self.folder_target.Show(kind == 2)
        self.drive.Show(kind == 1)
        if kind == 1:
            self.drive.refresh()
        if kind == 2:
            self.mode.SetSelection(0)
        self.mode.Enable(kind != 2)
        self.body.Layout()
        self.body.FitInside()

    def update_folder_name(self, event: wx.CommandEvent | None = None) -> None:
        if self.suggest_folder_name:
            label = volume_label(self.fields["name"].GetValue(), network=False)
            if isreserved(label):
                label = volume_label("_" + label, network=False)
            if self.copy_targets:
                label = unused_folder(
                    self.fields["parent_folder"].GetValue().strip(),
                    label,
                    self.copy_targets,
                )
            self.fields["folder_name"].ChangeValue(label)

    def folder_name_edited(self, event: wx.CommandEvent) -> None:
        self.suggest_folder_name = False

    def browse(self, event: wx.Event) -> None:
        parent = self.fields["parent_folder"]
        dialog = wx.DirDialog(
            self,
            self._("Choose the existing parent folder"),
            defaultPath=parent.GetValue(),
            style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
        )
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            parent.SetValue(dialog.GetPath())
        finally:
            dialog.Destroy()
        self.fields["folder_name"].SetFocus()

    def folder_path(self) -> str | None:
        """Validate the editable components before composing a mount target."""
        parent_control = self.fields["parent_folder"]
        parent = Path(parent_control.GetValue().strip())
        if not parent.is_absolute():
            self.input_error(
                self._("Enter an absolute parent folder path."), parent_control
            )
            return None
        name_control = self.fields["folder_name"]
        name = name_control.GetValue()
        if (
            name in {"", ".", ".."}
            or any(c in name for c in "\\/:")
            or isreserved(name)
        ):
            self.input_error(
                self._("Enter a valid name for the new folder."), name_control
            )
            return None
        target = str(parent / name)
        if self.profile and target == str(Path(self.profile.target)):
            return self.profile.target
        return target

    def apply_vfs(self, settings: VfsSettings) -> None:
        """Fill every VFS control without emitting user-edit text events.

        Persisted values are authoritative, including for profiles saved before
        preset recognition existed. Derive the label from the complete settings
        rather than storing a second, potentially contradictory preset identity.
        """
        self.cache_mode.SetSelection([*CacheMode, None].index(settings.cache_mode))
        self.read_only.SetValue(settings.read_only)
        self.inherited_fields.clear()
        for key, value in asdict(settings).items():
            if key not in self.default_values:
                continue
            if value is None:
                self.show_default(key)
            else:
                self.fields[key].ChangeValue(str(value))
        self.preset.SetSelection(
            next(
                (i for i, preset in enumerate(PRESETS.values()) if preset == settings),
                len(PRESETS) + 1 if settings == VfsSettings() else len(PRESETS),
            )
        )

    def choose_preset(self, event: wx.Event) -> None:
        index = self.preset.GetSelection()
        if 0 <= index < len(PRESETS):
            self.apply_vfs(tuple(PRESETS.values())[index])
        elif index == len(PRESETS):
            self.advanced.SetValue(True)
            self.update_advanced()
        elif index == len(PRESETS) + 1:
            self.apply_vfs(VfsSettings())

    def vfs_edited(self, event: wx.CommandEvent, key: str | None = None) -> None:
        if key is not None:
            self.inherited_fields.discard(key)
        self.preset.SetSelection(len(PRESETS))

    def show_default(self, key: str) -> None:
        self.inherited_fields.add(key)
        self.fields[key].ChangeValue(self.default_values[key])

    def restore_default(self, event: wx.FocusEvent, key: str) -> None:
        if not self.fields[key].GetValue().strip():
            self.show_default(key)
        event.Skip()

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
        if self.pending:
            return
        result = self.collect()
        if result is None:
            return
        if self.submit is None:
            self.saved(result)
        else:
            self.set_pending(True)
            self.submit(result)

    def collect(self) -> MountProfile | None:
        """Validate the draft without publishing a successful dialog result."""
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
            return None
        kind = self.target_type.GetSelection()
        target = "auto"
        if kind == 1:
            try:
                target = self.drive.value()
            except ValueError:
                wx.MessageBox(
                    self._(
                        "Select a free drive letter. Wait for the check to finish or refresh the list."
                    ),
                    self._("Invalid mount profile"),
                    wx.OK | wx.ICON_ERROR,
                    self,
                )
                return None
        if kind == 2:
            folder_path = self.folder_path()
            if folder_path is None:
                return None
            target = folder_path
        values: dict[str, int] = {}
        for key in self.default_values:
            control = self.fields[key]
            try:
                value = control.GetValue().strip()
                if value and key not in self.inherited_fields:
                    values[key] = int(value)
            except ValueError:
                self.input_error(
                    self._("Enter a whole number for this setting."), control
                )
                return None
        try:
            settings = VfsSettings(
                cache_mode=[*CacheMode, None][self.cache_mode.GetSelection()],
                read_only=self.read_only.GetValue(),
                **values,
            )
        except OperationError:
            self.input_error(
                self._("Review the numeric VFS settings and cache mode."),
                self.cache_mode,
            )
            return None
        cache_root = self.fields["cache_root"].GetValue()
        if cache_root and not Path(cache_root).is_absolute():
            self.input_error(
                self._("Enter an absolute cache directory or leave it empty."),
                self.fields["cache_root"],
            )
            return None
        try:
            remote = self.remotes[remote_index]
            return MountProfile(
                self.profile_id,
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
            return None

    def set_pending(self, pending: bool) -> None:
        """Keep target-specific control states intact by disabling their parent."""
        self.pending = pending
        self.save_status_label.Show(pending)
        self.save_status.Show(pending)
        self.Layout()
        if pending:
            self.save_status.SetFocus()
        self.body.Enable(not pending)
        self.FindWindow(wx.ID_OK).Enable(not pending)
        self.FindWindow(wx.ID_CANCEL).Enable(not pending)

    def saved(self, result: MountProfile) -> None:
        self.result = result
        self.pending = False
        self.EndModal(wx.ID_OK)

    def save_failed(self, issue: Issue) -> None:
        self.set_pending(False)
        control = self.remote if issue == Issue.REMOTE_STALE else self.fields["name"]
        control.SetFocus()

    def cancel(self, event: wx.CommandEvent) -> None:
        if not self.pending:
            self.EndModal(wx.ID_CANCEL)

    def close(self, event: wx.CloseEvent) -> None:
        if self.pending and event.CanVeto():
            event.Veto()
        else:
            event.Skip()

    def key(self, event: wx.KeyEvent) -> None:
        if not (self.pending and event.GetKeyCode() == wx.WXK_ESCAPE):
            event.Skip()
