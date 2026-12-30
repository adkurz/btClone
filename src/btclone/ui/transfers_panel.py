"""Separate native profile and run-history views with stable row selection."""

from collections.abc import Callable
from datetime import datetime

import wx
from babel.numbers import format_decimal

from btclone.domain.models import SizeUnit
from btclone.domain.scheduling import Schedule
from btclone.domain.transfers import TransferProfile, TransferRun
from btclone.infrastructure.localization import Translation
from btclone.ui.name_order import name_order
from btclone.ui.schedule_dialog import state_text as schedule_state_text
from btclone.ui.summary import Summary
from btclone.ui.transfer_metrics import byte_size, percentage_text, transfer_percentage
from btclone.ui.transfer_progress import TransferGauge
from btclone.ui.transfer_text import operation_text, run_name, run_state_text


class TransferProfilesPanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self._ = _ = translation.gettext
        self.translation = translation
        self.size_unit = SizeUnit.AUTOMATIC
        self.rows: tuple[TransferProfile, ...] = ()
        self.latest_runs: tuple[TransferRun, ...] = ()
        self.schedules: tuple[Schedule, ...] = ()
        profiles = wx.BoxSizer(wx.VERTICAL)
        caption = _("Transfer profiles")
        profiles.Add(wx.StaticText(self, label=caption), 0, wx.TOP | wx.LEFT, 8)
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT)
        self._widest_state = 0
        for i, (label, width) in enumerate(
            (
                (_("Profile"), 150),
                (_("Operation"), 115),
                (_("State"), 160),
                (_("Transferred"), 105),
                (_("Total"), 85),
                (_("Speed"), 90),
                (_("ETA seconds"), 95),
                (_("Schedule"), 120),
            )
        ):
            self.table.InsertColumn(i, label, width=self.FromDIP(width))
        profiles.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)
        self.progress_label = Summary(self)
        self.gauge = TransferGauge(self, _("Transfer progress"))
        profiles.Add(self.progress_label, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        profiles.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.status = Summary(
            self,
            _("Add a transfer profile to run it or preview its changes."),
        )
        profiles.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(profiles)
        self.table.Bind(wx.EVT_LIST_ITEM_FOCUSED, self._on_row_focused)

    def selected(self) -> TransferProfile | None:
        profiles = self.selection()
        return profiles[0] if len(profiles) == 1 else None

    def saved_profile(self, run: TransferRun) -> TransferProfile | None:
        """Resolve the current profile independently of the selected row or history page."""
        return next(
            (p for p in self.rows if p.profile_id == run.profile.profile_id), None
        )

    def selection(self) -> tuple[TransferProfile, ...]:
        """Capture a batch in display order, never in mouse-click order."""
        return tuple(
            self.rows[row] for row in selected_rows(self.table) if row < len(self.rows)
        )

    def select_profile(self, profile_id: str) -> None:
        """Reveal a saved profile after the worker returns its updated row."""
        for row, profile in enumerate(self.rows):
            if profile.profile_id == profile_id:
                for previous in selected_rows(self.table):
                    if previous != row:
                        self.table.Select(previous, False)
                self.table.Select(row)
                self.table.Focus(row)
                self.table.EnsureVisible(row)
                break

    def render(
        self,
        rows: tuple[TransferProfile, ...],
        latest: tuple[TransferRun, ...],
        schedules: tuple[Schedule, ...] | None = None,
    ) -> None:
        previous = self.rows
        self.rows = tuple(sorted(rows, key=lambda profile: name_order(profile.name)))
        self.latest_runs = latest
        if schedules is not None:
            self.schedules = schedules
        _render_rows(
            self.table, previous, self.rows, lambda p: p.profile_id, self._cells
        )
        self._refresh_progress()

    def show_started(self, run: TransferRun) -> None:
        """Show a newly launched profile while waiting for the next readback."""
        latest = tuple(
            r
            for r in self.latest_runs
            if r.profile.profile_id != run.profile.profile_id
        )
        self.render(self.rows, (run, *latest))

    def _on_row_focused(self, event: wx.ListEvent) -> None:
        self._refresh_progress()
        event.Skip()

    def _refresh_progress(self) -> None:
        active = tuple(r for r in self.latest_runs if not r.preview and r.state.active)
        run = None
        if len(active) == 1:
            run = active[0]
        elif active and 0 <= (row := self.table.GetFocusedItem()) < len(self.rows):
            profile_id = self.rows[row].profile_id
            run = next((r for r in active if r.profile.profile_id == profile_id), None)
        percentage = transfer_percentage(run) if run else None
        gauge_changed = self.gauge.render(percentage, active=run is not None)
        label = (
            self._("Progress for %(profile)s: %(percent)s")
            % {
                "profile": wx.Control.EscapeMnemonics(run.profile.name),
                "percent": percentage_text(percentage, self.translation),
            }
            if run
            else ""
        )
        if label != self.progress_label.text:
            self.progress_label.set_text(label)
        elif gauge_changed:
            self.Layout()

    def _cells(self, item: TransferProfile) -> tuple[str, ...]:
        run = next(
            (r for r in self.latest_runs if r.profile.profile_id == item.profile_id),
            None,
        )
        schedule = next(
            (s for s in self.schedules if s.schedule_id == item.profile_id),
            None,
        )
        schedule_text = (
            schedule_state_text(schedule.state, self._)
            if schedule
            else self._("Disabled")
        )
        metrics = []
        for metric in ("bytes", "total", "speed", "eta"):
            value = (
                getattr(run.metrics, metric)
                if run and (not run.preview or metric == "total")
                else None
            )
            display = (
                self._("Unknown")
                if value is None
                else byte_size(value, self.translation.language, self.size_unit)
                if metric != "eta"
                else format_decimal(value, locale=self.translation.language)
            )
            if metric == "speed" and value is not None:
                display = self._("%(size)s/s") % {"size": display}
            metrics.append(display)
        state = (
            run_state_text(run, self._, saved_profile=item)
            if run
            else self._("No recorded run")
        )
        if run and run.profile != item:
            # Reveal the job-only qualifier without undoing manual resizing on every poll.
            width = self.table.GetTextExtent(state)[0] + self.FromDIP(20)
            if width > self._widest_state:
                self._widest_state = width
                if width > self.table.GetColumnWidth(2):
                    self.table.SetColumnWidth(2, width)
        return (
            item.name,
            operation_text(item.kind, self._),
            state,
            *metrics,
            schedule_text,
        )


class TransferHistoryPanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self._ = _ = translation.gettext
        self.translation = translation
        self.runs: tuple[TransferRun, ...] = ()
        history = wx.BoxSizer(wx.VERTICAL)
        caption = _("Run history (newest first)")
        history.Add(wx.StaticText(self, label=caption), 0, wx.ALL, 8)
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, (label, width) in enumerate(
            ((_("Transfer"), 180), (_("State"), 245), (_("Started"), 165))
        ):
            self.table.InsertColumn(i, label, width=self.FromDIP(width))
        history.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)
        paging = wx.BoxSizer(wx.HORIZONTAL)
        self.run_details = wx.Button(self, label=_("Run detai&ls..."))
        self.newest = wx.Button(self, label=_("Ne&west runs"))
        self.older = wx.Button(self, label=_("&Older runs"))
        for button in (self.run_details, self.newest, self.older):
            button.Disable()
        paging.Add(self.run_details, 0, wx.ALL, 8)
        paging.AddStretchSpacer()
        for button in (self.newest, self.older):
            paging.Add(button, 0, wx.ALL, 8)
        history.Add(paging, 0, wx.EXPAND)
        self.SetSizer(history)

    def selected_run(self) -> TransferRun | None:
        row = self.table.GetFirstSelected()
        return self.runs[row] if 0 <= row < len(self.runs) else None

    def render(self, runs: tuple[TransferRun, ...]) -> None:
        previous, self.runs = self.runs, runs
        _render_rows(self.table, previous, runs, lambda r: r.run_id, self._cells)

    def _cells(self, run: TransferRun) -> tuple[str, ...]:
        return (
            run_name(run, self._),
            run_state_text(run, self._),
            self.translation.time(datetime.fromisoformat(run.started_at)),
        )


