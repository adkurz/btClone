"""Native underlying-remote selection, without exposing crypt keys."""

from collections.abc import Callable

import wx

from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_directory import MAX_REMOTE_PATH
from btclone.domain.remotes import RemoteEditor
from btclone.ui.directory_picker import DirectoryPicker


class CryptTarget(wx.Panel):
    def __init__(
        self,
        parent: wx.Window,
        editor: RemoteEditor,
        _: Callable[[str], str],
        picker: DirectoryPicker | None = None,
    ) -> None:
        super().__init__(parent)
        self.initial = editor.values.get("remote", "")
        self.preserve = "remote" in editor.present
        self.targets = tuple(r for r in editor.targets if r != editor.remote)
        self.names = tuple(r.name for r in self.targets)
        self.picker = picker
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self, label=_("&Underlying remote")), 0, wx.ALL, 8)
        self.remote = wx.Choice(
            self,
            choices=[
                _("Keep existing target")
                if self.preserve
                else _("Choose an existing remote"),
                *self.names,
                _("Local path"),
            ],
        )
        name, _separator, path = self.initial.partition(":")
        self.initial_path = path if name in self.names else self.initial
        self.remote.SetSelection(
            self.names.index(name) + 1 if name in self.names else 0
        )
        layout.Add(self.remote, 0, wx.EXPAND | wx.ALL, 8)
        layout.Add(
            wx.StaticText(self, label=_("&Path for the underlying storage")),
            0,
            wx.ALL,
            8,
        )
        self.path = wx.TextCtrl(self, value=self.initial_path)
        layout.Add(self.path, 0, wx.EXPAND | wx.ALL, 8)
        self.button = wx.Button(self, label=_("Choose underlying folder..."))
        layout.Add(self.button, 0, wx.LEFT | wx.BOTTOM, 8)
        self.button.Bind(wx.EVT_BUTTON, self.browse)
        self.remote.Bind(wx.EVT_CHOICE, self.update_button)
        self.update_button()
        notice = wx.StaticText(
            self,
            label=_(
                "Crypt content protection follows rclone's options and is separate from configuration-file encryption. no_data_encryption permits unencrypted content; pass_bad_blocks permits damaged data. Use a dedicated empty directory: existing files are not converted. Losing passwords or changing keys, paths or filename settings can make existing files inaccessible."
            ),
        )
        notice.Wrap(self.FromDIP(590))
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(layout)

    def update_button(self, event: wx.Event | None = None) -> None:
        selected = self.remote.GetSelection()
        self.button.Enable(
            selected > 0 and (self.picker is not None or selected > len(self.names))
        )
        if event:
            event.Skip()

    def browse(self, event: wx.Event) -> None:
        selected = self.remote.GetSelection()
        title = self.button.GetLabelText()
        if selected == len(self.names) + 1:
            with wx.DirDialog(self, title) as dialog:
                if dialog.ShowModal() == wx.ID_OK:
                    self.path.ChangeValue(dialog.GetPath())
            self.path.SetFocus()
        elif self.picker and 1 <= selected <= len(self.names):
            self.picker.choose(self.path, self.targets[selected - 1], title)

    def value(self) -> str:
        selected = self.remote.GetSelection()
        if selected <= 0:
            if self.preserve and self.path.GetValue() == self.initial_path:
                return self.initial
            raise OperationError(Issue.REMOTE_INPUT)
        path = self.path.GetValue()
        if len(path) > MAX_REMOTE_PATH or any(ord(c) < 32 for c in path):
            raise OperationError(Issue.REMOTE_INPUT)
        if selected == len(self.names) + 1:
            if not path:
                raise OperationError(Issue.REMOTE_INPUT)
            return path
        return self.names[selected - 1] + ":" + path
