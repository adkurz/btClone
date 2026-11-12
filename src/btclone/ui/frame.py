"""Native remote/mount workflows, overview, activity and preferences."""

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import wx

from btclone.infrastructure.documentation import open_document
from btclone.infrastructure.localization import Translation
from btclone.ui.dependencies_dialog import DependenciesDialog
from btclone.ui.dialogs import show_details
from btclone.ui.mounts_panel import MountsPanel
from btclone.ui.preferences_dialog import PreferencesDialog
from btclone.ui.remotes_panel import RemotesPanel
from btclone.ui.transfers_panel import TransferHistoryPanel, TransferProfilesPanel


class MainFrame(wx.Frame):
    def __init__(self, translation: Translation, language: str) -> None:
        _ = translation.gettext
        super().__init__(None, title=_("btClone"), size=(820, 540))
        self.SetMinSize(self.FromDIP((640, 420)))
        self.SetSize(self.FromDIP((820, 540)))
        self.translation = translation
        self.notebook = wx.Notebook(self)
        self.overview = wx.Panel(self.notebook)
        self.activity = wx.Panel(self.notebook)
        for panel, caption in (
            (self.overview, _("Overview")),
            (self.activity, _("Activity")),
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
        self.transfer_history = TransferHistoryPanel(self.notebook, translation)
        self.notebook.InsertPage(3, self.transfer_history, _("Transfer history"))
        self.actions: dict[str, int] = {}
        menu_bar = wx.MenuBar()
        file_menu = wx.Menu()
        help_menu = wx.Menu()
        tools_menu = wx.Menu()
        view_menu = wx.Menu()
        remote_menu = wx.Menu()
        mount_menu = self.mount_menu = wx.Menu()
        transfer_menu = wx.Menu()
        self.transfer_captions = {
            "create": _("&Add transfer..."),
            "edit": _("&Edit..."),
            "delete": _("&Remove..."),
            "start": _("Review and &start..."),
            "resync": _("&Initialize / resync Bisync..."),
            "cancel": _("&Cancel transfer"),
            "details": _("Transfer &details..."),
            "schedule": _("Sc&hedule..."),
        }
        for key, caption in self.transfer_captions.items():
            self.actions["transfer_" + key] = transfer_menu.Append(
                wx.ID_ANY, caption
            ).GetId()
        self.transfer_run_details_caption = _("Run detai&ls...")
        self.actions["transfer_run_details"] = transfer_menu.Append(
            wx.ID_ANY, self.transfer_run_details_caption
        ).GetId()
        self.mount_captions = {
            "create": _("&Add mount...\tCtrl+M"),
            "edit": _("&Edit..."),
            "delete": _("&Remove..."),
            "start": _("&Mount"),
            "stop": _("&Unmount..."),
            "remount": _("Mount a&gain..."),
            "refresh": _("Refresh root dire&ctory"),
            "vfs": _("VFS &queue and capabilities..."),
            "forget": _("Forget d&irectory metadata..."),
            "open": _("Open in E&xplorer"),
            "details": _("Mount &details..."),
            "resolve": _("Resolve &problem..."),
            "force": _("&Force stop..."),
            "cancel": _("Cancel &start"),
            "cancel_stop": _("Ca&ncel unmount"),
            "automatic": _("Enable automatic rec&overy..."),
            "disable": _("Disable au&tomatic recovery"),
        }
        for key, caption in self.mount_captions.items():
            self.actions["mount_" + key] = mount_menu.Append(wx.ID_ANY, caption).GetId()
        # Keep the item and its automatic ID alive while detached from the menu.
        self.mount_problem_item = mount_menu.FindItemById(self.actions["mount_resolve"])
        self.remote_captions = {
            "remote_create": _("&Add...\tCtrl+N"),
            "remote_edit": _("&Edit...\tCtrl+E"),
            "remote_test": _("&Test..."),
            "remote_trust": _("Trust SSH &host key..."),
            "remote_authorize": _("Authori&ze again..."),
            "remote_dependencies": _("Dependent re&motes..."),
            "remote_duplicate": _("D&uplicate..."),
            "remote_rename": _("Re&name...\tF2"),
            "remote_delete": _("&Remove..."),
            "remote_details": _("&Details..."),
            "remote_refresh": _("Re&load remotes"),
        }
        for key, caption in self.remote_captions.items():
            self.actions[key] = remote_menu.Append(wx.ID_ANY, caption).GetId()
        for menu, key, caption in (
            (file_menu, "exit", _("E&xit application\tCtrl+Q")),
            (view_menu, "hide", _("Hide to notification a&rea")),
            (tools_menu, "installations", _("&Installations...")),
            (tools_menu, "configuration", _("Con&figuration...")),
            (tools_menu, "refresh", _("Check &again\tF5")),
            (tools_menu, "preferences", _("&Preferences...\tCtrl+,")),
            (view_menu, "activity", _("&Activity\tCtrl+L")),
            (view_menu, "details", _("Installation &details...")),
        ):
            item = menu.Append(wx.ID_ANY, caption)
            self.actions[key] = item.GetId()
        for key, caption in (
            ("rclone_help", _("Rclone instructions")),
            ("winfsp_help", _("WinFsp instructions")),
        ):
            item = help_menu.Append(wx.ID_ANY, caption)
            self.actions[key] = item.GetId()
        help_item = help_menu.Append(wx.ID_ANY, _("&Help\tF1"))
        self.actions["help"] = help_item.GetId()
        if getattr(sys, "frozen", False):
            manual_item = help_menu.Append(wx.ID_ANY, _("User &manual"))
            self.Bind(
                wx.EVT_MENU, lambda event: self._open_document("manual"), manual_item
            )
            changelog_item = help_menu.Append(wx.ID_ANY, _("View &changelog"))
            self.Bind(
                wx.EVT_MENU,
                lambda event: self._open_document("changelog"),
                changelog_item,
            )
        menu_bar.Append(file_menu, _("&File"))
        menu_bar.Append(remote_menu, _("&Remote"))
        menu_bar.Append(mount_menu, _("&Mount"))
        menu_bar.Append(transfer_menu, _("Tra&nsfer"))
        menu_bar.Append(view_menu, _("&View"))
        menu_bar.Append(tools_menu, _("&Tools"))
        menu_bar.Append(help_menu, _("&Help"))
        self.SetMenuBar(menu_bar)
        self.SetAcceleratorTable(
            wx.AcceleratorTable(
                [
                    (wx.ACCEL_CTRL, ord("Q"), self.actions["exit"]),
                    (wx.ACCEL_CTRL, ord("R"), self.actions["refresh"]),
                    (wx.ACCEL_NORMAL, wx.WXK_F5, self.actions["refresh"]),
                    (wx.ACCEL_CTRL, ord("L"), self.actions["activity"]),
                    (wx.ACCEL_CTRL, ord(","), self.actions["preferences"]),
                    (wx.ACCEL_NORMAL, wx.WXK_F1, self.actions["help"]),
                    (wx.ACCEL_CTRL, ord("N"), self.actions["remote_create"]),
                    (wx.ACCEL_CTRL, ord("E"), self.actions["remote_edit"]),
                    (wx.ACCEL_NORMAL, wx.WXK_F2, self.actions["remote_rename"]),
                    (wx.ACCEL_CTRL, ord("M"), self.actions["mount_create"]),
                ]
            )
        )
        self.CreateStatusBar()
        self.Bind(wx.EVT_CHAR_HOOK, self._editing_key)
        self.SetStatusText(_("Ready"))
        self._initial_focus_pending = True

    def _open_document(self, document: Literal["manual", "changelog"]) -> None:
        _ = self.translation.gettext
        try:
            open_document(
                Path(sys._MEIPASS) / "docs", document, self.translation.ui_language
            )
        except OSError:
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
            show_details(self, title, message)

    def _editing_key(self, event: wx.KeyEvent) -> None:
        focus = wx.Window.FindFocus()
        if isinstance(focus, (wx.TextCtrl, wx.ComboBox)) and (
            event.GetKeyCode() == wx.WXK_F2
            or (
                event.ControlDown()
                and event.GetKeyCode() in (ord("E"), ord("N"), ord("R"), ord("M"))
            )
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
