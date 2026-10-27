"""Native labelled schedule draft and selectable execution history."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from zoneinfo import ZoneInfoNotFoundError

import wx
import wx.lib.scrolledpanel as scrolled

from btclone.domain.models import Issue
from btclone.domain.scheduling import Occurrence, Schedule, ScheduleState, Trigger
from btclone.domain.transfers import TransferProfile
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.summary import Summary
from btclone.ui.transfer_text import profile_text


def state_text(state: ScheduleState, _: Callable[[str], str]) -> str:
    return {
        ScheduleState.ENABLED: _("Enabled"),
        ScheduleState.DISABLED: _("Disabled"),
        ScheduleState.PAUSED: _("Paused — review required"),
    }[state]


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
    ) -> None:
        self._ = _ = translation.gettext
        super().__init__(
            parent,
            title=_("Transfer schedule"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.original, self.submit = schedule, submit
        self.pending = False
        self.panel = panel = scrolled.ScrolledPanel(self)
        content = wx.BoxSizer(wx.VERTICAL)

        def field(label, factory):
            content.Add(wx.StaticText(panel, label=label), 0, wx.ALL, 6)
            # Windows associates preceding native static labels with inputs;
            # create the label before the control, including composite spinners.
            control = factory()
            content.Add(control, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
            control.SetName(label.replace("&", ""))
            return control

        self.enabled = wx.CheckBox(panel, label=_("&Enable this schedule"))
        self.enabled.SetValue(schedule.state == ScheduleState.ENABLED)
        content.Add(self.enabled, 0, wx.ALL, 6)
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
        self.zone = field(
            _("Time &zone (IANA, for example Europe/Berlin or UTC)"),
            lambda: wx.TextCtrl(panel, value=schedule.timezone),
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
        self.profile_details = field(
            _("Saved transfer profile"),
            lambda: wx.TextCtrl(
                panel,
                value=profile_text(schedule.profile, _, translation.language),
                style=wx.TE_MULTILINE | wx.TE_READONLY,
            ),
        )
        self.profile_details.SetMinSize(self.FromDIP((-1, 100)))
        self.rules = field(
            _("Schedule rules and automatic copy conditions"),
            lambda: wx.TextCtrl(
                panel,
                value=_(
                    "Schedules run only while btClone is running, including in the notification area. Missed times produce at most one run. Invalid local times during daylight-saving changes are skipped; repeated times run once. Event triggers use newly completed transfers only. Login requires Windows login startup.\n\nAutomatic copying requires a destination you exclusively control, with no independent writers during any run. rclone skips files it observes as existing; another writer's concurrently created file may still be overwritten. Leave automatic copying disabled if you cannot ensure exclusive access. Overwrites found in the preview, moves and syncs pause for a fresh review and confirmation. Running mounts, changed profiles or sources, missing credentials and failures pause the schedule. Re-enable explicitly after resolving the problem. No interrupted run is retried automatically."
                ),
                style=wx.TE_MULTILINE | wx.TE_READONLY,
            ),
        )
        self.rules.SetMinSize(self.FromDIP((-1, 160)))
        self.automatic = wx.CheckBox(
            panel,
            label=_("Automatically copy &new files (exclusive destination required)"),
        )
        self.automatic.SetValue(schedule.automatic_copy)
        content.Add(self.automatic, 0, wx.ALL, 6)
        details = state_text(schedule.state, _) + "\n" + issue_text(schedule.issue, _)
        if schedule.next_at:
            details += "\n" + _("Next due (UTC): %(time)s") % {
                "time": translation.time(datetime.fromisoformat(schedule.next_at))
            }
        for item in history:
            if item.schedule_id == schedule.schedule_id:
                details += "\n\n" + _(
                    "%(time)s · %(state)s\n%(issue)s\nTransfer run: %(run)s"
                ) % {
                    "time": translation.time(
                        datetime.fromisoformat(item.started_at).astimezone()
                    ),
                    "state": {
                        "preview": _("Preparing preview"),
                        "running": _("Running"),
                        "review": _("Review required"),
                        "succeeded": _("Completed"),
                        "failed": _("Failed / partial results possible"),
                        "interrupted": _("Interrupted / review required"),
                    }[item.state.value],
                    "issue": issue_text(item.issue, _),
                    "run": item.run_id or _("No recorded run"),
                }
        self.history = field(
            _("Schedule status and &history (latest 200 occurrences)"),
            lambda: wx.TextCtrl(
                panel, value=details, style=wx.TE_MULTILINE | wx.TE_READONLY
            ),
        )
        self.history.SetMinSize(self.FromDIP((-1, 130)))
        panel.SetSizer(content)
        panel.SetupScrolling(scroll_x=False)
        self.status = Summary(self)
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(panel, 1, wx.EXPAND)
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        layout.Add(self.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(layout)
        self.SetMinSize(self.FromDIP((500, 380)))
        self.SetSize(self.FromDIP((720, 700)))
        self.Bind(wx.EVT_BUTTON, self.save, id=wx.ID_OK)
        self.Bind(wx.EVT_BUTTON, self.cancel, id=wx.ID_CANCEL)
        self.Bind(wx.EVT_CLOSE, self.close)
        self.trigger.Bind(wx.EVT_CHOICE, self.update)
        self.update()
        self.enabled.SetFocus()
        self.CentreOnParent()

    def update(self, event: wx.Event | None = None) -> None:
        trigger = list(Trigger)[self.trigger.GetSelection()]
        self.interval.Enable(not self.pending and trigger == Trigger.INTERVAL)
        for control in (self.wall, self.zone):
            control.Enable(not self.pending and trigger == Trigger.DAILY)
        self.after.Enable(not self.pending and trigger == Trigger.SUCCESS)
        for control in (self.enabled, self.trigger, self.automatic):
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
        try:
            selection = self.after.GetSelection()
            result = replace(
                self.original,
                trigger=list(Trigger)[self.trigger.GetSelection()],
                interval_s=self.interval.GetValue() * 60,
                local_time=self.wall.GetValue(),
                timezone=self.zone.GetValue(),
                after_profile=self.predecessors[selection].profile_id
                if selection >= 0
                else "",
                automatic_copy=self.automatic.GetValue(),
                state=ScheduleState.ENABLED,
                next_at="",
                issue=Issue.NONE,
            )
            result.following(datetime.now(UTC))
        except ValueError, ZoneInfoNotFoundError:
            self.status.set_text(
                self._(
                    "Enter a valid trigger, interval, time zone and time. Event schedules need a different preceding profile."
                )
            )
            return
        self.pending = True
        self.update()
        self.submit(result, self)

    def failed(self, issue: Issue) -> None:
        self.pending = False
        self.status.set_text(issue_text(issue, self._))
        self.update()

    def cancel(self, event: wx.Event | None = None) -> None:
        if not self.pending:
            self.EndModal(wx.ID_CANCEL)

    def close(self, event: wx.CloseEvent) -> None:
        if self.pending:
            if event.CanVeto():
                event.Veto()
        else:
            self.EndModal(wx.ID_CANCEL)
