"""Native remote list; row indices resolve only into immutable service identities."""

import wx

from rclone_manager.domain.remotes import ConnectionResult, Remote
from rclone_manager.infrastructure.localization import Translation
from rclone_manager.ui.remote_text import connection_text
from rclone_manager.ui.summary import Summary


class RemotesPanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self.translation = translation
        _ = translation.gettext
        self.rows: tuple[Remote, ...] = ()
        self.tests: dict[str, ConnectionResult] = {}
        layout = wx.BoxSizer(wx.VERTICAL)
        self.status = Summary(
            self,
            _(
                "Select a ready configuration through Tools > Configuration, then reload remotes."
            ),
        )
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 12)
        layout.Add(
            wx.StaticText(self, label=_("&Remotes in the active configuration")),
            0,
            wx.LEFT | wx.RIGHT,
            12,
        )
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, (label, width) in enumerate(
            (
                (_("Name"), 180),
                (_("Backend"), 160),
                (_("Validation"), 210),
                (_("Content encryption"), 160),
                (_("Notes"), 240),
            )
        ):
            self.table.InsertColumn(i, label, width=width)
        layout.Add(self.table, 1, wx.EXPAND | wx.ALL, 12)
        self.buttons: dict[str, wx.Button] = {}
        actions = wx.BoxSizer(wx.HORIZONTAL)
        for key, label in (
            ("create", _("&Add connection...")),
            ("actions", _("&Actions...")),
            ("details", _("&Details...")),
            ("refresh", _("&Reload remotes")),
        ):
            button = wx.Button(self, label=label)
            self.buttons[key] = button
            actions.Add(button, 0, wx.RIGHT, 8)
        layout.Add(actions, 0, wx.ALL, 12)
        self.SetSizer(layout)

    def selected(self) -> Remote | None:
        row = self.table.GetFirstSelected()
        if row < 0:
            return None
        identity = self.table.GetItemData(row)
        return self.rows[identity] if 0 <= identity < len(self.rows) else None

    def render(self, rows: tuple[Remote, ...]) -> None:
        _ = self.translation.gettext
        previous = self.selected()
        self.rows = rows
        self.table.DeleteAllItems()
        for i, remote in enumerate(rows):
            self.table.InsertItem(i, remote.name)
            self.table.SetItemData(i, i)
            self.table.SetItem(i, 1, remote.backend)
            tested = self.tests.get(remote.remote_id)
            valid = bool(tested and tested.remote.revision == remote.revision)
            self.table.SetItem(
                i,
                2,
                _("Test result available")
                if valid
                else _("Not tested for this configuration revision"),
            )
            self.table.SetItem(
                i,
                3,
                _("Crypt")
                if remote.backend == "crypt"
                else _("None / upstream unknown"),
            )
            self.table.SetItem(
                i, 4, _("Configuration definition; no cloud data is removed by CRUD.")
            )
            if previous and previous.remote_id == remote.remote_id:
                self.table.Select(i)
                self.table.Focus(i)
        self.Layout()

    def tested(self, result: ConnectionResult) -> None:
        self.tests[result.remote.remote_id] = result
        if len(self.tests) > 200:
            self.tests.pop(next(iter(self.tests)))
        self.status.set_text(connection_text(result.state, self.translation.gettext))
        self.render(self.rows)
