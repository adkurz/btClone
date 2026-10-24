"""Native localized size columns preserve unknowns, selection and keyboard focus."""

from dataclasses import replace

import pytest
import wx
from test_transfers import run

from btclone.domain.models import Language
from btclone.domain.transfers import TransferMetrics, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.transfers_panel import TransfersPanel


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH, Language.GERMAN])
def test_native_metric_columns_show_units_in_cells_and_preserve_focus(language):
    translation = Translation(language)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    panel = TransfersPanel(parent, translation)
    measured = run(
        preview=False,
        state=TransferState.RUNNING,
        metrics=TransferMetrics(
            bytes=1_234_567, total=2_000_000_000, speed=500_000, eta=7
        ),
    )
    try:
        parent.Show()
        panel.render((measured.profile,), ())
        table = panel.table
        assert [table.GetItemText(0, c) for c in range(3, 7)] == [
            translation.gettext("Unknown")
        ] * 4
        table.Select(0)
        table.Focus(0)
        table.SetFocus()
        app.Yield()
        panel.render((measured.profile,), (measured,))
        assert [table.GetItemText(0, c) for c in range(3, 7)] == [
            "1,23 MB" if language == Language.GERMAN else "1.23 MB",
            "2,00 GB" if language == Language.GERMAN else "2.00 GB",
            "500,00 KB/s" if language == Language.GERMAN else "500.00 KB/s",
            "7",
        ]
        for column, caption in enumerate(("Transferred", "Total", "Speed"), 3):
            assert table.GetColumn(column).GetText() == translation.gettext(caption)
        assert table.GetFirstSelected() == table.GetFocusedItem() == 0
        assert wx.Window.FindFocus() == table
        for eta, caption in (
            (3, "3"),
            (0, "0"),
            (None, translation.gettext("Unknown")),
        ):
            updated = replace(measured, metrics=replace(measured.metrics, eta=eta))
            panel.render((measured.profile,), (updated,))
            assert table.GetItemText(0, 6) == caption
            assert table.GetFirstSelected() == table.GetFocusedItem() == 0
            assert wx.Window.FindFocus() == table
        zero = replace(measured, metrics=TransferMetrics(bytes=0, total=0, speed=0))
        panel.render((measured.profile,), (zero,))
        zero_size = "0,00 KB" if language == Language.GERMAN else "0.00 KB"
        assert [table.GetItemText(0, c) for c in range(3, 6)] == [
            zero_size,
            zero_size,
            zero_size + "/s",
        ]
        for amount, expected in (
            (1_234, "1.23 KB"),
            (999_995, "1.00 MB"),
            (999_995_000, "1.00 GB"),
        ):
            updated = replace(
                measured,
                metrics=TransferMetrics(bytes=amount, total=amount, speed=amount),
            )
            panel.render((measured.profile,), (updated,))
            if language == Language.GERMAN:
                expected = expected.replace(".", ",")
            assert [table.GetItemText(0, c) for c in range(3, 6)] == [
                expected,
                expected,
                expected + "/s",
            ]
            assert table.GetFirstSelected() == table.GetFocusedItem() == 0
            assert wx.Window.FindFocus() == table
        unknown = replace(measured, metrics=TransferMetrics())
        panel.render((measured.profile,), (unknown,))
        assert [table.GetItemText(0, c) for c in range(3, 7)] == [
            translation.gettext("Unknown")
        ] * 4
        assert wx.Window.FindFocus() == table
    finally:
        parent.Destroy()
        app.Yield()
        app.Destroy()