def selected_rows(table: wx.ListCtrl) -> list[int]:
    rows = []
    row = table.GetFirstSelected()
    while row >= 0:
        rows.append(row)
        row = table.GetNextSelected(row)
    return rows


def _render_rows[Row](
    table: wx.ListCtrl,
    previous: tuple[Row, ...],
    rows: tuple[Row, ...],
    identify: Callable[[Row], str],
    cells: Callable[[Row], tuple[str, ...]],
) -> None:
    """Update native rows in place and keep selection and focus by stable ID."""
    selected_ids = {
        identify(previous[i]) for i in selected_rows(table) if i < len(previous)
    }
    focused = table.GetFocusedItem()
    focused_id = identify(previous[focused]) if 0 <= focused < len(previous) else None
    while table.GetItemCount() > len(rows):
        table.DeleteItem(table.GetItemCount() - 1)
    for index, row in enumerate(rows):
        values = cells(row)
        if index >= table.GetItemCount():
            table.InsertItem(index, values[0])
        for column, value in enumerate(values):
            if table.GetItemText(index, column) != value:
                table.SetItem(index, column, value)
        row_id = identify(row)
        chosen = row_id in selected_ids
        if bool(table.GetItemState(index, wx.LIST_STATE_SELECTED)) != chosen:
            table.Select(index, chosen)
        if focused_id == row_id and table.GetFocusedItem() != index:
            table.Focus(index)
