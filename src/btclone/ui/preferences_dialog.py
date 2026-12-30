"""Only OK saves the preferences draft."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

import commctrl
import win32gui
import wx

from btclone.domain.models import (
    Appearance,
    Language,
    NotificationMode,
    QueuePreferences,
    Settings,
    SizeUnit,
    TransferLimits,
)
from btclone.infrastructure.localization import Translation
from btclone.ui import preferences_pages as pages
from btclone.ui.summary import Summary


class PreferencesView:
    """One draft for the lifetime of the modal wxMSW preferences editor."""

    def __init__(self, translation: Translation) -> None:
        self.translation = translation
        self.pending = False
        self.available = True

    def show(
        self, parent: wx.Window | None, settings: Settings, ready: Callable[[], None]
    ) -> None:
        """wx creates all Windows pages before initializing its modal dialog."""
        _ = self.translation.gettext
        editor = wx.PreferencesEditor(_("Preferences"))

        def general(panel: wx.Panel) -> None:
            self.notebook = panel.GetParent()
            self.dialog = panel.GetTopLevelParent()
            self.dialog.Bind(wx.EVT_INIT_DIALOG, initialize)
            pages.general(self, panel)

        def initialize(event: wx.InitDialogEvent) -> None:
            self.dialog.Unbind(wx.EVT_INIT_DIALOG, handler=initialize)
            self._configure_dialog()
            self.load(settings)
            ready()
            self.dialog.CentreOnParent()
            # Give the native tab control keyboard focus and target General itself.
            self.notebook.SetFocus()
            win32gui.SendMessage(
                self.notebook.GetHandle(), commctrl.TCM_SETCURFOCUS, 0, 0
            )
            wx.CallAfter(self._announce_initial_tab)
            event.Skip()

        editor.AddPage(pages.GeneralPage(general))
        for name, build in (
            (_("Design"), pages.design),
            (_("Mounts"), pages.mounts),
            (_("Transfers"), pages.transfers),
            (_("Keyboard"), pages.keyboard),
        ):
            editor.AddPage(pages.PreferencesPage(name, partial(build, self)))
        editor.Show(parent)

    def _announce_initial_tab(self) -> None:
        # wxMSW reports focus on the tab strip (child 0) during initialization.
        # Report General (MSAA child 1) only if it still has focus after opening.
        book = self.notebook
        if (
            book
            and book.IsShownOnScreen()
            and book.HasFocus()
            and book.GetSelection() == 0
        ):
            wx.Accessible.NotifyEvent(
                wx.ACC_EVENT_OBJECT_FOCUS, book, wx.OBJID_CLIENT, 1
            )

    def _configure_dialog(self) -> None:
        """Keep the stock wxMSW buttons and add shared status below the notebook."""
        _ = self.translation.gettext
        dialog = self.dialog
        dialog.SetWindowStyleFlag(dialog.GetWindowStyleFlag() | wx.RESIZE_BORDER)
        self.ok = dialog.FindWindow(wx.ID_OK)
        self.cancel = dialog.FindWindow(wx.ID_CANCEL)
        self.ok.SetLabel(_("&OK"))
        self.cancel.SetLabel(_("&Cancel"))
        self.status = Summary(dialog)
        dialog.GetSizer().Insert(
            1, self.status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, dialog.FromDIP(12)
        )
        dialog.SetMinSize(dialog.FromDIP((480, 340)))
        dialog.SetSize(dialog.FromDIP((680, 580)))
        self.cancel.Bind(wx.EVT_BUTTON, self._cancel)
        dialog.Bind(wx.EVT_CLOSE, self._close)
        dialog.Bind(wx.EVT_CHAR_HOOK, self._key)
        self.notebook.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self._page_changed)

    def show_shortcuts(self) -> None:
        """Make shortcut validation errors and their editable field visible."""
        self.notebook.SetSelection(self.notebook.FindPage(self.shortcuts))
        self.hotkey.text.SetFocus()

    def _browse_mount_parent(self, event: wx.CommandEvent) -> None:
        _ = self.translation.gettext
        picker = wx.DirDialog(
            self.dialog,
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

    def queue_values(self) -> QueuePreferences:
        return QueuePreferences(
            self.pause_on_error.GetValue(), self.auto_resume.GetValue()
        )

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

    def load(self, settings: Settings) -> None:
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
        self.queue_baseline = settings.queue_preferences
        self.pause_on_error.SetValue(self.queue_baseline.pause_on_error)
        self.auto_resume.SetValue(self.queue_baseline.auto_resume)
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
        self.ok.Enable(self.available and not self.pending)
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

    def _cancel(self, event: wx.CommandEvent) -> None:
        if not self.pending:
            self.dialog.EndModal(wx.ID_CANCEL)

    def _close(self, event: wx.CloseEvent) -> None:
        if self.pending and event.CanVeto():
            event.Veto()
        elif self.dialog.IsModal():
            self.dialog.EndModal(wx.ID_CANCEL)
        else:
            event.Skip()

    def _key(self, event: wx.KeyEvent) -> None:
        if self.hotkey.key(event):
            return
        if not (self.pending and event.GetKeyCode() == wx.WXK_ESCAPE):
            event.Skip()
