"""Native remote list; row indices resolve only into immutable service identities."""

import wx

from btclone.domain.remotes import ConnectionResult, Remote
from btclone.infrastructure.localization import Translation
from btclone.ui.name_order import name_order
from btclone.ui.remote_text import connection_status
from btclone.ui.summary import Summary


class RemotesPanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self.translation = translation
        _ = translation.gettext
        self.rows: tuple[Remote, ...] = ()
        self.tests: dict[str, ConnectionResult] = {}
        self._name_width: int | None = None
        layout = wx.BoxSizer(wx.VERTICAL)
        self.status = Summary(self, _("Configuration has not been checked yet."))
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 12)
        self.configuration_action = wx.Button(self)
        self.configuration_action.Hide()
        layout.Add(self.configuration_action, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
        layout.Add(
            wx.StaticText(self, label=_("Remotes in the active &configuration")),
            0,
            wx.LEFT | wx.RIGHT,
            12,
        )
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, (label, width) in enumerate(
            (
                (_("Name"), 180),
                (_("Backend"), 160),
                (_("Validation"), 280),
                (_("Content encryption"), 240),
            )
        ):
            self.table.InsertColumn(i, label, width=width)
        # Populate and focus the native item before the frame can show the list.
        self.show_message(_("Loading remotes ..."))
        layout.Add(self.table, 1, wx.EXPAND | wx.ALL, 12)
        self.buttons: dict[str, wx.Button] = {}
        actions = wx.BoxSizer(wx.HORIZONTAL)
        for key, label in (
            ("create", _("&Add remote...")),
            ("details", _("&Details...")),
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

    def show_message(self, message: str) -> None:
        """Put a keyboard-readable status in the list without a remote identity."""
        if (
            not self.rows
            and self.table.GetItemCount()
            and self.table.GetItemText(0) == message
        ):
            return
        self.rows = ()
        self.table.DeleteAllItems()
        index = self.table.InsertItem(0, message)
        if self._name_width is None:
            self._name_width = self.table.GetColumnWidth(0)
        text_width = self.table.GetTextExtent(message).width
        self.table.SetColumnWidth(
            0, max(self._name_width, text_width + self.FromDIP(24))
        )
        # A new native item can receive a focus event even when the old text
        # occupied the same row and already had focus.
        self.table.Select(index)
        self.table.Focus(index)

    def show_load_error(self) -> None:
        self.show_message(self.translation.gettext("Could not load remotes."))

    def render(self, rows: tuple[Remote, ...]) -> None:
        _ = self.translation.gettext
        previous = self.selected()
        self.rows = tuple(sorted(rows, key=lambda remote: name_order(remote.name)))
        self.table.DeleteAllItems()
        if self._name_width is not None:
            self.table.SetColumnWidth(0, self._name_width)
            self._name_width = None
        for i, remote in enumerate(self.rows):
            self.table.InsertItem(i, remote.name)
            self.table.SetItemData(i, i)
            self.table.SetItem(i, 1, remote.backend)
            tested = self.tests.get(remote.remote_id)
            self.table.SetItem(
                i,
                2,
                connection_status(tested.state, _, cause=tested.cause)
                if tested and tested.remote == remote
                else _("Not tested for this configuration revision"),
            )
            self.table.SetItem(
                i,
                3,
                _("Crypt (see settings)")
                if remote.backend == "crypt"
                else _("None / upstream unknown"),
            )
            if previous and previous.remote_id == remote.remote_id:
                self.table.Select(i)
                self.table.Focus(i)
        self.Layout()

    def tested(self, result: ConnectionResult) -> None:
        self.tests[result.remote.remote_id] = result
        if len(self.tests) > 200:
            self.tests.pop(next(iter(self.tests)))
        self.render(self.rows)
