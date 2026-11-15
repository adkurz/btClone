"""Native configuration summary, active path and state-specific actions."""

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
            "Configuration locked. Enter its existing password to unlock it."
        ),
        ConfigState.MISSING: _(
            "No usable configuration file. Choose an existing file or explicitly create one."
        ),
        ConfigState.CHANGED: _(
            "The configuration or its location changed. Review the file before using it."
        ),
        ConfigState.INVALID: _(
            "Configuration is invalid. Preserve it and restore a verified backup."
        ),
        ConfigState.UNAVAILABLE: _(
            "Configuration unavailable. Check the selected rclone, file permissions and credential store, then reload."
        ),
        ConfigState.RECOVERY: _(
            "A configuration change was interrupted. Check the result before continuing."
        ),
    }[state]


def configuration_status(view: ConfigView, _: Callable[[str], str]) -> str:
    """Describe the current source without presenting a candidate as active."""
    if view.is_preview and view.binding:
        text = _("An older private configuration was found. Review it before use.")
    elif view.binding and view.state == ConfigState.MISSING:
        text = _("The active file is missing. Restore a backup or choose another file.")
    elif view.revision_changed:
        text = _(
            "The configuration file changed. Choose Reload in Configuration to load the current remotes."
        )
    else:
        text = status_text(view.state, _)
    if view.cleanup_failed:
        text += "\n" + saved_cleanup_warning(_)
    return text


