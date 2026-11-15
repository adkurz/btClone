"""Separate native profile and run-history views with stable row selection."""

from collections.abc import Callable
from datetime import datetime

import wx
from babel.numbers import format_decimal

from btclone.domain.models import SizeUnit
from btclone.domain.scheduling import Schedule
from btclone.domain.transfers import TransferKind, TransferProfile, TransferRun
from btclone.infrastructure.localization import Translation
from btclone.ui.name_order import name_order
from btclone.ui.schedule_dialog import state_text as schedule_state_text
from btclone.ui.summary import Summary
from btclone.ui.transfer_metrics import byte_size
from btclone.ui.transfer_text import operation_text, run_state_text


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
        actions = wx.BoxSizer(wx.HORIZONTAL)
        self.add = wx.Button(self, label=_("&Add transfer..."))
        self.start = wx.Button(self, label=_("Review and &start..."))
        self.run = wx.Button(self, label=_("Run &now"))
        for button in (self.add, self.run, self.start):
            button.Disable()
            actions.Add(button, 0, wx.RIGHT, 8)
        profiles.Add(actions, 0, wx.ALL, 8)
        caption = _("Transfer profiles")
        profiles.Add(wx.StaticText(self, label=caption), 0, wx.LEFT, 8)
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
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
        self.status = Summary(
            self,
            _("Add a transfer profile to run it or preview its changes."),
        )
        profiles.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        self.configuration_action = wx.Button(self)
        self.configuration_action.Hide()
        profiles.Add(self.configuration_action, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.SetSizer(profiles)

    def selected(self) -> TransferProfile | None:
        row = self.table.GetFirstSelected()
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def select_profile(self, profile_id: str) -> None:
        """Reveal a saved profile after the worker returns its updated row."""
        for row, profile in enumerate(self.rows):
            if profile.profile_id == profile_id:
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
                if run
                and not (
                    run.preview
                    and run.profile.kind == TransferKind.BISYNC
                    and metric != "total"
                )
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
        return (
            item.name,
            operation_text(item.kind, self._),
            run_state_text(run, self._) if run else self._("No recorded run"),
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
            ((_("Profile"), 180), (_("State"), 245), (_("Started"), 165))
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
            run.profile.name,
            run_state_text(run, self._),
            self.translation.time(datetime.fromisoformat(run.started_at)),
        )


def _render_rows[Row](
    table: wx.ListCtrl,
    previous: tuple[Row, ...],
    rows: tuple[Row, ...],
    identify: Callable[[Row], str],
    cells: Callable[[Row], tuple[str, ...]],
) -> None:
    """Update native rows in place and keep selection and focus by stable ID."""
    selected = table.GetFirstSelected()
    focused = table.GetFocusedItem()
    selected_id = (
        identify(previous[selected]) if 0 <= selected < len(previous) else None
    )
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
        chosen = selected_id == row_id
        if bool(table.GetItemState(index, wx.LIST_STATE_SELECTED)) != chosen:
            table.Select(index, chosen)
        if focused_id == row_id and table.GetFocusedItem() != index:
            table.Focus(index)
