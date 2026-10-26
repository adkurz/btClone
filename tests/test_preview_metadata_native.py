"""Native EN/DE property rows and selectable explanations distinguish item types."""

import pytest
import wx
from test_native import app as app
from test_transfers import run

from btclone.domain.models import Language
from btclone.domain.transfer_preview import PreviewAction as A
from btclone.domain.transfer_preview import PreviewEntry, PreviewPage
from btclone.domain.transfer_preview import PreviewSide as S
from btclone.domain.transfer_preview import PreviewType as T
from btclone.infrastructure.localization import Translation
from btclone.ui.preview_table import PreviewTable
from btclone.ui.preview_text import entry_details


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_property_rows_and_details_describe_files_and_directories(app, language):
    translation = Translation(language)
    _ = translation.gettext
    parent = wx.Frame(None)
    label = wx.StaticText(parent, label=_("&Planned changes"))
    table = PreviewTable(parent, _, lambda offset: True, translation.language)
    entries = (
        PreviewEntry("same.txt", S.DESTINATION, A.METADATA, size=1234),
        PreviewEntry("folder", S.DESTINATION, A.METADATA, T.DIRECTORY),
    )
    layout = wx.BoxSizer(wx.VERTICAL)
    layout.Add(label)
    layout.Add(table, 1, wx.EXPAND)
    details_label = wx.StaticText(parent, label=_("Details"))
    details = wx.TextCtrl(parent, style=wx.TE_MULTILINE | wx.TE_READONLY)
    layout.Add(details_label)
    layout.Add(details, 1, wx.EXPAND)
    parent.SetSizer(layout)
    try:
        parent.Show()
        table.accept(PreviewPage(0, 2, 2, entries, True))
        table.Select(0)
        table.Focus(0)
        table.SetFocus()
        app.Yield()
        assert table.GetPrevSibling() == label
        assert details.GetPrevSibling() == details_label and not details.IsEditable()
        assert (
            table.GetItemText(0, 2)
            == table.GetItemText(1, 2)
            == (
                "Eigenschaften aktualisieren"
                if language == Language.GERMAN
                else "Update properties"
            )
        )
        assert table.GetItemText(0, 3) == _("File")
        assert table.GetItemText(1, 3) == _("Directory")
        assert table.GetItemText(0, 1) == _("Destination")
        for entry, explanation in (
            (
                entries[0],
                "rclone reports a planned change to file properties, such as its modification time.",
            ),
            (
                entries[1],
                "rclone reports a planned change to directory properties, such as its modification time.",
            ),
        ):
            details.ChangeValue(entry_details(entry, run(destination="target:"), _))
            assert _(explanation) in details.GetValue()
            assert table.GetFirstSelected() == table.GetFocusedItem() == 0
            assert wx.Window.FindFocus() == table
    finally:
        table.alive = False
        parent.Destroy()
        app.Yield()
