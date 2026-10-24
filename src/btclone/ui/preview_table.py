"""Native virtual list with a bounded page cache and no I/O in item callbacks."""

from collections import OrderedDict

import wx

from btclone.domain.models import SizeUnit
from btclone.infrastructure.preview_catalog import PAGE_SIZE
from btclone.ui.preview_text import columns


class PreviewTable(wx.ListCtrl):
    def __init__(
        self, parent, _, request, language="en", size_unit=SizeUnit.AUTOMATIC
    ) -> None:
        super().__init__(parent, style=wx.LC_REPORT | wx.LC_VIRTUAL | wx.LC_SINGLE_SEL)
        self._, self.request = _, request
        self.language, self.size_unit = language, size_unit
        self.pages = OrderedDict()
        self.requested = set()
        self.alive = True
        for i, (caption, width) in enumerate(
            (
                (_("Name"), 200),
                (_("Changes on"), 110),
                (_("Action"), 220),
                (_("Type"), 100),
                (_("Size"), 150),
                (_("Relative path"), 380),
            )
        ):
            self.InsertColumn(i, caption, width=self.FromDIP(width))

    def OnGetItemText(self, item: int, column: int) -> str:
        entry = self.entry(item)
        if entry is None:
            offset = item // PAGE_SIZE * PAGE_SIZE
            if self.alive and offset not in self.requested and len(self.requested) < 8:
                self.requested.add(offset)
                wx.CallAfter(self._request, offset)
            return self._("Loading...") if column == 0 else ""
        return columns(entry, self._, self.language, self.size_unit)[column]

    def _request(self, offset: int) -> None:
        if self.alive and not self.request(offset):
            self.requested.discard(offset)

    def entry(self, item: int):
        page = self.pages.get(item // PAGE_SIZE * PAGE_SIZE)
        if page is not None and 0 <= item % PAGE_SIZE < len(page):
            return page[item % PAGE_SIZE]
        return None

    def reset(self) -> None:
        self.SetItemCount(0)
        self.pages.clear()
        self.requested.clear()

    def accept(self, page) -> None:
        focused = self.GetFocusedItem()
        notify = (
            wx.Window.FindFocus() == self
            and page.offset <= focused < page.offset + len(page.entries)
            and self.entry(focused) is None
        )
        self.pages[page.offset] = page.entries
        self.pages.move_to_end(page.offset)
        while len(self.pages) > 8:
            self.pages.popitem(last=False)
        self.requested.discard(page.offset)
        if self.GetItemCount() != page.filtered:
            self.SetItemCount(page.filtered)
        if page.entries:
            self.RefreshItems(page.offset, page.offset + len(page.entries) - 1)
        if notify:
            # Native ListView child IDs are one-based. Announce only the row the
            # user focused while it was loading; preserve actual keyboard focus.
            wx.Accessible.NotifyEvent(
                wx.ACC_EVENT_OBJECT_NAMECHANGE, self, wx.OBJID_CLIENT, focused + 1
            )
