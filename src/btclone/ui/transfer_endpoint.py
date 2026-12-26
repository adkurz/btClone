"""Native location and directory inputs shared by transfer endpoints."""

from collections.abc import Callable

import wx

from btclone.domain.remotes import Remote
from btclone.domain.transfers import Endpoint
from btclone.ui.directory_picker import DirectoryPicker


class TransferInputError(ValueError):
    """A safe, translated validation message and its correction target."""

    def __init__(self, message: str, control: wx.Window) -> None:
        super().__init__(message)
        self.control = control


class TransferEndpoint:
    def __init__(
        self,
        parent: wx.Window,
        _: Callable[[str], str],
        remotes: tuple[Remote, ...],
        endpoint: Endpoint | None,
        captions: tuple[str, str, str],
        layout_changed: Callable[[], None],
        *,
        optional: bool,
        picker: DirectoryPicker | None = None,
    ) -> None:
        self._, self.remotes = _, remotes
        self.picker, self.optional = picker, optional
        label, path_label, browse_label = captions
        self.label = wx.StaticText(parent, label=label)
        self.location = wx.Choice(
            parent, choices=[_("Local folder"), *(r.name for r in remotes)]
        )
        selected = 0
        if endpoint and endpoint.remote_id:
            selected = next(
                (
                    i
                    for i, r in enumerate(remotes, 1)
                    if r.remote_id == endpoint.remote_id
                ),
                wx.NOT_FOUND,
            )
            if selected == wx.NOT_FOUND:
                selected = self.location.Append(_("(Remote unavailable)"))
        self.location.SetSelection(selected)
        # A saved remote root stays distinguishable from an empty optional path.
        self.path_label = wx.StaticText(parent, label=path_label)
        self.path_label.Wrap(parent.FromDIP(520))
        path = endpoint.path if endpoint else ""
        if endpoint and optional and not path:
            path = "/"
        self.path = wx.TextCtrl(parent, value=path)
        self.button = wx.Button(parent, label=browse_label)
        section = parent.GetSizer()
        for label_control, field in (
            (self.label, self.location),
            (self.path_label, self.path),
        ):
            section.Add(label_control, 0, wx.LEFT | wx.TOP, 10)
            section.Add(field, 0, wx.EXPAND | wx.ALL, 10)
        section.Add(self.button, 0, wx.ALL, 10)
        self.button.Show(self.available())
        self.button.Bind(wx.EVT_BUTTON, self.browse)

        def changed(event: wx.CommandEvent) -> None:
            self.button.Show(self.available())
            layout_changed()

        self.location.Bind(wx.EVT_CHOICE, changed)

    def available(self) -> bool:
        index = self.location.GetSelection()
        return index == 0 or (
            self.picker is not None and 1 <= index <= len(self.remotes)
        )

    def show(self, visible: bool) -> None:
        for control in (self.label, self.location, self.path_label, self.path):
            control.Show(visible)
        self.button.Show(visible and self.available())

    def browse(self, event: wx.CommandEvent | None = None) -> None:
        index = self.location.GetSelection()
        if index != 0:
            if self.picker and self.available():
                self.picker.choose(
                    self.path,
                    self.remotes[index - 1],
                    self.button.GetLabelText(),
                    transfer=True,
                    optional=self.optional,
                )
            return
        dialog = wx.DirDialog(
            wx.GetTopLevelParent(self.path), self._("Choose a local directory")
        )
        try:
            if dialog.ShowModal() == wx.ID_OK:
                self.path.ChangeValue(dialog.GetPath())
        finally:
            dialog.Destroy()
            self.path.SetFocus()

    def collect(self) -> Endpoint:
        index = self.location.GetSelection()
        if not 0 <= index <= len(self.remotes):
            raise TransferInputError(
                self._(
                    "The saved remote is unavailable. Choose an available remote or a local folder."
                ),
                self.location,
            )
        path = self.path.GetValue()
        if index > 0:
            # Accept /folder and / without changing the relative stored form.
            path = path.removeprefix("/")
        try:
            return Endpoint(
                path, self.remotes[index - 1].remote_id if index > 0 else ""
            )
        except ValueError:
            raise TransferInputError(
                self._(
                    "Review this directory. Local directories must be absolute and below the drive root. Remote directories use forward slashes; / means the selected remote's root. Parent traversal and inline remote names are not allowed."
                ),
                self.path,
            ) from None
