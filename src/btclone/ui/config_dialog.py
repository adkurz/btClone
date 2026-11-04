"""Native source/status and redacted remote metadata, with keyboard actions."""

import secrets
from collections.abc import Callable

import wx

from btclone.domain.configuration import (
    ConfigProtectionMode,
    ConfigSourceMode,
    ConfigState,
    ConfigView,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.summary import Summary


def source_text(source: ConfigSourceMode, _: Callable[[str], str]) -> str:
    return {
        ConfigSourceMode.RCLONE_DEFAULT: _("Rclone default"),
        ConfigSourceMode.EXPLICIT_PATH: _("Selected file"),
        ConfigSourceMode.MANAGED_PRIVATE: _("Private configuration"),
    }[source]


def mode_text(mode: ConfigProtectionMode, _: Callable[[str], str]) -> str:
    return (
        _("Encrypted") if mode == ConfigProtectionMode.ENCRYPTED else _("Unencrypted")
    )


def status_text(state: ConfigState, _: Callable[[str], str]) -> str:
    return {
        ConfigState.READY: _("Configuration ready"),
        ConfigState.LOCKED: _(
            "Configuration locked; register or recover its existing password."
        ),
        ConfigState.MISSING: _(
            "No usable configuration file. Choose an existing file or explicitly create one."
        ),
        ConfigState.CHANGED: _(
            "Configuration or default location changed. Review and accept the source again; running contexts remain unchanged."
        ),
        ConfigState.INVALID: _(
            "Configuration is invalid. Preserve it and restore a verified backup."
        ),
        ConfigState.UNAVAILABLE: _(
            "Configuration unavailable. Check the selected rclone, file permissions and credential store, then reload."
        ),
        ConfigState.RECOVERY: _(
            "An interrupted configuration transaction needs reconciliation. Preserve its files and review recovery."
        ),
    }[state]


class ConfigurationPath(wx.TextCtrl):
    """Keep the read-only path reachable through native keyboard navigation."""

    def AcceptsFocusFromKeyboard(self) -> bool:
        return self.IsEnabled() and self.IsShown()


class ConfigurationDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        _ = translation.gettext
        super().__init__(
            parent,
            title=_("Configuration"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.translation = translation
        self.SetSize(self.FromDIP((850, 650)))
        self.SetMinSize(self.FromDIP((700, 550)))
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(
            wx.StaticText(self, label=_("Configuration &source, path and protection")),
            0,
            wx.ALL,
            12,
        )
        self.details = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY)
        self.details.SetMinSize(self.FromDIP((-1, 115)))
        layout.Add(self.details, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        layout.Add(
            wx.StaticText(self, label=_("Active configuration path")),
            0,
            wx.LEFT | wx.RIGHT | wx.TOP,
            12,
        )
        self.active_path = ConfigurationPath(self, style=wx.TE_READONLY)
        self.active_path.SetName(_("Active configuration path"))
        layout.Add(self.active_path, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        self.status = Summary(self, status_text(ConfigState.MISSING, _))
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 12)
        self.buttons: dict[str, wx.Button] = {}
        for row in (
            (
                ("default", _("Use &rclone configuration")),
                ("choose", _("Choose configuration &file...")),
                ("reload", _("Re&load configuration")),
            ),
            (
                ("create", _("Cr&eate configuration...")),
                ("import", _("Import a &private copy...")),
                ("actions", _("Configuration &actions...")),
            ),
            (
                ("copy_path", _("Copy pat&h")),
                ("open_folder", _("Open f&older")),
            ),
        ):
            controls = wx.BoxSizer(wx.HORIZONTAL)
            for key, caption in row:
                button = wx.Button(self, label=caption)
                self.buttons[key] = button
                if key in {"copy_path", "open_folder"}:
                    button.Disable()
                controls.Add(button, 0, wx.RIGHT, 8)
            layout.Add(controls, 0, wx.ALL, 12)
        self.buttons["default"].SetDefault()
        layout.Add(
            wx.StaticText(
                self, label=_("Existing re&motes (names and backend types only)")
            ),
            0,
            wx.LEFT | wx.RIGHT,
            12,
        )
        self.remotes = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        self.remotes.InsertColumn(0, _("Remote"), width=350)
        self.remotes.InsertColumn(1, _("Backend"), width=260)
        layout.Add(self.remotes, 1, wx.EXPAND | wx.ALL, 12)
        close = wx.Button(self, wx.ID_CLOSE, _("&Close"))
        close.Bind(wx.EVT_BUTTON, lambda event: self.Close())
        layout.Add(close, 0, wx.ALIGN_RIGHT | wx.ALL, 12)
        self.SetSizer(layout)
        self.Bind(wx.EVT_CLOSE, self._close)

    def open(self) -> None:
        self.Show()
        self.Raise()
        self.details.SetFocus()

    def _close(self, event: wx.CloseEvent) -> None:
        self.Hide()
        self.GetParent().SetFocus()

    def render(self, view: ConfigView, extra: str = "") -> None:
        _ = self.translation.gettext
        self.status.set_text(status_text(view.state, _))
        text = ""
        if binding := view.binding:
            text = _(
                "Source: %(source)s\nPath: %(path)s\nProtection: %(mode)s\nWorking directory: %(cwd)s\nConfig ID: %(identity)s"
            ) % {
                "source": source_text(binding.source, _),
                "path": binding.path,
                "mode": mode_text(binding.observation.protection, _),
                "cwd": binding.cwd,
                "identity": binding.config_id,
            }
            text += "\n" + (
                _(
                    "File write access verified; replacement and independent token writers still require a quiet window."
                )
                if binding.observation.writable
                else _(
                    "File is read-only or busy. Inspection is available; writes require repaired permissions or stopped writers."
                )
            )
            text += "\n" + (
                _("Restricted current-user/SYSTEM permissions verified.")
                if binding.observation.private
                else _(
                    "Other principals may access this file. Its existing permissions have not been changed."
                )
            )
        if view.discovered_path:
            text += "\n" + _("Rclone now reports: %(path)s") % {
                "path": view.discovered_path
            }
        self.details.ChangeValue(text + extra)
        selected = self.remotes.GetFirstSelected()
        selected_name = self.remotes.GetItemText(selected) if selected >= 0 else ""
        self.remotes.DeleteAllItems()
        for index, remote in enumerate(view.remotes):
            self.remotes.InsertItem(index, remote.name)
            self.remotes.SetItem(
                index, 1, remote.backend or _("Unknown upstream backend")
            )
            if remote.name == selected_name:
                self.remotes.Select(index)
        self.Layout()


def confirmation(parent: wx.Window, title: str, message: str) -> bool:
    dialog = wx.MessageDialog(
        parent, message, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING
    )
    try:
        return dialog.ShowModal() == wx.ID_YES
    finally:
        dialog.Destroy()


def password_dialog(
    parent: wx.Window, _: Callable[[str], str], *, new: bool = False
) -> str | None:
    dialog = wx.Dialog(
        parent,
        title=_("New configuration password")
        if new
        else _("Existing configuration password"),
    )
    layout = wx.BoxSizer(wx.VERTICAL)
    layout.Add(
        wx.StaticText(
            dialog, label=_("&Unlock password (stored in Windows Credential Manager)")
        ),
        0,
        wx.ALL,
        12,
    )
    password = wx.TextCtrl(dialog, style=wx.TE_PASSWORD)
    layout.Add(password, 0, wx.EXPAND | wx.ALL, 12)
    if new:
        layout.Add(wx.StaticText(dialog, label=_("Con&firm password")), 0, wx.ALL, 12)
        repeated = wx.TextCtrl(dialog, style=wx.TE_PASSWORD)
        layout.Add(repeated, 0, wx.EXPAND | wx.ALL, 12)
    else:
        repeated = None
    if new:
        generate = wx.Button(dialog, label=_("Generate and show a strong &password"))

        def generated(event: wx.Event) -> None:
            value = secrets.token_urlsafe(32)
            password.ChangeValue(value)
            if repeated:
                repeated.ChangeValue(value)
            _show_generated_password(dialog, _, value)
            password.SetFocus()

        generate.Bind(wx.EVT_BUTTON, generated)
        layout.Add(generate, 0, wx.ALL, 12)
    layout.Add(dialog.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 12)
    dialog.SetSizerAndFit(layout)
    dialog.SetMinSize(dialog.FromDIP((560, -1)))
    password.SetFocus()

    def accept(event: wx.CommandEvent) -> None:
        # Validate before EndModal: reopening an ended native dialog can retain
        # its OK result and repeatedly report the error without allowing edits.
        value = password.GetValue()
        if not value or (repeated is not None and repeated.GetValue() != value):
            wx.MessageBox(
                _("Enter a nonempty password and matching confirmation."),
                _("Password required"),
                wx.OK | wx.ICON_ERROR,
                parent=dialog,
            )
            target = password if not value or repeated is None else repeated
            target.SetFocus()
            target.SelectAll()
            return
        dialog.EndModal(wx.ID_OK)

    dialog.Bind(wx.EVT_BUTTON, accept, id=wx.ID_OK)
    try:
        return password.GetValue() if dialog.ShowModal() == wx.ID_OK else None
    finally:
        password.ChangeValue("")
        if repeated:
            repeated.ChangeValue("")
        dialog.Destroy()


def _show_generated_password(
    parent: wx.Window, _: Callable[[str], str], value: str
) -> None:
    """Show each new value once; clear its native control before destroying it."""
    dialog = wx.Dialog(
        parent,
        title=_("Generated configuration password"),
        style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
    )
    layout = wx.BoxSizer(wx.VERTICAL)
    guidance = wx.StaticText(
        dialog,
        label=_(
            "Save this password securely for recovery. This generated password is shown only once."
        ),
    )
    guidance.Wrap(dialog.FromDIP(520))
    layout.Add(guidance, 0, wx.EXPAND | wx.ALL, 12)
    layout.Add(wx.StaticText(dialog, label=_("&Generated password")), 0, wx.ALL, 12)
    text = wx.TextCtrl(dialog, value=value, style=wx.TE_READONLY)
    layout.Add(text, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
    layout.Add(dialog.CreateButtonSizer(wx.OK), 0, wx.ALIGN_RIGHT | wx.ALL, 12)
    dialog.SetSizerAndFit(layout)
    dialog.SetMinSize(dialog.FromDIP((560, -1)))
    dialog.CentreOnParent()
    text.SetFocus()
    text.SelectAll()
    try:
        dialog.ShowModal()
    finally:
        text.ChangeValue("")
        dialog.Destroy()
