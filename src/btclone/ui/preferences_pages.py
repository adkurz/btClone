"""Native, scrollable page factories for the wx preferences editor."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx
from wx.lib.scrolledpanel import ScrolledPanel

from btclone.ui.hotkey_input import HotkeyInput
from btclone.ui.summary import Summary

if TYPE_CHECKING:
    from btclone.ui.preferences_dialog import PreferencesView


def _create_panel(
    parent: wx.Window, caption: str, build: Callable[[ScrolledPanel], None]
) -> ScrolledPanel:
    """Keep scrolling and the accessible page name in sync with both page types."""
    panel = ScrolledPanel(parent)
    panel.SetAccessible(_PropertyPageAccessible(panel, caption))
    build(panel)
    panel.SetupScrolling(scroll_x=False)
    return panel


class GeneralPage(wx.StockPreferencesPage):
    """Use wx's localized General title and platform-provided icon."""

    def __init__(self, build: Callable[[ScrolledPanel], None]) -> None:
        super().__init__(wx.StockPreferencesPage.Kind_General)
        self._build = build

    def CreateWindow(self, parent: wx.Window) -> wx.Window:
        return _create_panel(parent, self.GetName(), self._build)


class PreferencesPage(wx.PreferencesPage):
    """Use an application-defined caption for pages without a stock equivalent."""

    def __init__(self, name: str, build: Callable[[ScrolledPanel], None]) -> None:
        super().__init__()
        self._name = name
        self._build = build

    def GetName(self) -> str:
        return self._name

    def CreateWindow(self, parent: wx.Window) -> wx.Window:
        return _create_panel(parent, self.GetName(), self._build)


