"""Native labelled schedule draft and selectable execution history."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.models import Issue
from btclone.domain.scheduling import (
    Occurrence,
    OccurrenceState,
    Schedule,
    ScheduleState,
    Trigger,
)
from btclone.domain.transfers import TransferProfile
from btclone.infrastructure.localization import Translation
from btclone.ui.config_dialog import source_text
from btclone.ui.messages import issue_text
from btclone.ui.summary import Summary
from btclone.ui.transfer_text import profile_text


def state_text(state: ScheduleState, _: Callable[[str], str]) -> str:
    return {
        ScheduleState.ENABLED: _("Enabled"),
        ScheduleState.DISABLED: _("Disabled"),
        ScheduleState.PAUSED: _("Paused — review required"),
    }[state]


def trigger_information(trigger: Trigger, _: Callable[[str], str]) -> str:
    """Explain when the selected trigger runs and how missed events are handled."""
    return {
        Trigger.INTERVAL: _(
            "Interval schedules wait the selected number of minutes before the first run. Each following interval starts when a run is dispatched. Missed intervals produce at most one run."
        ),
        Trigger.DAILY: _(
            "Daily schedules use local Windows time at the selected HH:MM. Missed times produce at most one run. Invalid daylight-saving times are skipped; repeated times run once. Changes to Windows time-zone settings recalculate the next future run."
        ),
        Trigger.LOGIN: _(
            "Enable automatic startup in btClone Setup. A newly enabled schedule first runs the next time you sign in to Windows. Restarting btClone during the same session does not repeat the run."
        ),
        Trigger.SUCCESS: _(
            "A successful transfer triggers this schedule only if it used the selected profile’s current settings. Renaming the profile has no effect. Previews and past runs do not count. Pending events are discarded when btClone exits."
        ),
    }[trigger]


def history_text(
    schedule: Schedule, history: tuple[Occurrence, ...], translation: Translation
) -> str:
    _ = translation.gettext
    states = {
        OccurrenceState.PREVIEW: _("Preparing preview"),
        OccurrenceState.RUNNING: _("Running"),
        OccurrenceState.REVIEW: _("Review required"),
        OccurrenceState.SUCCEEDED: _("Completed"),
        OccurrenceState.FAILED: _("Failed / partial results possible"),
        OccurrenceState.INTERRUPTED: _("Interrupted / review required"),
    }
    return "\n\n".join(
        _("%(time)s · %(state)s\n%(issue)s\nTransfer run: %(run)s")
        % {
            "time": translation.time(datetime.fromisoformat(item.started_at)),
            "state": states[item.state],
            "issue": issue_text(item.issue, _),
            "run": item.run_id or _("No recorded run"),
        }
        for item in history
        if item.schedule_id == schedule.schedule_id
    ) or _("This schedule has no recorded occurrences.")


def read_only_field(
    parent: wx.Window, layout: wx.BoxSizer, label: str, value: str, *, proportion: int
) -> wx.TextCtrl:
    layout.Add(wx.StaticText(parent, label=label), 0, wx.ALL, 6)
    control = wx.TextCtrl(parent, value=value, style=wx.TE_MULTILINE | wx.TE_READONLY)
    layout.Add(control, proportion, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
    return control


class ScheduleDialog(wx.Dialog):
    """No I/O in widgets; Cancel keeps the complete original schedule untouched."""

    def __init__(
        self,
        parent: wx.Window,
        translation: Translation,
        schedule: Schedule,
        profiles: tuple[TransferProfile, ...],
        history: tuple[Occurrence, ...],
        submit: Callable[[Schedule, ScheduleDialog], None],
        activation: Schedule | None = None,
    ) -> None:
        self._ = _ = translation.gettext
        super().__init__(
            parent,
            title=_("Transfer schedule"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.original, self.submit = schedule, submit
        self.activation = activation or schedule
        self.pending = False
        self.notebook = wx.Notebook(self)
        self.panel = panel = scrolled.ScrolledPanel(self.notebook)
        content = wx.BoxSizer(wx.VERTICAL)
        self.notebook.AddPage(panel, _("Settings"))
        due = (
            translation.time(datetime.fromisoformat(schedule.next_at))
            if schedule.next_at and schedule.state == ScheduleState.ENABLED
            else _("No time scheduled")
        )
        saved = [
            state_text(schedule.state, _),
            _("Next due (local Windows time): %(time)s") % {"time": due},
        ]
        if schedule.issue != Issue.NONE:
            saved.append(issue_text(schedule.issue, _))
        if activation is not None:
            saved.insert(
                0,
                _(
                    "The configuration source changed. Enabling this schedule will use %(source)s at %(path)s. Relative paths will use %(cwd)s."
                )
                % {
                    "source": source_text(activation.source, _),
                    "path": activation.path,
                    "cwd": activation.cwd,
                },
            )
        self.saved_status = read_only_field(
            panel, content, _("Saved schedule status"), "\n".join(saved), proportion=0
        )
        self.saved_status.SetMinSize(self.FromDIP((-1, 86)))

        self.trigger_labels: dict[wx.Window, wx.StaticText] = {}

        def field(label, factory):
            caption = wx.StaticText(panel, label=label)
            content.Add(caption, 0, wx.ALL, 6)
            # Windows associates preceding native static labels with inputs;
            # create the label before the control, including composite spinners.
            control = factory()
            content.Add(control, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
            self.trigger_labels[control] = caption
            return control

        self.enabled = wx.CheckBox(
            panel,
            label=_("&Enable this schedule with the current configuration source")
            if activation is not None
            else _("&Enable this schedule"),
        )
        self.enabled.SetValue(self.activation.state == ScheduleState.ENABLED)
        content.Add(self.enabled, 0, wx.ALL, 6)
        self.execution = Summary(
            panel,
            _(
                "When due, this schedule runs the transfer without confirmation. It can overwrite, move or delete files even while mounts are active. Avoid editing the same files during a run."
            ),
        )
        content.Add(self.execution, 0, wx.EXPAND | wx.ALL, 6)
        self.trigger = field(
            _("&Trigger"),
            lambda: wx.Choice(
                panel,
                choices=[
                    _("Interval"),
                    _("Daily at a local time"),
                    _("Windows login"),
                    _("After a successful transfer"),
                ],
            ),
        )
        self.trigger.SetSelection(list(Trigger).index(schedule.trigger))
        self.interval = field(
            _("Interval in &minutes"),
            lambda: wx.SpinCtrl(
                panel, min=1, max=525600, initial=max(1, schedule.interval_s // 60)
            ),
        )
        self.wall = field(
            _("Local t&ime (HH:MM)"),
            lambda: wx.TextCtrl(panel, value=schedule.local_time),
        )
        self.predecessors = [
            p for p in profiles if p.profile_id != schedule.schedule_id
        ]
        self.after = field(
            _("Preceding &profile"),
            lambda: wx.Choice(panel, choices=[p.name for p in self.predecessors]),
        )
        self.after.SetSelection(
            next(
                (
                    i
                    for i, p in enumerate(self.predecessors)
                    if p.profile_id == schedule.after_profile
                ),
                0 if self.predecessors and not schedule.after_profile else wx.NOT_FOUND,
            )
        )
        self.timing = Summary(panel)
        content.Add(self.timing, 0, wx.EXPAND | wx.ALL, 6)
        guidance = Summary(
            panel,
            _(
                "btClone must stay running, including in the notification area. Errors, interruptions or changed profiles or sources pause the schedule; resolve the problem and enable it again."
            ),
        )
        content.Add(guidance, 0, wx.EXPAND | wx.ALL, 6)
        panel.SetSizer(content)
        panel.SetupScrolling(scroll_x=False)
        self.profile_details = self.details_page(
            _("Profile"),
            _("Saved transfer profile"),
            profile_text(schedule.profile, _, translation.language),
        )
        self.history = self.details_page(
            _("History"),
            _("Schedule history (latest 200 occurrences)"),
            history_text(schedule, history, translation),
        )
        self.status = Summary(self)
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(self.notebook, 1, wx.EXPAND | wx.ALL, 8)
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        layout.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(layout)
        self.SetMinSize(self.FromDIP((500, 380)))
        self.SetSize(self.FromDIP((680, 550)))
        self.Bind(wx.EVT_BUTTON, self.save, id=wx.ID_OK)
        self.Bind(wx.EVT_BUTTON, self.cancel, id=wx.ID_CANCEL)
        self.Bind(wx.EVT_CLOSE, self.close)
        self.trigger.Bind(wx.EVT_CHOICE, self.update)
        self.update()
        self.enabled.SetFocus()
        self.CentreOnParent()

    def details_page(self, title: str, label: str, value: str) -> wx.TextCtrl:
        page = wx.Panel(self.notebook)
        layout = wx.BoxSizer(wx.VERTICAL)
        control = read_only_field(page, layout, label, value, proportion=1)
        page.SetSizer(layout)
        self.notebook.AddPage(page, title)
        return control

    def update(self, event: wx.Event | None = None) -> None:
        trigger = list(Trigger)[self.trigger.GetSelection()]
        information = trigger_information(trigger, self._)
        if self.timing.text != information:
            self.timing.set_text(information)
        for control, applies_to in (
            (self.interval, Trigger.INTERVAL),
            (self.wall, Trigger.DAILY),
            (self.after, Trigger.SUCCESS),
        ):
            visible = trigger == applies_to
            self.trigger_labels[control].Show(visible)
            control.Show(visible)
            control.Enable(visible and not self.pending)
        self.panel.Layout()
        self.panel.FitInside()
        for control in (self.enabled, self.trigger):
            control.Enable(not self.pending)
        for identity in (wx.ID_OK, wx.ID_CANCEL):
            self.FindWindowById(identity).Enable(not self.pending)

    def save(self, event: wx.Event | None = None) -> None:
        if self.pending:
            return
        if not self.enabled.GetValue():
            # Revocation must not depend on valid edited fields or on a deleted
            # predecessor still being available in the current profile list.
            self.pending = True
            self.update()
            self.submit(
                replace(
                    self.original,
                    state=ScheduleState.DISABLED,
                    next_at="",
                    issue=Issue.NONE,
                ),
                self,
            )
            return
        trigger = list(Trigger)[self.trigger.GetSelection()]
        selection = self.after.GetSelection()
        try:
            result = replace(
                self.activation,
                trigger=trigger,
                interval_s=self.interval.GetValue() * 60
                if trigger == Trigger.INTERVAL
                else self.original.interval_s,
                local_time=self.wall.GetValue()
                if trigger == Trigger.DAILY
                else self.original.local_time,
                after_profile=(
                    self.predecessors[selection].profile_id if selection >= 0 else ""
                )
                if trigger == Trigger.SUCCESS
                else self.original.after_profile,
                state=ScheduleState.ENABLED,
                next_at="",
                issue=Issue.NONE,
            )
        except ValueError:
            self.notebook.SetSelection(0)
            control = {
                Trigger.INTERVAL: self.interval,
                Trigger.DAILY: self.wall,
                Trigger.SUCCESS: self.after,
            }.get(trigger, self.trigger)
            control.SetFocus()
            self.status.set_text(
                self._(
                    "Review the setting for the selected trigger. Enter a valid interval or time, or select a preceding profile."
                )
            )
            return
        self.pending = True
        self.update()
        self.submit(result, self)

    def failed(self, issue: Issue) -> None:
        self.pending = False
        enable_again = issue in {Issue.SCHEDULE_CHANGED, Issue.SCHEDULE_PROFILE_CHANGED}
        if enable_again:
            self.enabled.SetValue(False)
            self.notebook.SetSelection(0)
        self.status.set_text(issue_text(issue, self._))
        self.update()
        if enable_again:
            self.enabled.SetFocus()

    def cancel(self, event: wx.Event | None = None) -> None:
        if not self.pending:
            self.EndModal(wx.ID_CANCEL)

    def close(self, event: wx.CloseEvent) -> None:
        if self.pending:
            if event.CanVeto():
                event.Veto()
        else:
            self.EndModal(wx.ID_CANCEL)
