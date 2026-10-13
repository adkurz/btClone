"""Native dependency/preferences views with selectable installation evidence."""

from collections.abc import Callable

import wx

from rclone_manager.domain.models import Language
from rclone_manager.infrastructure.localization import Translation


class MainFrame(wx.Frame):
    def __init__(self, translation: Translation, language: Language) -> None:
        _ = translation.gettext
        super().__init__(None, title=_("Rclone Manager"), size=(1000, 700))
        self.SetMinSize((760, 550))
        self.translation = translation
        self.notebook = wx.Notebook(self)
        self.dependencies = wx.Panel(self.notebook)
        self.activity = wx.Panel(self.notebook)
        self.preferences = wx.Panel(self.notebook)
        for panel, caption in (
            (self.dependencies, _("Dependencies")),
            (self.activity, _("Activity")),
            (self.preferences, _("Preferences")),
        ):
            self.notebook.AddPage(panel, caption)
        self._dependencies(_)
        self._activity(_)
        self._preferences(_, language)
        self.actions: dict[str, int] = {}
        menu_bar = wx.MenuBar()
        file_menu = wx.Menu()
        help_menu = wx.Menu()
        for key, caption in (
            ("refresh", _("Check &again\tF5")),
            ("browse", _("&Browse for rclone.exe...")),
            ("activity", _("&Activity\tCtrl+L")),
            ("preferences", _("&Preferences\tCtrl+,")),
            ("exit", _("E&xit\tAlt+F4")),
        ):
            item = file_menu.Append(wx.ID_ANY, caption)
            self.actions[key] = item.GetId()
        help_item = help_menu.Append(wx.ID_ANY, _("&Help\tF1"))
        self.actions["help"] = help_item.GetId()
        menu_bar.Append(file_menu, _("&File"))
        menu_bar.Append(help_menu, _("&Help"))
        self.SetMenuBar(menu_bar)
        self.SetAcceleratorTable(
            wx.AcceleratorTable(
                [
                    (wx.ACCEL_CTRL, ord("R"), self.actions["refresh"]),
                    (wx.ACCEL_NORMAL, wx.WXK_F5, self.actions["refresh"]),
                    (wx.ACCEL_CTRL, ord("L"), self.actions["activity"]),
                    (wx.ACCEL_CTRL, ord(","), self.actions["preferences"]),
                    (wx.ACCEL_NORMAL, wx.WXK_F1, self.actions["help"]),
                ]
            )
        )
        self.CreateStatusBar()
        self.SetStatusText(_("Ready"))
        self.rclone_list.SetFocus()

    def _dependencies(self, _: Callable[[str], str]) -> None:
        layout = wx.BoxSizer(wx.VERTICAL)
        heading = wx.StaticText(
            self.dependencies,
            label=_("Rclone candidates (select a row to review or use it)"),
        )
        layout.Add(heading, 0, wx.ALL, 8)
        self.rclone_list = wx.ListCtrl(
            self.dependencies, style=wx.LC_REPORT | wx.LC_SINGLE_SEL
        )
        for index, (label, width) in enumerate(
            ((_("Executable path"), 470), (_("Version"), 100), (_("State"), 210))
        ):
            self.rclone_list.InsertColumn(index, label, width=width)
        layout.Add(self.rclone_list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        layout.Add(
            wx.StaticText(
                self.dependencies, label=_("Selected rclone and check details")
            ),
            0,
            wx.ALL,
            8,
        )
        self.details = wx.TextCtrl(
            self.dependencies, style=wx.TE_MULTILINE | wx.TE_READONLY
        )
        layout.Add(self.details, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        layout.Add(
            wx.StaticText(self.dependencies, label=_("WinFsp installation")),
            0,
            wx.ALL,
            8,
        )
        self.winfsp = wx.TextCtrl(self.dependencies, style=wx.TE_READONLY)
        layout.Add(self.winfsp, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        explanation = wx.StaticText(
            self.dependencies,
            label=_(
                "WinFsp is required for mounting. Installation presence does not verify mount functionality."
            ),
        )
        explanation.Wrap(700)
        layout.Add(explanation, 0, wx.ALL, 8)
        row = wx.WrapSizer(wx.HORIZONTAL)
        self.buttons: dict[str, wx.Button] = {}
        for key, label in (
            ("browse", _("&Browse...")),
            ("select", _("&Use selected rclone")),
            ("refresh", _("&Check again")),
            ("rclone_help", _("Rclone instructions")),
            ("winfsp_help", _("WinFsp instructions")),
            ("install_rclone", _("Install rclone...")),
            ("install_winfsp", _("Install WinFsp...")),
            ("cancel_install", _("Cancel download")),
        ):
            button = wx.Button(self.dependencies, label=label)
            self.buttons[key] = button
            row.Add(button, 0, wx.ALL, 4)
        layout.Add(row, 0, wx.ALL, 4)
        layout.Add(
            wx.StaticText(
                self.dependencies, label=_("Installation progress and result")
            ),
            0,
            wx.LEFT | wx.RIGHT,
            8,
        )
        self.installation_status = wx.TextCtrl(
            self.dependencies, style=wx.TE_READONLY | wx.TE_MULTILINE, size=(-1, 70)
        )
        layout.Add(self.installation_status, 0, wx.EXPAND | wx.ALL, 8)
        self.buttons["cancel_install"].Disable()
        self.buttons["install_rclone"].Disable()
        self.buttons["install_winfsp"].Disable()
        self.dependencies.SetSizer(layout)

    def _activity(self, _: Callable[[str], str]) -> None:
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(
            wx.StaticText(
                self.activity,
                label=_("Recent activity (selectable; newest entries at the end)"),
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
        layout.Add(
            wx.StaticText(self.preferences, label=_("&Interface language")),
            0,
            wx.ALL,
            8,
        )
        self.language = wx.Choice(
            self.preferences, choices=[_("System default"), "English", "Deutsch"]
        )
        self.language.SetSelection(list(Language).index(language))
        layout.Add(self.language, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        notice = wx.StaticText(
            self.preferences,
            label=_(
                "Language changes apply after you close and reopen the application. It will not restart automatically."
            ),
        )
        notice.Wrap(700)
        layout.Add(notice, 0, wx.ALL, 8)
        self.save = wx.Button(self.preferences, label=_("&Save preferences"))
        layout.Add(self.save, 0, wx.ALL, 8)
        self.preferences.SetSizer(layout)

    def activate(self) -> None:
        if self.IsIconized():
            self.Iconize(False)
        self.Show()
        self.Raise()
        self.RequestUserAttention(wx.USER_ATTENTION_INFO)
