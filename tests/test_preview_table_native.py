"""Native virtual-list scale and bounded callback/cache behavior."""

import pytest
import wx

from btclone.domain.transfer_preview import (
    PreviewAction,
    PreviewEntry,
    PreviewPage,
    PreviewSide,
)
from btclone.ui.preview_table import PreviewTable


@pytest.mark.native
def test_virtual_list_handles_large_counts_and_bounds_pending_and_cached_pages(
    monkeypatch,
):
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    requests = []
    notifications = []
    monkeypatch.setattr(
        wx.Accessible, "NotifyEvent", lambda *args: notifications.append(args)
    )
    label = wx.StaticText(parent, label="Preview changes")
    table = PreviewTable(
        parent, lambda s: s, lambda offset: requests.append(offset) or True
    )
    layout = wx.BoxSizer(wx.VERTICAL)
    layout.Add(label)
    layout.Add(table, 1, wx.EXPAND)
    parent.SetSizer(layout)
    parent.Show()

    def page(offset):
        return PreviewPage(
            offset,
            100000,
            100000,
            tuple(
                PreviewEntry(
                    f"file-{i:06}.txt", PreviewSide.DESTINATION, PreviewAction.CREATE
                )
                for i in range(offset, offset + 256)
            ),
            True,
        )

    try:
        table.accept(page(0))
        assert table.GetItemCount() == 100000
        assert table.GetItemText(0) == "file-000000.txt"
        assert table.GetItemText(80000) == "Loading..."
        app.Yield()
        assert 79872 in requests
        for i in range(100):
            table.OnGetItemText(256 * (i + 1), 0)
        assert len(table.requested) <= 8
        app.Yield()
        for offset in range(0, 256 * 12, 256):
            table.accept(page(offset))
        assert len(table.pages) == 8
        table.EnsureVisible(80000)
        table.Select(80000)
        table.Focus(80000)
        table.SetFocus()
        app.Yield()
        table.accept(page(79872))
        assert notifications == [
            (wx.ACC_EVENT_OBJECT_NAMECHANGE, table, wx.OBJID_CLIENT, 80001)
        ]
        table.accept(page(79872))
        assert len(notifications) == 1
        assert table.GetItemText(80000) == "file-080000.txt"
        assert table.GetItemText(80000, 1) == "Destination"
        assert table.GetFirstSelected() == table.GetFocusedItem() == 80000
        assert wx.Window.FindFocus() == table
        table.reset()
        assert table.GetItemCount() == 0 and not table.pages and not table.requested
    finally:
        table.alive = False
        parent.Destroy()
        app.Yield()
        app.Destroy()