def saved_cleanup_warning(_: Callable[[str], str]) -> str:
    """Keep the committed outcome and actionable cleanup warning together."""
    return _(
        "The file was saved and verified. Cleanup of temporary files failed; review Configuration > Work files. Do not repeat the save for this warning."
    )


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
        self.SetSize(self.FromDIP((720, 390)))
        self.SetMinSize(self.FromDIP((640, 350)))
        self.details_text = ""
        self.return_focus: wx.Window | None = None
        self.fallback_focus: wx.Window | None = None
        layout = wx.BoxSizer(wx.VERTICAL)
        margin = self.FromDIP(12)
        self.source = Summary(self, _("No active configuration"))
        layout.Add(self.source, 0, wx.EXPAND | wx.ALL, margin)
        layout.Add(
            wx.StaticText(self, label=_("Active configuration path")),
            0,
            wx.LEFT | wx.RIGHT,
            margin,
        )
        self.active_path = ConfigurationPath(self, style=wx.TE_READONLY)
        layout.Add(self.active_path, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        self.status = Summary(self, status_text(ConfigState.MISSING, _))
        self.buttons: dict[str, wx.Button] = {}
        for row in (
            (
                ("copy_path", _("Copy pat&h")),
                ("open_folder", _("Open f&older")),
            ),
            (
                ("source", _("Set &up configuration...")),
                ("reload", _("Re&load")),
                ("backups", _("&Backups...")),
                ("encryption", _("&Encryption...")),
            ),
            (
                ("details", _("Technical &details...")),
                ("work_files", _("&Work files...")),
            ),
        ):
            controls = wx.BoxSizer(wx.HORIZONTAL)
            for key, caption in row:
                button = wx.Button(self, label=caption)
                self.buttons[key] = button
                if key in {"copy_path", "open_folder"}:
                    button.Disable()
                controls.Add(button, 0, wx.RIGHT, self.FromDIP(8))
            layout.Add(controls, 0, wx.ALL, margin)
            if row[0][0] == "copy_path":
                layout.Add(self.status, 0, wx.EXPAND | wx.ALL, margin)
                self.recovery = wx.Button(self)
                self.recovery.Hide()
                layout.Add(self.recovery, 0, wx.LEFT | wx.RIGHT, margin)
        self.buttons["source"].SetDefault()
        layout.AddStretchSpacer()
        close = wx.Button(self, wx.ID_CLOSE, _("&Close"))
        close.Bind(wx.EVT_BUTTON, lambda event: self.Close())
        self.SetEscapeId(close.GetId())
        layout.Add(close, 0, wx.ALIGN_RIGHT | wx.ALL, margin)
        self.SetSizer(layout)
        self.Bind(wx.EVT_CLOSE, self._close)

    def open(self, *, fallback: wx.Window | None = None) -> None:
        if not self.IsShown():
            self.return_focus = wx.Window.FindFocus()
            self.fallback_focus = fallback
        self.Show()
        self.Raise()
        self.focus_overview()

    def focus_overview(self) -> None:
        if self.active_path.GetValue():
            self.active_path.SetFocus()
        elif self.recovery.IsShown() and self.recovery.IsEnabled():
            self.recovery.SetFocus()
        elif self.buttons["source"].IsEnabled():
            self.buttons["source"].SetFocus()

    def _close(self, event: wx.CloseEvent) -> None:
        self.Hide()
        for control in (self.return_focus, self.fallback_focus, self.GetParent()):
            if (
                control
                and not control.IsBeingDeleted()
                and control.IsShownOnScreen()
                and control.IsEnabled()
            ):
                control.SetFocus()
                break
        self.return_focus = self.fallback_focus = None

    def render(self, view: ConfigView, extra: str = "") -> None:
        _ = self.translation.gettext
        binding = view.binding
        active = binding is not None and not view.is_preview
        self.buttons["source"].SetLabel(
            _("Change &file...") if active else _("Set &up configuration...")
        )
        self.status.set_text(configuration_status(view, _))
        if binding and active:
            self.source.set_text(
                _("Source: %(source)s   Protection: %(mode)s")
                % {
                    "source": source_text(binding.source, _),
                    "mode": mode_text(binding.observation.protection, _),
                }
            )
        else:
            self.source.set_text(_("No active configuration"))
        action = ""
        if view.state == ConfigState.RECOVERY:
            action = _("Check &interrupted change...")
        elif binding and view.is_preview:
            action = _("Use &found file...")
        elif binding and view.state == ConfigState.LOCKED:
            action = _("Save existing &password...")
        elif binding and view.state == ConfigState.CHANGED:
            action = _("Review changed &file...")
        elif binding and view.state in {ConfigState.MISSING, ConfigState.INVALID}:
            action = _("Restore from &backup...")
        focused = wx.Window.FindFocus() == self.recovery
        if action:
            self.recovery.SetLabel(action)
        self.recovery.Show(bool(action))
        text = ""
        if binding:
            text = _(
                "Source: %(source)s\nProtection: %(mode)s\nWorking directory: %(cwd)s\nConfig ID: %(identity)s"
            ) % {
                "source": source_text(binding.source, _),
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
        if binding and view.is_preview:
            text += "\n" + _("File found: %(path)s") % {"path": binding.path}
        if view.discovered_path:
            text += "\n" + _("Rclone now reports: %(path)s") % {
                "path": view.discovered_path
            }
        if view.cleanup_failed:
            text += "\n" + saved_cleanup_warning(_)
        self.details_text = (text + extra).strip()
        self.Layout()
        if focused and not action:
            self.focus_overview()


def confirmation(parent: wx.Window | None, title: str, message: str) -> bool:
    dialog = wx.MessageDialog(
        parent, message, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING
    )
    if parent is None:
        # wxMSW checks the window style separately when choosing a modal owner.
        dialog.SetWindowStyleFlag(dialog.GetWindowStyleFlag() | wx.DIALOG_NO_PARENT)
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
    _focus_password_on_show(dialog, password)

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
    _focus_password_on_show(dialog, text, select=True)
    try:
        dialog.ShowModal()
    finally:
        text.ChangeValue("")
        dialog.Destroy()


def _focus_password_on_show(
    dialog: wx.Dialog, text: wx.TextCtrl, *, select: bool = False
) -> None:
    """Set the preferred field and reapply it after the modal window opens."""

    text.SetFocus()

    def focus() -> None:
        if dialog and dialog.IsModal() and dialog.IsActive():
            text.SetFocus()
            if select:
                text.SelectAll()

    def initialize(event: wx.InitDialogEvent) -> None:
        event.Skip()
        wx.CallAfter(focus)

    dialog.Bind(wx.EVT_INIT_DIALOG, initialize)
