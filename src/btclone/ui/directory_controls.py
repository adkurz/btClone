"""Native directory list, keyboard navigation and explicit folder creation."""

import time
from collections.abc import Callable

import wx

from btclone.domain.models import Issue, OperationError
from btclone.domain.remote_directory import check_name
from btclone.infrastructure.remote_connection import ConnectionFailure
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
from btclone.ui.remote_text import connection_status, connection_text


def failure_details(error: BaseException, _: Callable[[str], str]) -> str:
    """Keep directory recovery distinct from executable checks and connection tests."""
    if isinstance(error, ConnectionFailure):
        return (
            connection_status(error.state, _, cause=error.cause)
            + "\n"
            + connection_text(error.state, _, cause=error.cause)
        )
    if isinstance(error, FileExistsError):
        return _("This folder already exists. Choose a different name.")
    issue = error.issue if isinstance(error, OperationError) else Issue.UNEXPECTED
    if issue == Issue.OUTPUT_LIMIT:
        return _(
            "The directory listing is too large to display in full. Enter the path to a smaller subdirectory directly."
        )
    if issue == Issue.TIMEOUT:
        return _("The directory request timed out. Check the connection and try again.")
    if issue == Issue.REMOTE_CONNECTION:
        return _("The new folder did not appear in the directory listing.")
    if issue == Issue.REMOTE_STALE:
        return _(
            "The remote or its configuration has changed. The directory picker will close. Reload Remotes and select the remote again."
        )
    return issue_text(issue, _)


class DirectoryList(wx.ListCtrl):
    """Keep large lists responsive without inserting thousands of native rows."""

    def __init__(self, parent: wx.Window, _: Callable[[str], str]) -> None:
        self.rows: tuple[str, ...] = ()
        self.prefix = ""
        self.last_key = 0.0
        super().__init__(parent, style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.LC_VIRTUAL)
        self.InsertColumn(0, _("Name"))
        self.Bind(wx.EVT_SIZE, self._resize)
        self.Bind(wx.EVT_CHAR, self._type)

    def OnGetItemText(self, item: int, column: int) -> str:
        return self.rows[item] if 0 <= item < len(self.rows) else ""

    def _resize(self, event: wx.SizeEvent) -> None:
        self.SetColumnWidth(0, max(100, self.GetClientSize().width))
        event.Skip()

    def _type(self, event: wx.KeyEvent) -> None:
        key = event.GetUnicodeKey()
        if event.HasModifiers() or key < 32 or not self.rows:
            event.Skip()
            return
        now = time.monotonic()
        char = chr(key).casefold()
        prefix = self.prefix if now - self.last_key < 1 else ""
        self.last_key = now
        self.prefix = char if prefix == char else prefix + char
        start = max(0, self.GetFirstSelected() + int(self.prefix == char))
        for offset in range(len(self.rows)):
            index = (start + offset) % len(self.rows)
            if self.rows[index].casefold().startswith(self.prefix):
                self.choose(index)
                return

    def choose(self, index: int) -> None:
        self.Select(index)
        self.Focus(index)
        self.EnsureVisible(index)

    def selected(self) -> str:
        index = self.GetFirstSelected()
        return self.rows[index] if 0 <= index < len(self.rows) else ""

    def target_context(self, event: wx.ContextMenuEvent) -> bool:
        """Target the clicked row or the focused row of a nonempty selection."""
        position = event.GetPosition()
        selected = self.GetFirstSelected()
        if position == wx.DefaultPosition:
            # Windows can retain a focus rectangle after selection was cleared.
            if selected == wx.NOT_FOUND:
                return False
            row = self.GetFocusedItem()
        else:
            row, _ = self.HitTest(self.ScreenToClient(position))
        if not 0 <= row < len(self.rows):
            if selected != wx.NOT_FOUND:
                self.Select(selected, False)
            return False
        self.choose(row)
        return True

    def render(self, names: tuple[str, ...], query: str, selected: str) -> None:
        self.prefix = ""
        query = query.casefold()
        rows = (
            tuple(name for name in names if query in name.casefold())
            if query
            else names
        )
        self.Freeze()
        try:
            self.SetItemCount(0)
            self.rows = rows
            self.SetItemCount(len(rows))
            if rows:
                self.choose(rows.index(selected) if selected in rows else 0)
            self.Refresh()
        finally:
            self.Thaw()


def folder_prompt(parent: wx.Window, path: str, _: Callable[[str], str]) -> str | None:
    """Explain that the write is immediate even if the outer form is cancelled."""
    title = _("New folder")
    dialog = wx.Dialog(
        parent, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
    )
    try:
        box = wx.BoxSizer(wx.VERTICAL)
        dialog.SetSizer(box)
        box.Add(wx.StaticText(dialog, label=_("&Parent directory")), 0, wx.ALL, 8)
        box.Add(
            wx.TextCtrl(dialog, value=path, style=wx.TE_READONLY),
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT,
            8,
        )
        box.Add(wx.StaticText(dialog, label=_("&Folder name")), 0, wx.ALL, 8)
        name = wx.TextCtrl(dialog)
        box.Add(name, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        notice = wx.StaticText(
            dialog,
            label=_(
                "The folder is created on the remote immediately. Cancelling the selection or the editor leaves it there."
            ),
        )
        notice.Wrap(dialog.FromDIP(460))
        box.Add(notice, 0, wx.EXPAND | wx.ALL, 8)
        buttons = dialog.CreateButtonSizer(wx.OK | wx.CANCEL)
        dialog.FindWindow(wx.ID_OK).SetLabel(_("&Create"))
        dialog.FindWindow(wx.ID_CANCEL).SetLabel(_("C&ancel"))
        box.Add(buttons, 0, wx.ALIGN_RIGHT | wx.ALL, 8)
        box.SetSizeHints(dialog)
        dialog.Fit()
        name.SetFocus()

        def validate(event: wx.CommandEvent) -> None:
            try:
                check_name(name.GetValue())
            except OperationError:
                show_details(
                    dialog,
                    title,
                    _(
                        "Enter a single folder name without slashes, a colon or control characters. The names . and .. are unavailable."
                    ),
                    _=_,
                )
                name.SetFocus()
            else:
                dialog.EndModal(wx.ID_OK)

        dialog.Bind(wx.EVT_BUTTON, validate, id=wx.ID_OK)
        return name.GetValue() if dialog.ShowModal() == wx.ID_OK else None
    finally:
        dialog.Destroy()
