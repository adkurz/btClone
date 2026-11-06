"""Separate native profile and run-history views with stable row selection."""

from datetime import datetime

import wx
from babel.numbers import format_decimal

from btclone.domain.models import SizeUnit
from btclone.domain.scheduling import Schedule
from btclone.domain.transfers import TransferKind, TransferProfile, TransferRun
from btclone.infrastructure.localization import Translation
from btclone.ui.schedule_dialog import state_text as schedule_state_text
from btclone.ui.summary import Summary
from btclone.ui.transfer_metrics import byte_size
from btclone.ui.transfer_text import detail_text as detail_text
from btclone.ui.transfer_text import operation_text, run_state_text
from btclone.ui.transfer_text import profile_text as profile_text
from btclone.ui.transfer_text import review_text as review_text
from btclone.ui.transfer_text import run_status_text as run_status_text
from btclone.ui.transfer_text import state_text as state_text


class TransfersPanel(wx.Panel):
    def __init__(self, parent, translation: Translation) -> None:
        super().__init__(parent)
        self._ = _ = translation.gettext
        self.translation = translation
        self.size_unit = SizeUnit.AUTOMATIC
        self.rows: tuple[TransferProfile, ...] = ()
        self.runs: tuple[TransferRun, ...] = ()
        self.latest_runs: tuple[TransferRun, ...] = ()
        self.schedules: tuple[Schedule, ...] = ()
        layout = wx.BoxSizer(wx.VERTICAL)
        self.notebook = wx.Notebook(self)
        self.profiles_page = wx.Panel(self.notebook)
        self.history_page = wx.Panel(self.notebook)
        self.notebook.AddPage(self.profiles_page, _("Profiles"))
        self.notebook.AddPage(self.history_page, _("Run history"))
        layout.Add(self.notebook, 1, wx.EXPAND)
        self.SetSizer(layout)

        profiles = wx.BoxSizer(wx.VERTICAL)
        actions = wx.BoxSizer(wx.HORIZONTAL)
        self.add = wx.Button(self.profiles_page, label=_("&Add transfer..."))
        self.start = wx.Button(self.profiles_page, label=_("Review and &start..."))
        for button in (self.add, self.start):
            button.Disable()
            actions.Add(button, 0, wx.RIGHT, 8)
        profiles.Add(actions, 0, wx.ALL, 8)
        caption = _("Transfer profiles")
        profiles.Add(wx.StaticText(self.profiles_page, label=caption), 0, wx.LEFT, 8)
        self.table = wx.ListCtrl(
            self.profiles_page, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, name=caption
        )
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
            self.profiles_page,
            _(
                "Add a transfer profile to get started. Review and start first creates a preview."
            ),
        )
        profiles.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        self.configuration_action = wx.Button(self.profiles_page)
        self.configuration_action.Hide()
        profiles.Add(self.configuration_action, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.profiles_page.SetSizer(profiles)

        history = wx.BoxSizer(wx.VERTICAL)
        caption = _("Run history (newest first)")
        history.Add(wx.StaticText(self.history_page, label=caption), 0, wx.ALL, 8)
        self.history = wx.ListCtrl(
            self.history_page, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, name=caption
        )
        for i, (label, width) in enumerate(
            ((_("Profile"), 180), (_("State"), 245), (_("Started"), 165))
        ):
            self.history.InsertColumn(i, label, width=self.FromDIP(width))
        history.Add(self.history, 1, wx.EXPAND | wx.ALL, 8)
        paging = wx.BoxSizer(wx.HORIZONTAL)
        self.run_details = wx.Button(self.history_page, label=_("Run detai&ls..."))
        self.newest = wx.Button(self.history_page, label=_("Ne&west runs"))
        self.older = wx.Button(self.history_page, label=_("&Older runs"))
        for button in (self.run_details, self.newest, self.older):
            button.Disable()
        paging.Add(self.run_details, 0, wx.ALL, 8)
        paging.AddStretchSpacer()
        for button in (self.newest, self.older):
            paging.Add(button, 0, wx.ALL, 8)
        history.Add(paging, 0, wx.EXPAND)
        self.history_page.SetSizer(history)

    def selected(self) -> TransferProfile | None:
        row = self.table.GetFirstSelected()
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def selected_run(self) -> TransferRun | None:
        row = self.history.GetFirstSelected()
        return self.runs[row] if 0 <= row < len(self.runs) else None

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
        runs: tuple[TransferRun, ...],
        latest: tuple[TransferRun, ...] | None = None,
        schedules: tuple[Schedule, ...] | None = None,
    ) -> None:
        selection = self.selected()
        selected_run = self.selected_run()
        focused = {}
        for table, values in ((self.table, self.rows), (self.history, self.runs)):
            index = table.GetFocusedItem()
            if 0 <= index < len(values):
                item = values[index]
                focused[table] = (
                    item.profile_id
                    if isinstance(item, TransferProfile)
                    else item.run_id
                )
        self.rows, self.runs = rows, runs
        self.latest_runs = runs if latest is None else latest
        if schedules is not None:
            self.schedules = schedules
        # Update stable native rows in place so polling does not steal focus or
        # recreate the accessibility tree every second.
        for table, values in ((self.table, rows), (self.history, runs)):
            while table.GetItemCount() > len(values):
                table.DeleteItem(table.GetItemCount() - 1)
            for i, item in enumerate(values):
                run = (
                    next(
                        (
                            r
                            for r in self.latest_runs
                            if r.profile.profile_id == item.profile_id
                        ),
                        None,
                    )
                    if isinstance(item, TransferProfile)
                    else item
                )
                name = (
                    item.name
                    if isinstance(item, TransferProfile)
                    else item.profile.name
                )
                if i >= table.GetItemCount():
                    table.InsertItem(i, name)
                elif table.GetItemText(i) != name:
                    table.SetItem(i, 0, name)
                operation = (
                    operation_text(item.kind, self._)
                    if isinstance(item, TransferProfile)
                    else run_state_text(item, self._)
                )
                state = (
                    run_state_text(run, self._)
                    if isinstance(item, TransferProfile) and run
                    else self._("No recorded run")
                    if isinstance(item, TransferProfile)
                    else self.translation.time(datetime.fromisoformat(item.started_at))
                )
                for column, text in ((1, operation), (2, state)):
                    if table.GetItemText(i, column) != text:
                        table.SetItem(i, column, text)
                if isinstance(item, TransferProfile):
                    self._profile_metrics(table, i, item, run)
                chosen = bool(
                    selection
                    and isinstance(item, TransferProfile)
                    and selection.profile_id == item.profile_id
                ) or bool(
                    selected_run
                    and isinstance(item, TransferRun)
                    and selected_run.run_id == item.run_id
                )
                if bool(table.GetItemState(i, wx.LIST_STATE_SELECTED)) != chosen:
                    table.Select(i, chosen)
                identity = (
                    item.profile_id
                    if isinstance(item, TransferProfile)
                    else item.run_id
                )
                if focused.get(table) == identity and table.GetFocusedItem() != i:
                    table.Focus(i)

    def _profile_metrics(
        self,
        table: wx.ListCtrl,
        i: int,
        item: TransferProfile,
        run: TransferRun | None,
    ) -> None:
        """Refresh schedule/progress cells without rebuilding native rows or focus."""
        schedule = next(
            (s for s in self.schedules if s.schedule_id == item.profile_id),
            None,
        )
        schedule_text = (
            schedule_state_text(schedule.state, self._)
            if schedule
            else self._("Disabled")
        )
        if table.GetItemText(i, 7) != schedule_text:
            table.SetItem(i, 7, schedule_text)
        for column, metric in enumerate(("bytes", "total", "speed", "eta"), 3):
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
            if table.GetItemText(i, column) != display:
                table.SetItem(i, column, display)
