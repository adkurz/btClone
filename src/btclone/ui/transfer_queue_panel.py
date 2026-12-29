"""Accessible transfer queue with stable selection and measured transfer progress."""

import wx
from babel.dates import format_timedelta

from btclone.domain.models import SizeUnit
from btclone.domain.scheduling import Trigger
from btclone.domain.transfer_queue import QueueEntry, QueueSnapshot, QueueState
from btclone.domain.transfers import TransferRun, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.summary import Summary
from btclone.ui.transfer_metrics import byte_size, percentage_text, transfer_percentage
from btclone.ui.transfer_text import operation_text, run_state_text
from btclone.ui.transfers_panel import _render_rows

type JobRow = QueueEntry | TransferRun


def job_id(row: JobRow) -> str:
    return row.run_id if isinstance(row, TransferRun) else row.entry_id


class TransferQueuePanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self.translation = translation
        self._ = _ = translation.gettext
        self.snapshot = QueueSnapshot()
        self.rows: tuple[JobRow, ...] = ()
        self.direct_count = 0
        self.runs: dict[str, TransferRun] = {}
        self.size_unit = SizeUnit.AUTOMATIC
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(
            wx.StaticText(self, label=_("Transfer jobs")), 0, wx.LEFT | wx.TOP, 8
        )
        self.table = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        for i, (label, width) in enumerate(
            (
                (_("Position"), 70),
                (_("Job"), 170),
                (_("Operation"), 140),
                (_("State"), 175),
                (_("Progress"), 95),
                (_("Speed"), 110),
                (_("Remaining time"), 140),
                (_("Trigger"), 165),
            )
        ):
            self.table.InsertColumn(i, label, width=self.FromDIP(width))
        layout.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)
        self.status = Summary(self)
        layout.Add(self.status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        controls = wx.BoxSizer(wx.HORIZONTAL)
        self.pause = wx.Button(self, label=_("Pause queue"))
        self.pause_all = wx.Button(self, label=_("Pause all jobs"))
        self.pause_all.Hide()
        self.clear = wx.Button(self, label=_("Clear queue..."))
        self.details = wx.Button(self, label=_("Job details..."))
        for button in (self.pause, self.pause_all, self.clear, self.details):
            controls.Add(button, 0, wx.ALL, 6)
        layout.Add(controls, 0, wx.EXPAND)
        self.on_error = wx.CheckBox(self, label=_("Pause the queue if a job fails"))
        self.resume = wx.CheckBox(
            self, label=_("Automatically resume a running queue when btClone starts")
        )
        for control in (self.on_error, self.resume):
            layout.Add(control, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.SetSizer(layout)
        self.Enable(False)

    def selected(self) -> JobRow | None:
        index = self.table.GetFirstSelected()
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def render(
        self,
        snapshot: QueueSnapshot,
        run: TransferRun | None,
        unit: SizeUnit,
        runs: dict[str, TransferRun] | None = None,
    ) -> None:
        previous, self.snapshot = self.snapshot, snapshot
        self.runs = runs or ({run.run_id: run} if run else {})
        self.size_unit = unit
        if previous.restored != snapshot.restored:
            self.pause_all.Show(snapshot.restored)
        if previous.paused != snapshot.paused:
            self.pause.SetLabel(
                self._("Resume queue") if snapshot.paused else self._("Pause queue")
            )
        if self.on_error.GetValue() != snapshot.pause_on_error:
            self.on_error.SetValue(snapshot.pause_on_error)
        if self.resume.GetValue() != snapshot.auto_resume:
            self.resume.SetValue(snapshot.auto_resume)
        # A direct run can be inspected or cancelled, but never becomes a
        # persistent queue claim or changes the order of pending jobs.
        claimed = {e.entry_id for e in snapshot.active_entries}
        direct = tuple(
            r
            for r in self.runs.values()
            if not r.preview and r.state.active and r.run_id not in claimed
        )
        self.direct_count = len(direct)
        old_rows, self.rows = self.rows, (*direct, *snapshot.entries)
        rows = self.rows
        selected = self.table.GetFirstSelected()
        positions = {job_id(e): i for i, e in enumerate(rows, 1)}
        _render_rows(
            self.table,
            old_rows,
            rows,
            job_id,
            lambda e: self.cells(e, positions[job_id(e)]),
        )
        if rows and selected >= 0 and self.selected() is None:
            index = min(selected, len(rows) - 1)
            self.table.Select(index)
            self.table.Focus(index)
        if self.selected() and self.table.HasFocus():
            self.table.EnsureVisible(self.table.GetFirstSelected())
        waiting = sum(e.state == QueueState.WAITING for e in snapshot.entries)
        active = len(claimed) + self.direct_count
        text = self._(
            "%(state)s · Active: %(active)d · Waiting: %(waiting)d · On hold or requiring action: %(held)d"
        ) % {
            "state": self._("Manual jobs paused after restart")
            if snapshot.restored
            else self._("Queue paused")
            if snapshot.paused
            else self._("Queue enabled"),
            "active": active,
            "waiting": waiting,
            "held": len(rows) - active - waiting,
        }
        if self.status.text != text:
            self.status.set_text(text)
        self.Layout()

    def state_text(self, entry: QueueEntry) -> str:
        _ = self._
        if entry.state == QueueState.WAITING:
            blocker = dict(self.snapshot.blockers).get(entry.entry_id)
            active = self.runs.get(blocker) if blocker else None
            if active:
                return _("Waiting for %(job)s") % {
                    "job": _("Temporary transfer")
                    if active.temporary
                    else active.profile.name
                }
        return {
            QueueState.WAITING: _("Waiting"),
            QueueState.HELD: _("On hold"),
            QueueState.REVIEW: _("Review required"),
            QueueState.BLOCKED: _("Action required"),
            QueueState.RUNNING: _("Preparing transfer"),
            QueueState.INTERRUPTED: _("Interrupted – check both directories"),
        }[entry.state]

    def trigger_text(self, entry: JobRow) -> str:
        _ = self._
        if entry.temporary:
            return _("Temporary transfer")
        if isinstance(entry, TransferRun):
            return _("Started directly")
        if entry.trigger:
            return {
                Trigger.INTERVAL: _("Interval"),
                Trigger.DAILY: _("Daily"),
                Trigger.LOGIN: _("Windows login"),
                Trigger.SUCCESS: _("After successful transfer"),
            }[entry.trigger]
        return _("Queued manually")

    def cells(self, entry: JobRow, position: int) -> tuple[str, ...]:
        _ = self._
        progress = speed = eta = ""
        run = self.runs.get(job_id(entry))
        if run and run.run_id == job_id(entry) and run.state.active:
            state = run_state_text(run, _)
            progress = percentage_text(transfer_percentage(run), self.translation)
            speed = eta = _("Unknown")
            language = self.translation.language
            if run.state == TransferState.RUNNING:
                if run.metrics.speed is not None:
                    speed = _("%(size)s/s") % {
                        "size": byte_size(run.metrics.speed, language, self.size_unit)
                    }
                if run.metrics.eta is not None:
                    eta = format_timedelta(
                        int(run.metrics.eta), format="short", locale=language
                    )
        elif isinstance(entry, QueueEntry):
            state = self.state_text(entry)
        else:
            state = run_state_text(entry, _)
        return (
            str(position),
            _("Temporary transfer") if entry.temporary else entry.profile.name,
            operation_text(entry.profile.kind, _),
            state,
            progress,
            speed,
            eta,
            self.trigger_text(entry),
        )
