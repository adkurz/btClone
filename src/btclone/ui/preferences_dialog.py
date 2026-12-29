"""Native preferences draft; only explicit OK/Apply may persist changes."""

from pathlib import Path

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.hotkeys import DEFAULT_TOGGLE_HOTKEY
from btclone.domain.models import (
    Appearance,
    Language,
    NotificationMode,
    Settings,
    SizeUnit,
    TransferLimits,
)
from btclone.domain.transfer_queue import QueueSnapshot
from btclone.infrastructure.localization import Translation
from btclone.ui.hotkey_input import HotkeyInput
from btclone.ui.summary import Summary


class PreferencesDialog(wx.Dialog):
    """Keep unsaved values local and prevent dismissal during a worker save."""

    def __init__(
        self, parent: wx.Frame, translation: Translation, language: str
    ) -> None:
        _ = translation.gettext
        super().__init__(
            parent,
            title=_("Preferences"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.translation = translation
        self.pending = False
        self.available = True
        self.repair = False
        self.baseline = (
            language,
            SizeUnit.AUTOMATIC,
            False,
            DEFAULT_TOGGLE_HOTKEY,
            Appearance.SYSTEM,
            "",
        )
        self.limits_baseline = (1, "0")
        self.queue_baseline = (False, False)
        self.notebook = wx.Notebook(self)
        self.panel = scrolled.ScrolledPanel(self.notebook)
        self.notebook.AddPage(self.panel, _("General"))
        self.design = scrolled.ScrolledPanel(self.notebook)
        self.notebook.AddPage(self.design, _("Design"))
        self.mounts = scrolled.ScrolledPanel(self.notebook)
        self.notebook.AddPage(self.mounts, _("Mounts"))
        self.shortcuts = scrolled.ScrolledPanel(self.notebook)
        self.notebook.AddPage(self.shortcuts, _("Keyboard"))
        margin = self.FromDIP(12)
        self.transfers = scrolled.ScrolledPanel(self.notebook)
        self.notebook.AddPage(self.transfers, _("Transfers"))
        limits = wx.BoxSizer(wx.VERTICAL)
        limits.Add(
            wx.StaticText(
                self.transfers, label=_("Maximum simultaneous transfer &jobs")
            ),
            0,
            wx.ALL,
            margin,
        )
        self.jobs = wx.Choice(self.transfers, choices=[str(n) for n in range(1, 9)])
        self.jobs.SetSelection(0)
        limits.Add(self.jobs, 0, wx.LEFT | wx.RIGHT, margin)
        limits.Add(
            wx.StaticText(
                self.transfers,
                label=_("Total &bandwidth in bytes per second (0 = unlimited)"),
            ),
            0,
            wx.ALL,
            margin,
        )
        self.bandwidth = wx.TextCtrl(self.transfers, value="0")
        limits.Add(self.bandwidth, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        limits.Add(
            Summary(
                self.transfers,
                _(
                    "The limit is divided equally between the configured jobs. Unused shares stay reserved. Lower profile limits still apply. Changes take effect after all active transfers finish. Mounts are unaffected."
                ),
            ),
            0,
            wx.EXPAND | wx.ALL,
            margin,
        )
        self.pause_on_error = wx.CheckBox(
            self.transfers, label=_("Pause the queue if a job fails")
        )
        self.auto_resume = wx.CheckBox(
            self.transfers,
            label=_("Automatically resume a running queue when btClone starts"),
        )
        for control in (self.pause_on_error, self.auto_resume):
            limits.Add(control, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
            control.Bind(wx.EVT_CHECKBOX, self._changed)
        self.transfers.SetSizer(limits)
        self.transfers.SetupScrolling(scroll_x=False)
        self.jobs.Bind(wx.EVT_CHOICE, self._changed)
        self.bandwidth.Bind(wx.EVT_TEXT, self._changed)
        mounts_content = wx.BoxSizer(wx.VERTICAL)
        mounts_content.Add(
            wx.StaticText(self.mounts, label=_("Default &parent folder")),
            0,
            wx.ALL,
            margin,
        )
        self.default_mount_parent = wx.TextCtrl(self.mounts)
        mounts_content.Add(
            self.default_mount_parent, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin
        )
        self.browse_mount_parent = wx.Button(
            self.mounts, label=_("Choose parent &folder...")
        )
        mounts_content.Add(self.browse_mount_parent, 0, wx.ALL, margin)
        mounts_content.Add(
            Summary(
                self.mounts,
                _(
                    "New folder mounts use this parent folder as a suggestion. Leave it empty to start with a blank field."
                ),
            ),
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            margin,
        )
        self.mounts.SetSizer(mounts_content)
        self.mounts.SetupScrolling(scroll_x=False)
        design_content = wx.BoxSizer(wx.VERTICAL)
        self.appearance = wx.RadioBox(
            self.design,
            label=_("Appeara&nce"),
            choices=[_("Use &system setting"), _("&Light"), _("&Dark")],
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self.appearance.SetSelection(0)
        design_content.Add(self.appearance, 0, wx.EXPAND | wx.ALL, self.FromDIP(12))
        self.appearance_notice = Summary(
            self.design,
            _(
                "Appearance changes apply after you exit and restart btClone. Hiding the window does not restart it. It will not restart automatically."
            ),
        )
        design_content.Add(
            self.appearance_notice, 0, wx.EXPAND | wx.ALL, self.FromDIP(12)
        )
        self.design.SetSizer(design_content)
        self.design.SetupScrolling(scroll_x=False)
        content = wx.BoxSizer(wx.VERTICAL)
        content.Add(
            wx.StaticText(self.panel, label=_("&Interface language")),
            0,
            wx.ALL,
            margin,
        )
        self.language = wx.Choice(self.panel)
        self._select_language(language)
        self.language.SetMinSize(self.FromDIP((220, -1)))
        content.Add(self.language, 0, wx.LEFT | wx.RIGHT, margin)
        notice = Summary(
            self.panel,
            _(
                "Language changes apply after you exit and restart the application. Hiding the window does not restart it. It will not restart automatically."
            ),
        )
        content.Add(notice, 0, wx.EXPAND | wx.ALL, margin)
        content.Add(
            wx.StaticText(self.panel, label=_("&Size display unit")),
            0,
            wx.LEFT | wx.RIGHT | wx.BOTTOM,
            margin,
        )
        self.size_unit = wx.Choice(
            self.panel,
            choices=[_("Standard (automatic)"), _("Bytes"), "KB", "MB", "GB"],
        )
        self.size_unit.SetSelection(0)
        self.size_unit.SetMinSize(self.FromDIP((220, -1)))
        content.Add(self.size_unit, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        self.close_to_tray = wx.CheckBox(
            self.panel, label=_("Close window to &notification area")
        )
        content.Add(self.close_to_tray, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        content.Add(
            wx.StaticText(
                self.panel, label=_("Notifications for &mounts and transfers")
            ),
            0,
            wx.ALL,
            margin,
        )
        self.notifications = wx.Choice(
            self.panel,
            choices=[
                _("Errors only"),
                _("Completion and errors"),
                _("Quiet — status and history only"),
            ],
        )
        self.notifications.SetSelection(0)
        self.notification_baseline = NotificationMode.ERRORS
        content.Add(self.notifications, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        self.desktop_status = Summary(self.panel)
        content.Add(self.desktop_status, 0, wx.EXPAND | wx.ALL, margin)
        self.panel.SetSizer(content)
        self.panel.SetupScrolling(scroll_x=False)
        shortcuts_content = wx.BoxSizer(wx.VERTICAL)
        self.hotkey = HotkeyInput(self, self.shortcuts, shortcuts_content, _, margin)
        self.shortcuts.SetSizer(shortcuts_content)
        self.shortcuts.SetupScrolling(scroll_x=False)
        self.status = Summary(self)
        self.ok = wx.Button(self, wx.ID_OK, _("&OK"))
        self.cancel = wx.Button(self, wx.ID_CANCEL, _("&Cancel"))
        self.apply = wx.Button(self, wx.ID_APPLY, _("&Apply"))
        buttons = wx.StdDialogButtonSizer()
        for button in (self.ok, self.cancel, self.apply):
            buttons.AddButton(button)
        buttons.Realize()
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.ok.SetDefault()
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(self.notebook, 1, wx.EXPAND)
        layout.Add(self.status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
        layout.Add(buttons, 0, wx.EXPAND | wx.ALL, margin)
        self.SetSizer(layout)
        self.SetSize(self.FromDIP((680, 580)))
        self.SetMinSize(self.FromDIP((480, 340)))
        self.appearance.Bind(wx.EVT_RADIOBOX, self._changed)
        self.language.Bind(wx.EVT_CHOICE, self._changed)
        self.size_unit.Bind(wx.EVT_CHOICE, self._changed)
        self.notifications.Bind(wx.EVT_CHOICE, self._changed)
        self.close_to_tray.Bind(wx.EVT_CHECKBOX, self._changed)
        self.default_mount_parent.Bind(wx.EVT_TEXT, self._changed)
        self.browse_mount_parent.Bind(wx.EVT_BUTTON, self._browse_mount_parent)
        self.cancel.Bind(wx.EVT_BUTTON, self._cancel)
        self.Bind(wx.EVT_CLOSE, self._close)
        self.Bind(wx.EVT_CHAR_HOOK, self._key)
        self.notebook.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self._page_changed)
        self.update_buttons()

    def show_shortcuts(self) -> None:
        """Make shortcut validation errors and their editable field visible."""
        self.notebook.SetSelection(self.notebook.FindPage(self.shortcuts))
        self.hotkey.text.SetFocus()

    def _browse_mount_parent(self, event: wx.CommandEvent) -> None:
        _ = self.translation.gettext
        picker = wx.DirDialog(
            self,
            _("Choose the existing parent folder"),
            defaultPath=self.default_mount_parent.GetValue().strip(),
            style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
        )
        try:
            if picker.ShowModal() == wx.ID_OK:
                self.default_mount_parent.SetValue(picker.GetPath())
        finally:
            picker.Destroy()

    def read_limits(self) -> TransferLimits | None:
        text = self.bandwidth.GetValue().strip()
        if (
            text.isascii()
            and text.isdecimal()
            and len(text) <= 19
            and int(text) < 2**63
        ):
            return TransferLimits(self.jobs.GetSelection() + 1, int(text))
        _ = self.translation.gettext
        self.status.set_text(
            _("Enter a whole number from 0 to 9223372036854775807 for the bandwidth.")
        )
        self.notebook.SetSelection(self.notebook.FindPage(self.transfers))
        self.bandwidth.SetFocus()
        self.bandwidth.SelectAll()
        return None

    def validate_mount_parent(self, path: str) -> bool:
        """Reject relative paths before submitting the preferences draft."""
        if not path or ("\0" not in path and Path(path).is_absolute()):
            return True
        _ = self.translation.gettext
        self.status.set_text(_("Enter an absolute parent folder path."))
        self.notebook.SetSelection(self.notebook.FindPage(self.mounts))
        self.default_mount_parent.SetFocus()
        return False

    def _page_changed(self, event: wx.BookCtrlEvent) -> None:
        # A hidden page must never keep capturing keys intended for another page.
        self.hotkey.cancel_recording()
        # Let the native notebook retain header focus during arrow navigation.
        event.Skip()

    def _select_language(self, saved: str) -> None:
        _ = self.translation.gettext
        self.language_codes = (Language.SYSTEM.value, *self.translation.languages)
        labels = [_("System default")]
        for code in self.translation.languages:
            name = self.translation.language_name(code)
            if not self.translation.has_application_language(code):
                name = _("%(language)s (rclone only)") % {"language": name}
            labels.append(name)
        if saved not in self.language_codes:
            self.language_codes += (saved,)
            labels.append(_("Unavailable language (%(code)s)") % {"code": saved})
        self.language.SetItems(labels)
        self.language.SetSelection(self.language_codes.index(saved))

    def limit_values(self) -> tuple[int, str]:
        return self.jobs.GetSelection() + 1, self.bandwidth.GetValue().strip()

    def queue_values(self) -> tuple[bool, bool]:
        return self.pause_on_error.GetValue(), self.auto_resume.GetValue()

    def values(self) -> tuple[str, SizeUnit, bool, str, Appearance, str]:
        """Capture a draft on the GUI thread before queuing any I/O."""
        return (
            self.language_codes[self.language.GetSelection()],
            list(SizeUnit)[self.size_unit.GetSelection()],
            self.close_to_tray.GetValue(),
            self.hotkey.value(),
            list(Appearance)[self.appearance.GetSelection()],
            self.default_mount_parent.GetValue().strip(),
        )

    def load(self, settings: Settings, queue: QueueSnapshot | None = None) -> None:
        """Reopen from authoritative saved values, discarding any cancelled draft."""
        self.appearance.SetSelection(list(Appearance).index(settings.appearance))
        self._select_language(settings.language)
        self.size_unit.SetSelection(list(SizeUnit).index(settings.size_unit))
        self.notifications.SetSelection(
            list(NotificationMode).index(settings.notifications)
        )
        self.notification_baseline = settings.notifications
        self.close_to_tray.SetValue(settings.close_to_tray)
        self.default_mount_parent.ChangeValue(settings.default_mount_parent)
        self.jobs.SetSelection(settings.transfer_limits.jobs - 1)
        self.bandwidth.ChangeValue(str(settings.transfer_limits.bandwidth))
        self.pause_on_error.Enable(queue is not None)
        self.auto_resume.Enable(queue is not None)
        self.pause_on_error.SetValue(queue.pause_on_error if queue else False)
        self.auto_resume.SetValue(queue.auto_resume if queue else False)
        self.queue_baseline = self.queue_values()
        self.hotkey.load(settings.toggle_window_hotkey)
        self.hotkey.recording = False
        self.hotkey.status.set_text("")
        self.baseline = self.values()
        self.limits_baseline = self.limit_values()
        self.repair = False
        self.pending = False
        self.status.set_text("")
        self.update_buttons()

    def changed(self) -> bool:
        return (
            self.values() != self.baseline
            or self.limit_values() != self.limits_baseline
            or self.queue_values() != self.queue_baseline
            or self.repair
            or list(NotificationMode)[self.notifications.GetSelection()]
            != self.notification_baseline
        )

    def update_buttons(self) -> None:
        enabled = self.available and not self.pending
        self.ok.Enable(enabled)
        self.apply.Enable(enabled and self.changed())
        self.cancel.Enable(not self.pending)
        self.appearance.Enable(not self.pending)
        self.language.Enable(not self.pending)
        self.size_unit.Enable(not self.pending)
        self.notifications.Enable(not self.pending)
        self.close_to_tray.Enable(not self.pending)
        self.default_mount_parent.Enable(not self.pending)
        self.browse_mount_parent.Enable(not self.pending)
        self.transfers.Enable(not self.pending)
        self.hotkey.enable(not self.pending)

    def _changed(self, event: wx.CommandEvent) -> None:
        self.update_buttons()

    def _cancel(self, event: wx.CommandEvent) -> None:
        if not self.pending:
            self.EndModal(wx.ID_CANCEL)

    def _close(self, event: wx.CloseEvent) -> None:
        if self.pending and event.CanVeto():
            event.Veto()
        elif self.IsModal():
            self.EndModal(wx.ID_CANCEL)
        else:
            event.Skip()

    def _key(self, event: wx.KeyEvent) -> None:
        if self.hotkey.key(event):
            return
        if not (self.pending and event.GetKeyCode() == wx.WXK_ESCAPE):
            event.Skip()