def general(view: PreferencesView, panel: ScrolledPanel) -> None:
    _ = view.translation.gettext
    margin = panel.FromDIP(12)
    view.panel = panel
    content = wx.BoxSizer(wx.VERTICAL)
    content.Add(
        wx.StaticText(panel, label=_("&Interface language")),
        0,
        wx.ALL,
        margin,
    )
    view.language = wx.Choice(panel)
    view.language.SetMinSize(panel.FromDIP((220, -1)))
    content.Add(view.language, 0, wx.LEFT | wx.RIGHT, margin)
    notice = Summary(
        panel,
        _(
            "Language changes apply after you exit and restart the application. Hiding the window does not restart it. It will not restart automatically."
        ),
    )
    content.Add(notice, 0, wx.EXPAND | wx.ALL, margin)
    content.Add(
        wx.StaticText(panel, label=_("&Size display unit")),
        0,
        wx.LEFT | wx.RIGHT | wx.BOTTOM,
        margin,
    )
    view.size_unit = wx.Choice(
        panel,
        choices=[_("Standard (automatic)"), _("Bytes"), "KB", "MB", "GB"],
    )
    view.size_unit.SetMinSize(panel.FromDIP((220, -1)))
    content.Add(view.size_unit, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
    view.close_to_tray = wx.CheckBox(
        panel, label=_("Close window to &notification area")
    )
    content.Add(view.close_to_tray, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
    content.Add(
        wx.StaticText(panel, label=_("Notifications for &mounts and transfers")),
        0,
        wx.ALL,
        margin,
    )
    view.notifications = wx.Choice(
        panel,
        choices=[
            _("Errors only"),
            _("Completion and errors"),
            _("Quiet — status and history only"),
        ],
    )
    content.Add(view.notifications, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
    view.desktop_status = Summary(panel)
    content.Add(view.desktop_status, 0, wx.EXPAND | wx.ALL, margin)
    panel.SetSizer(content)


def design(view: PreferencesView, panel: ScrolledPanel) -> None:
    _ = view.translation.gettext
    margin = panel.FromDIP(12)
    view.design = panel
    design_content = wx.BoxSizer(wx.VERTICAL)
    view.appearance = wx.RadioBox(
        panel,
        label=_("Appeara&nce"),
        choices=[_("Use &system setting"), _("&Light"), _("&Dark")],
        majorDimension=1,
        style=wx.RA_SPECIFY_COLS,
    )
    design_content.Add(view.appearance, 0, wx.EXPAND | wx.ALL, margin)
    view.appearance_notice = Summary(
        panel,
        _(
            "Appearance changes apply after you exit and restart btClone. Hiding the window does not restart it. It will not restart automatically."
        ),
    )
    design_content.Add(view.appearance_notice, 0, wx.EXPAND | wx.ALL, margin)
    panel.SetSizer(design_content)


def mounts(view: PreferencesView, panel: ScrolledPanel) -> None:
    _ = view.translation.gettext
    margin = panel.FromDIP(12)
    view.mounts = panel
    mounts_content = wx.BoxSizer(wx.VERTICAL)
    mounts_content.Add(
        wx.StaticText(panel, label=_("Default &parent folder")),
        0,
        wx.ALL,
        margin,
    )
    view.default_mount_parent = wx.TextCtrl(panel)
    mounts_content.Add(
        view.default_mount_parent, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin
    )
    view.browse_mount_parent = wx.Button(panel, label=_("Choose parent &folder..."))
    mounts_content.Add(view.browse_mount_parent, 0, wx.ALL, margin)
    mounts_content.Add(
        Summary(
            panel,
            _(
                "New folder mounts use this parent folder as a suggestion. Leave it empty to start with a blank field."
            ),
        ),
        0,
        wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
        margin,
    )
    panel.SetSizer(mounts_content)
    view.browse_mount_parent.Bind(wx.EVT_BUTTON, view._browse_mount_parent)


def transfers(view: PreferencesView, panel: ScrolledPanel) -> None:
    _ = view.translation.gettext
    margin = panel.FromDIP(12)
    view.transfers = panel
    limits = wx.BoxSizer(wx.VERTICAL)
    limits.Add(
        wx.StaticText(panel, label=_("Maximum simultaneous transfer &jobs")),
        0,
        wx.ALL,
        margin,
    )
    view.jobs = wx.Choice(panel, choices=[str(n) for n in range(1, 9)])
    limits.Add(view.jobs, 0, wx.LEFT | wx.RIGHT, margin)
    limits.Add(
        wx.StaticText(
            panel,
            label=_("Total &bandwidth in bytes per second (0 = unlimited)"),
        ),
        0,
        wx.ALL,
        margin,
    )
    view.bandwidth = wx.TextCtrl(panel, value="0")
    limits.Add(view.bandwidth, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, margin)
    limits.Add(
        Summary(
            panel,
            _(
                "The limit is divided equally between the configured jobs. Unused shares stay reserved. Lower profile limits still apply. Changes take effect after all active transfers finish. Mounts are unaffected."
            ),
        ),
        0,
        wx.EXPAND | wx.ALL,
        margin,
    )
    view.pause_on_error = wx.CheckBox(panel, label=_("Pause the queue if a job fails"))
    view.auto_resume = wx.CheckBox(
        panel,
        label=_("Automatically resume a running queue when btClone starts"),
    )
    for control in (view.pause_on_error, view.auto_resume):
        limits.Add(control, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, margin)
    panel.SetSizer(limits)


def keyboard(view: PreferencesView, panel: ScrolledPanel) -> None:
    _ = view.translation.gettext
    margin = panel.FromDIP(12)
    view.shortcuts = panel
    shortcuts_content = wx.BoxSizer(wx.VERTICAL)
    view.hotkey = HotkeyInput(view, panel, shortcuts_content, _, margin)
    panel.SetSizer(shortcuts_content)


class _PropertyPageAccessible(wx.Accessible):
    """Expose the tab caption and page role while keeping native child semantics."""

    def __init__(self, panel: ScrolledPanel, caption: str) -> None:
        super().__init__(panel)
        self._caption = caption

    def GetName(self, childId: int) -> tuple[wx.AccStatus, str]:
        if childId == wx.ACC_SELF:
            return wx.ACC_OK, self._caption
        return super().GetName(childId)

    def GetRole(self, childId: int) -> tuple[wx.AccStatus, wx.AccRole]:
        if childId == wx.ACC_SELF:
            return wx.ACC_OK, wx.ROLE_SYSTEM_PROPERTYPAGE
        return super().GetRole(childId)
