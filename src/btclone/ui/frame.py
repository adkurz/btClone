"""Native remote/mount workflows, overview, activity and preferences."""

import sys
from collections.abc import Callable
from threading import Thread
from typing import Literal

import wx
import wx.adv

from btclone.infrastructure.documentation import (
    Document,
    documentation_directory,
    open_document,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.dependencies_dialog import DependenciesDialog
from btclone.ui.dialogs import show_details
from btclone.ui.live_region import LiveRegion
from btclone.ui.mounts_panel import MountsPanel
from btclone.ui.preferences_dialog import PreferencesDialog
from btclone.ui.remotes_panel import RemotesPanel
from btclone.ui.transfer_progress import TransferProgressPanel
from btclone.ui.transfer_queue_panel import TransferQueuePanel
from btclone.ui.transfers_panel import TransferHistoryPanel, TransferProfilesPanel


class _AboutLabels(wx.ModalDialogHook):
    """Label the standard About box before wx shows its first modal window."""

    def __init__(self, parent: wx.Window) -> None:
        super().__init__()
        self._parent: wx.Window | None = parent

    def Enter(self, dialog: wx.Dialog) -> int:
        if self._parent is not None and dialog.GetParent() is self._parent:
            self._parent = None  # Ignore any nested dialogs.
            for panel in dialog.GetChildren():
                for pane in panel.GetChildren():
                    if not isinstance(pane, wx.CollapsiblePane):
                        continue
                    for field in pane.GetPane().GetChildren():
                        if isinstance(field, wx.TextCtrl) and not field.IsEditable():
                            field.SetAccessibleName(pane.GetLabelText())
        return wx.ID_NONE


class MainFrame(wx.Frame):
    def __init__(
        self, translation: Translation, language: str, *, version: str | None = None
    ) -> None:
        _ = translation.gettext
        super().__init__(None, title=_("btClone"), size=(820, 540))
        self.SetMinSize(self.FromDIP((640, 420)))
        self.SetSize(self.FromDIP((820, 540)))
        self.translation = translation
        self.version = version
        content = wx.Panel(self)
        self.notebook = wx.Notebook(content)
        self.overview = wx.Panel(self.notebook)
        self.activity = wx.Panel(self.notebook)
        for panel, caption in (
            (self.overview, _("Overview")),
            (self.activity, _("Activity (Ctrl+L)")),
        ):
            self.notebook.AddPage(panel, caption)
        self._overview(_)
        self.installation_window = DependenciesDialog(self, translation)
        self._activity(_)
        self.preferences_window = PreferencesDialog(self, translation, language)
        self.remotes = RemotesPanel(self.notebook, translation)
        self.notebook.InsertPage(0, self.remotes, _("Remotes"), select=True)
        self.mounts = MountsPanel(self.notebook, translation)
        self.notebook.InsertPage(1, self.mounts, _("Mounts"))
        self.transfers = TransferProfilesPanel(self.notebook, translation)
        self.notebook.InsertPage(2, self.transfers, _("Transfer profiles"))
        self.transfer_queue = TransferQueuePanel(self.notebook, translation)
        self.notebook.InsertPage(3, self.transfer_queue, _("Queue"))
        self.transfer_history = TransferHistoryPanel(self.notebook, translation)
        self.notebook.InsertPage(4, self.transfer_history, _("Transfer history"))
        self.transfer_progress = TransferProgressPanel(
            content, translation, return_focus=self.notebook
        )
        self.dialog_preparation = LiveRegion(content)
        self._pending_dialogs: set[str] = set()
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(self.dialog_preparation, 0, wx.EXPAND | wx.ALL, self.FromDIP(6))
        layout.Add(self.notebook, 1, wx.EXPAND)
        layout.Add(self.transfer_progress, 0, wx.EXPAND | wx.ALL, self.FromDIP(6))
        content.SetSizer(layout)
        # Keep the ID reserved for the shortcut, which has no menu item.
        self._activity_id = wx.NewIdRef()
        self.actions: dict[str, int] = {"activity": int(self._activity_id)}
        menu_bar = wx.MenuBar()
        file_menu = wx.Menu()
        self.new_menu = wx.Menu()
        file_menu.AppendSubMenu(self.new_menu, _("&New"))
        for key, caption in (
            ("remote_create", _("&Remote...\tCtrl+N")),
            ("mount_create", _("&Mount...\tCtrl+M")),
            ("transfer_create", _("&Transfer profile...\tCtrl+T")),
            ("transfer_temporary", _("Tem&porary transfer...\tCtrl+Shift+T")),
        ):
            self.actions[key] = self.new_menu.Append(wx.ID_ANY, caption).GetId()
        help_menu = wx.Menu()
        manual_item = help_menu.Append(wx.ID_ANY, _("View user &manual\tF1"))
        self.actions["manual"] = manual_item.GetId()
        self.Bind(wx.EVT_MENU, self.open_user_manual, manual_item)
        changelog_item = help_menu.Append(wx.ID_ANY, _("View &changelog"))
        self.actions["changelog"] = changelog_item.GetId()
        self.Bind(
            wx.EVT_MENU, lambda event: self._open_document("changelog"), changelog_item
        )
        help_menu.AppendSeparator()
        tools_menu = wx.Menu()
        for menu, key, caption in (
            (file_menu, "hide", _("Hide to notification a&rea")),
            (file_menu, "exit", _("E&xit application\tCtrl+Q")),
            (tools_menu, "installations", _("&Installations...")),
            (tools_menu, "configuration", _("Con&figuration...")),
            (tools_menu, "preferences", _("&Preferences...\tCtrl+,")),
        ):
            item = menu.Append(wx.ID_ANY, caption)
            self.actions[key] = item.GetId()
        for key, caption in (
            ("rclone_help", _("Rclone instructions")),
            ("winfsp_help", _("WinFsp instructions")),
        ):
            item = help_menu.Append(wx.ID_ANY, caption)
            self.actions[key] = item.GetId()
        help_menu.AppendSeparator()
        about_item = help_menu.Append(wx.ID_ABOUT, _("&About"))
        self.actions["about"] = about_item.GetId()
        self.Bind(wx.EVT_MENU, self._show_about, about_item)
        menu_bar.Append(file_menu, _("&File"))
        menu_bar.Append(tools_menu, _("&Tools"))
        menu_bar.Append(help_menu, _("&Help"))
        self.SetMenuBar(menu_bar)
        shortcuts = [
            (wx.ACCEL_CTRL, ord("Q"), self.actions["exit"]),
            (wx.ACCEL_CTRL, ord("L"), self.actions["activity"]),
            (wx.ACCEL_CTRL, ord(","), self.actions["preferences"]),
            (wx.ACCEL_NORMAL, wx.WXK_F1, self.actions["manual"]),
            (wx.ACCEL_CTRL, ord("N"), self.actions["remote_create"]),
            (wx.ACCEL_CTRL, ord("M"), self.actions["mount_create"]),
            (wx.ACCEL_CTRL, ord("T"), self.actions["transfer_create"]),
            (
                wx.ACCEL_CTRL | wx.ACCEL_SHIFT,
                ord("T"),
                self.actions["transfer_temporary"],
            ),
        ]
        mnemonic = self.transfer_progress.mnemonic
        if mnemonic.isascii() and mnemonic.isalpha():
            # Windows does not move focus into the nested static box on its own.
            self._transfer_progress_id = wx.NewIdRef()
            shortcuts.append(
                (wx.ACCEL_ALT, ord(mnemonic.upper()), self._transfer_progress_id)
            )
            self.Bind(
                wx.EVT_MENU,
                self.transfer_progress.focus_metrics,
                id=self._transfer_progress_id,
            )
        self.SetAcceleratorTable(wx.AcceleratorTable(shortcuts))
        self.CreateStatusBar()
        self.Bind(wx.EVT_CHAR_HOOK, self._editing_key)
        self.SetStatusText(_("Ready"))
        self._initial_focus_pending = True

    def dialog_preparing(self, action: str) -> bool:
        """Report whether the action already has an accepted preparation."""
        return action in self._pending_dialogs

    def set_dialog_preparation(self, action: str, pending: bool) -> None:
        """Share one visible and spoken status across pending dialog requests."""
        if pending:
            self._pending_dialogs.add(action)
        else:
            self._pending_dialogs.discard(action)
        _ = self.translation.gettext
        self.dialog_preparation.set_text(
            _("Please wait...") if self._pending_dialogs else ""
        )

    def _show_about(self, event: wx.CommandEvent) -> None:
        _ = self.translation.gettext
        info = wx.adv.AboutDialogInfo()
        info.SetName("btClone")
        info.SetVersion(self.version or _("Unknown"))
        info.AddDeveloper("Adrian Kurz")
        info.SetCopyright("Copyright (c) 2026 Adrian Kurz.")
        info.SetLicense(_("MIT License"))
        # AboutBox creates and shows its dialog internally.
        labels = _AboutLabels(self)
        labels.Register()
        try:
            wx.adv.AboutBox(info, self)
        finally:
            labels.Unregister()

    def open_user_manual(self, event: wx.CommandEvent) -> None:
        """Open the localized manual from the menu or a window accelerator."""
        self._open_document("manual")

    def _open_document(self, document: Document) -> None:
        menu = self.GetMenuBar()
        if not menu.IsEnabled(self.actions[document]):
            return
        self._enable_documents(False)
        language = self.translation.ui_language

        def launch() -> None:
            try:
                open_document(documentation_directory(), document, language)
            except OSError:
                wx.CallAfter(self._document_opened, document, False)
            else:
                wx.CallAfter(self._document_opened, document, True)

        Thread(target=launch, name="documentation", daemon=True).start()

    def _enable_documents(self, enabled: bool) -> None:
        menu = self.GetMenuBar()
        for key in ("manual", "changelog"):
            menu.Enable(self.actions[key], enabled)

    def _document_opened(self, document: Document, opened: bool) -> None:
        if not self or self.IsBeingDeleted():
            return
        self._enable_documents(True)
        if opened:
            return
        _ = self.translation.gettext
        if document == "manual":
            title = _("User manual")
            message = _(
                "The user manual could not be opened. Check that the application folder is complete and that Windows can open HTML files."
            )
        else:
            title = _("Changelog")
            message = _(
                "The changelog could not be opened. Check that the application folder is complete and that Windows can open HTML files."
            )
        if not getattr(sys, "frozen", False):
            message += "\n\n" + _(
                "When running from source, generate the HTML files from the repository root with %(command)s."
            ) % {"command": "uv run --locked scripts/build_documentation.py"}
        show_details(self, title, message)

    def _editing_key(self, event: wx.KeyEvent) -> None:
        focus = wx.Window.FindFocus()
        if isinstance(focus, (wx.TextCtrl, wx.ComboBox)) and (
            event.ControlDown() and event.GetKeyCode() in (ord("N"), ord("M"))
        ):
            # Handle the hook before frame accelerators, while allowing the
            # native editor's normal key events to follow.
            event.DoAllowNextEvent()
        else:
            event.Skip()

    def _overview(self, _: Callable[[str], str]) -> None:
        layout = wx.BoxSizer(wx.VERTICAL)
        margin = self.FromDIP(16)
        heading = wx.StaticText(self.overview, label=_("Installation status"))
        heading.SetFont(heading.GetFont().Bold())
        layout.Add(heading, 0, wx.ALL, margin)
        self._overview_sections = {
            "rclone": _("Rclone: checking..."),
            "winfsp": _("WinFsp: checking..."),
            "guidance": "",
            "configuration": _(
                "Use Tools > Configuration to select or create a configuration."
            ),
        }
        self.overview_text = wx.TextCtrl(
            self.overview,
            value="\n\n".join(filter(None, self._overview_sections.values())),
            style=wx.TE_MULTILINE | wx.TE_READONLY,
        )
        layout.Add(
            self.overview_text, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, margin
        )
        self.summary_details = wx.Button(
            self.overview, label=_("Installation &details...")
        )
        layout.Add(self.summary_details, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        self.overview.SetSizer(layout)

    def set_overview_status(
        self,
        section: Literal["rclone", "winfsp", "guidance", "configuration"],
        text: str,
    ) -> None:
        """Update reviewable status without moving focus or emitting edit events."""
        if self._overview_sections[section] == text:
            return
        self._overview_sections[section] = text
        selection = self.overview_text.GetSelection()
        self.overview_text.ChangeValue(
            "\n\n".join(filter(None, self._overview_sections.values()))
        )
        length = self.overview_text.GetLastPosition()
        self.overview_text.SetSelection(
            *(min(position, length) for position in selection)
        )

    def _activity(self, _: Callable[[str], str]) -> None:
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(
            wx.StaticText(
                self.activity,
                label=_("Recent activity (newest entries at the end)"),
            ),
            0,
            wx.ALL,
            8,
        )
        self.activity_text = wx.TextCtrl(
            self.activity, style=wx.TE_MULTILINE | wx.TE_READONLY
        )
        layout.Add(self.activity_text, 1, wx.EXPAND | wx.ALL, 8)
        self.activity.SetSizer(layout)

    def Show(self, show: bool = True) -> bool:
        changed = super().Show(show)
        # SetFocus can activate a hidden frame. On Windows EVT_SHOW arrives
        # before the native window is visible, so wait for Show to return.
        if changed and show and self._initial_focus_pending:
            self._initial_focus_pending = False
            self.remotes.table.SetFocus()
        return changed

    def activate(self) -> None:
        if self.IsIconized():
            self.Iconize(False)
        self.Show()
        self.Raise()
        self.RequestUserAttention(wx.USER_ATTENTION_INFO)
