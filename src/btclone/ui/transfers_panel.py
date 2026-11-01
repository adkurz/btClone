"""Native job and history lists with stable selection and selectable details."""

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
from btclone.ui.transfer_text import profile_text as profile_text
from btclone.ui.transfer_text import review_text as review_text
from btclone.ui.transfer_text import run_state_text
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
        layout.Add(wx.StaticText(self, label=_("Transfer profiles")), 0, wx.ALL, 8)
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, caption in enumerate(
            (
                _("Profile"),
                _("Operation"),
                _("State"),
                _("Transferred"),
                _("Total"),
                _("Speed"),
                _("ETA seconds"),
                _("Schedule"),
            )
        ):
            self.table.InsertColumn(i, caption, width=self.FromDIP(220))
        layout.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)
        self.status = Summary(
            self,
            _(
                "Use Transfer > Add to prepare a real job. Preview is required before every start. Only one transfer runs at a time; running mounts require an additional start confirmation."
            ),
        )
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        layout.Add(
            wx.StaticText(self, label=_("Run history (newest first)")), 0, wx.ALL, 8
        )
        self.history = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, caption in enumerate((_("Profile"), _("State"), _("Started"))):
            self.history.InsertColumn(i, caption, width=self.FromDIP(220))
        layout.Add(self.history, 1, wx.EXPAND | wx.ALL, 8)
        paging = wx.BoxSizer(wx.HORIZONTAL)
        self.newest = wx.Button(self, label=_("Ne&west runs"))
        self.older = wx.Button(self, label=_("&Older runs"))
        paging.Add(self.newest, 0, wx.ALL, 8)
        paging.Add(self.older, 0, wx.ALL, 8)
        layout.Add(paging, 0, wx.ALIGN_RIGHT)
        self.SetSizer(layout)

    def selected(self) -> TransferProfile | None:
        row = self.table.GetFirstSelected()
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def render(
        self,
        rows: tuple[TransferProfile, ...],
        runs: tuple[TransferRun, ...],
        latest: tuple[TransferRun, ...] | None = None,
        schedules: tuple[Schedule, ...] | None = None,
    ) -> None:
        selection = self.selected()
        history_row = self.history.GetFirstSelected()
        history_id = (
            self.runs[history_row].run_id if 0 <= history_row < len(self.runs) else None
        )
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
                    {
                        TransferKind.COPY: self._("Copy"),
                        TransferKind.MOVE: self._("Move"),
                        TransferKind.SYNC: self._("One-way sync"),
                        TransferKind.BISYNC: self._("Bisync"),
                    }[item.kind]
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
                    for column, metric in enumerate(
                        ("bytes", "total", "speed", "eta"), 3
                    ):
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
                            else byte_size(
                                value, self.translation.language, self.size_unit
                            )
                            if metric != "eta"
                            else format_decimal(value, locale=self.translation.language)
                        )
                        if metric == "speed" and value is not None:
                            display = self._("%(size)s/s") % {"size": display}
                        if table.GetItemText(i, column) != display:
                            table.SetItem(i, column, display)
                chosen = bool(
                    selection
                    and isinstance(item, TransferProfile)
                    and selection.profile_id == item.profile_id
                ) or bool(isinstance(item, TransferRun) and history_id == item.run_id)
                if bool(table.GetItemState(i, wx.LIST_STATE_SELECTED)) != chosen:
                    table.Select(i, chosen)
                identity = (
                    item.profile_id
                    if isinstance(item, TransferProfile)
                    else item.run_id
                )
                if focused.get(table) == identity and table.GetFocusedItem() != i:
                    table.Focus(i)
