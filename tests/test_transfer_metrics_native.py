"""Native localized size columns preserve unknowns, selection and keyboard focus."""

from dataclasses import replace

import pytest
import win32con
import win32gui
import wx
from test_transfers import run

from btclone.domain.models import Language
from btclone.domain.transfers import TransferMetrics, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.transfers_panel import TransferProfilesPanel


@pytest.mark.native
@pytest.mark.parametrize("language", [Language.ENGLISH])
def test_native_metric_columns_show_units_in_cells_and_preserve_focus(language):
    translation = Translation(language)
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    panel = TransferProfilesPanel(parent, translation)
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
        unknown_value = translation.gettext("Unknown")
        for state in (
            TransferState.PREVIEWING,
            TransferState.REVIEW,
            TransferState.FAILED,
        ):
            preview = replace(measured, preview=True, state=state)
            panel.render((measured.profile,), (preview,))
            assert [table.GetItemText(0, c) for c in range(3, 7)] == [
                unknown_value,
                "2.00 GB",
                unknown_value,
                unknown_value,
            ]
        panel.render((measured.profile,), (measured,))
        assert [table.GetItemText(0, c) for c in range(3, 7)] == [
            "1.23 MB",
            "2.00 GB",
            "500.00 KB/s",
            "7",
        ]
        for column, caption in enumerate(("Transferred", "Total", "Speed"), 3):
            assert table.GetColumn(column).GetText() == translation.gettext(caption)
        assert table.GetFirstSelected() == table.GetFocusedItem() == 0
        for eta, caption in (
            (3, "3"),
            (0, "0"),
            (None, translation.gettext("Unknown")),
        ):
            updated = replace(measured, metrics=replace(measured.metrics, eta=eta))
            panel.render((measured.profile,), (updated,))
            assert table.GetItemText(0, 6) == caption
            assert table.GetFirstSelected() == table.GetFocusedItem() == 0
        zero = replace(measured, metrics=TransferMetrics(bytes=0, total=0, speed=0))
        panel.render((measured.profile,), (zero,))
        zero_size = "0.00 KB"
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
            assert [table.GetItemText(0, c) for c in range(3, 6)] == [
                expected,
                expected,
                expected + "/s",
            ]
            assert table.GetFirstSelected() == table.GetFocusedItem() == 0
        unknown = replace(measured, metrics=TransferMetrics())
        panel.render((measured.profile,), (unknown,))
        assert [table.GetItemText(0, c) for c in range(3, 7)] == [
            translation.gettext("Unknown")
        ] * 4
    finally:
        parent.Destroy()
        app.Yield()
        app.Destroy()


@pytest.mark.native
def test_profile_gauge_follows_focused_running_row_with_multiple_runs():
    app = wx.App(False)
    app.SetExitOnFrameDelete(False)
    parent = wx.Frame(None)
    panel = TransferProfilesPanel(parent, Translation(Language.ENGLISH))
    first, second, idle = (
        run(
            preview=False,
            state=TransferState.RUNNING,
            metrics=TransferMetrics(bytes=amount, total=100),
        )
        for amount in (30, 75, 0)
    )
    first = replace(first, profile=replace(first.profile, name="A & B"))
    second = replace(second, profile=replace(second.profile, name="Second"))
    idle = replace(idle, profile=replace(idle.profile, name="Third"))
    profiles = (first.profile, second.profile, idle.profile)
    table, gauge = panel.table, panel.gauge
    handle = gauge.GetHandle()
    try:
        parent.Show()
        panel.render(profiles, ())
        assert not gauge.IsShown()
        assert win32gui.GetClassName(handle) == "msctls_progress32"
        assert gauge.GetName() and gauge.GetPrevSibling() == panel.progress_label
        assert not gauge.AcceptsFocusFromKeyboard()
        table.Select(0)
        table.Focus(0)
        table.SetFocus()
        app.Yield()

        panel.render(profiles, (first, second))
        assert gauge.IsShownOnScreen() and gauge.GetValue() == 30
        assert first.profile.name in panel.progress_label.GetLabelText()
        table.Focus(1)
        app.Yield()
        assert table.GetFirstSelected() == 0 and table.GetFocusedItem() == 1
        assert gauge.GetValue() == 75
        assert second.profile.name in panel.progress_label.GetLabelText()
        table.Focus(2)
        app.Yield()
        assert not gauge.IsShown()

        preview = replace(first, preview=True, state=TransferState.PREVIEWING)
        unknown = replace(second, metrics=TransferMetrics(bytes=0, total=0))
        panel.render(profiles, (preview, unknown))
        assert gauge.IsShownOnScreen()
        assert win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & 0x08  # PBS_MARQUEE
        panel.render(profiles, (preview, second))
        assert gauge.GetValue() == 75
        assert not win32gui.GetWindowLong(handle, win32con.GWL_STYLE) & 0x08
        panel.render(profiles, (preview, replace(second, state=TransferState.FAILED)))
        assert not gauge.IsShown()
    finally:
        parent.Destroy()
        app.Yield()
        app.Destroy()
