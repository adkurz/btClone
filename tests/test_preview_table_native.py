"""Native virtual-list scale and bounded callback/cache behavior."""

import pytest
import wx

from btclone.domain.models import Language, SizeUnit
from btclone.domain.transfer_preview import (
    PreviewAction,
    PreviewEntry,
    PreviewPage,
    PreviewSide,
    PreviewType,
)
from btclone.infrastructure.localization import Translation
from btclone.ui.preview_table import PreviewTable


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_size_column_uses_saved_units_and_keeps_unknowns_directories_and_focus(
    language,
):
    translation = Translation(language)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    table = PreviewTable(
        parent, translation.gettext, lambda offset: True, translation.language
    )
    entries = (
        PreviewEntry(
            "file.txt", PreviewSide.DESTINATION, PreviewAction.CREATE, size=1_234_567
        ),
        PreviewEntry(
            "empty.txt", PreviewSide.DESTINATION, PreviewAction.CREATE, size=0
        ),
        PreviewEntry("unknown.txt", PreviewSide.DESTINATION, PreviewAction.CREATE),
        PreviewEntry(
            "directory",
            PreviewSide.DESTINATION,
            PreviewAction.CONTAINS,
            PreviewType.DIRECTORY,
        ),
    )
    try:
        parent.Show()
        table.accept(PreviewPage(0, 4, 4, entries, True))
        table.Select(0)
        table.Focus(0)
        table.SetFocus()
        app.Yield()
        assert table.GetColumn(0).GetText() == translation.gettext("Name")
        assert table.GetColumn(4).GetText() == (
            "Größe" if language == Language.GERMAN else "Size"
        )
        for unit, expected, zero in (
            (SizeUnit.AUTOMATIC, "1.23 MB", "0.00 KB"),
            (SizeUnit.BYTES, "1,234,567.00 Bytes", "0.00 Bytes"),
            (SizeUnit.KB, "1,234.57 KB", "0.00 KB"),
            (SizeUnit.MB, "1.23 MB", "0.00 MB"),
            (SizeUnit.GB, "0.00 GB", "0.00 GB"),
        ):
            table.size_unit = unit
            if language == Language.GERMAN:
                expected = expected.translate(str.maketrans(",.", ".,"))
                zero = zero.replace(".", ",")
            assert table.GetItemText(0, 4) == expected
            assert table.GetItemText(1, 4) == zero
            assert table.GetItemText(2, 4) == translation.gettext("Unknown")
            assert table.GetItemText(3, 4) == ""
            assert table.GetItemText(0, 5) == "file.txt"
            assert table.GetFirstSelected() == table.GetFocusedItem() == 0
            assert wx.Window.FindFocus() == table
            assert not table.requested
    finally:
        table.alive = False
        parent.Destroy()
        app.Yield()
        app.Destroy()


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
