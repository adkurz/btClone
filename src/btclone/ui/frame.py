"""Native remote/mount workflows, overview, activity and preferences."""

from collections.abc import Callable

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.models import Language
from btclone.infrastructure.localization import Translation
from btclone.ui.dependencies_dialog import DependenciesDialog
from btclone.ui.mounts_panel import MountsPanel
from btclone.ui.remotes_panel import RemotesPanel
from btclone.ui.summary import Summary


class MainFrame(wx.Frame):
    def __init__(self, translation: Translation, language: Language) -> None:
        _ = translation.gettext
        super().__init__(None, title=_("btClone"), size=(820, 540))
        self.SetMinSize(self.FromDIP((640, 420)))
        self.SetSize(self.FromDIP((820, 540)))
        self.translation = translation
        self.notebook = wx.Notebook(self)
        self.overview = wx.Panel(self.notebook)
        self.activity = wx.Panel(self.notebook)
        self.preferences = scrolled.ScrolledPanel(self.notebook)
        for panel, caption in (
            (self.overview, _("Overview")),
            (self.activity, _("Activity")),
            (self.preferences, _("Preferences")),
        ):
            self.notebook.AddPage(panel, caption)
        self._overview(_)
        self.installation_window = DependenciesDialog(self, translation)
        self._activity(_)
        self._preferences(_, language)
        self.remotes = RemotesPanel(self.notebook, translation)
        self.notebook.InsertPage(0, self.remotes, _("Remotes"), select=True)
        self.mounts = MountsPanel(self.notebook, translation)
        self.notebook.InsertPage(1, self.mounts, _("Mounts"))
        self.actions: dict[str, int] = {}
        menu_bar = wx.MenuBar()
        file_menu = wx.Menu()
        help_menu = wx.Menu()
        tools_menu = wx.Menu()
        view_menu = wx.Menu()
        remote_menu = wx.Menu()
        mount_menu = wx.Menu()
        self.mount_captions = {
            "create": _("&Add mount...\tCtrl+M"),
            "edit": _("&Edit..."),
            "delete": _("&Remove..."),
            "start": _("&Mount"),
            "stop": _("&Unmount..."),
            "remount": _("Mount &again..."),
            "refresh": _("&Refresh root directory"),
            "open": _("Open in &Explorer"),
            "details": _("Mount &details..."),
            "resolve": _("Resolve &problem..."),
            "force": _("&Force stop..."),
            "cancel": _("Cancel &start"),
            "retry": _("Review and &retry..."),
            "automatic": _("Enable automatic &recovery..."),
            "disable": _("&Disable automatic recovery"),
        }
        for key, caption in self.mount_captions.items():
            self.actions["mount_" + key] = mount_menu.Append(wx.ID_ANY, caption).GetId()
        self.remote_captions = {
            "remote_create": _("&Add...\tCtrl+N"),
            "remote_edit": _("&Edit...\tCtrl+E"),
            "remote_test": _("&Test..."),
            "remote_authorize": _("Authorize &again..."),
            "remote_dependencies": _("Dependent re&motes..."),
            "remote_duplicate": _("D&uplicate..."),
            "remote_rename": _("&Rename...\tF2"),
            "remote_delete": _("&Remove..."),
            "remote_details": _("&Details..."),
            "remote_refresh": _("Re&load remotes"),
        }
        for key, caption in self.remote_captions.items():
            self.actions[key] = remote_menu.Append(wx.ID_ANY, caption).GetId()
        for menu, key, caption in (
            (file_menu, "exit", _("E&xit application\tCtrl+Q")),
            (view_menu, "hide", _("Hide to notification &area")),
            (tools_menu, "diagnostics", _("Export &support bundle...")),
            (help_menu, "desktop_help", _("Desktop and &recovery guidance...")),
            (tools_menu, "installations", _("&Installations...")),
            (tools_menu, "configuration", _("&Configuration...")),
            (tools_menu, "refresh", _("Check &again\tF5")),
            (tools_menu, "preferences", _("&Preferences\tCtrl+,")),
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
        menu_bar.Append(file_menu, _("&File"))
        menu_bar.Append(remote_menu, _("&Remote"))
        menu_bar.Append(mount_menu, _("&Mount"))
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
        self.remotes.table.SetFocus()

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
        self.rclone_status = Summary(self.overview, _("Rclone: checking..."))
        self.winfsp_status = Summary(self.overview, _("WinFsp: checking..."))
        self.installation_status = Summary(self.overview)
        for control in (
            self.rclone_status,
            self.winfsp_status,
            self.installation_status,
        ):
            layout.Add(control, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        notice = Summary(
            self.overview,
            _("Manage installed dependencies through Tools > Installations."),
        )
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, margin)
        self.summary_details = wx.Button(
            self.overview, label=_("Installation &details...")
        )
        layout.Add(self.summary_details, 0, wx.LEFT | wx.RIGHT, margin)
        self.config_status = Summary(
            self.overview,
            _("Use Tools > Configuration to select or create a configuration."),
        )
        layout.Add(self.config_status, 0, wx.EXPAND | wx.ALL, margin)
        layout.AddStretchSpacer()
        self.overview.SetSizer(layout)

    def set_installation_status(self, message: str) -> None:
        self.installation_status.set_text(message)
        self.installation_window.installation_status.set_text(message)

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

    def _preferences(self, _: Callable[[str], str], language: Language) -> None:
        layout = wx.BoxSizer(wx.VERTICAL)
        margin = self.FromDIP(16)
        layout.Add(
            wx.StaticText(self.preferences, label=_("&Interface language")),
            0,
            wx.ALL,
            margin,
        )
        self.language = wx.Choice(
            self.preferences, choices=[_("System default"), "English", "Deutsch"]
        )
        self.language.SetSelection(list(Language).index(language))
        self.language.SetMinSize(self.FromDIP((220, -1)))
        layout.Add(self.language, 0, wx.LEFT | wx.RIGHT, margin)
        notice = Summary(
            self.preferences,
            _(
                "Language changes apply after you exit and restart the application. Hiding the window does not restart it. It will not restart automatically."
            ),
        )
        layout.Add(notice, 0, wx.EXPAND | wx.ALL, margin)
        self.login_startup = wx.CheckBox(
            self.preferences, label=_("Start btClone at Windows &login")
        )
        layout.Add(self.login_startup, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        self.close_to_tray = wx.CheckBox(
            self.preferences, label=_("&Close window to notification area")
        )
        layout.Add(self.close_to_tray, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
        self.desktop_status = Summary(
            self.preferences,
            _(
                "Hiding keeps mounts and supervision running. Exit application stops mounts safely or lets you cancel. Login startup opens in the notification area when available; choose automount separately in each profile."
            ),
        )
        layout.Add(self.desktop_status, 0, wx.EXPAND | wx.ALL, margin)
        self.save = wx.Button(self.preferences, label=_("&Save preferences"))
        layout.Add(self.save, 0, wx.ALL, margin)
        self.preferences.SetSizer(layout)
        self.preferences.SetupScrolling(scroll_x=False)

    def activate(self) -> None:
        if self.IsIconized():
            self.Iconize(False)
        self.Show()
        self.Raise()
        self.RequestUserAttention(wx.USER_ATTENTION_INFO)
