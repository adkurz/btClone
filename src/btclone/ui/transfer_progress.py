"""Native progress indicators and persistent temporary transfer measurements."""

import wx
from babel.dates import format_timedelta

from btclone.domain.models import Issue, SizeUnit
from btclone.domain.transfers import TransferRun, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.transfer_metrics import byte_size, percentage_text, transfer_percentage
from btclone.ui.transfer_text import operation_text, run_state_text


class TransferGauge(wx.Gauge):
    def __init__(self, parent: wx.Window, caption: str) -> None:
        super().__init__(parent, range=100, name=caption)
        self._pulsing = False
        self.Hide()

    def render(self, percentage: int | None, *, active: bool) -> bool:
        """Animate unknown progress and report whether layout needs updating."""
        changed = self.Show(active)
        if active and percentage is None:
            if not self._pulsing:
                self.Pulse()
                self._pulsing = True
        else:
            value = (percentage or 0) if active else 0
            if self._pulsing or self.GetValue() != value:
                self.SetValue(value)
                self._pulsing = False
        return changed


class TransferProgressPanel(wx.Panel):
    def __init__(
        self, parent: wx.Window, translation: Translation, *, return_focus: wx.Window
    ) -> None:
        super().__init__(parent)
        self.translation = translation
        self.run: TransferRun | None = None
        self.launch_issue = Issue.NONE
        self._return_focus = return_focus
        self._dismissed_draft_id = ""
        _ = translation.gettext
        caption = _("Te&mporary transfer")
        self.mnemonic = caption.replace("&&", "").partition("&")[2][:1]
        group = wx.StaticBoxSizer(wx.VERTICAL, self, caption)
        box = group.GetStaticBox()
        label = wx.StaticText(box, label=_("Transfer progress"))
        self.gauge = TransferGauge(box, label.GetLabel())
        self.metrics = wx.ListCtrl(
            box,
            style=wx.LC_REPORT | wx.LC_SINGLE_SEL,
            name=label.GetLabel(),
        )
        self.metrics.InsertColumn(0, _("Field"))
        self.metrics.InsertColumn(1, _("Value"))
        labels = (
            _("Status"),
            _("Transferred"),
            _("Progress"),
            _("Speed"),
            _("Remaining time"),
        )
        for index, text in enumerate(labels):
            self.metrics.InsertItem(index, text)
        self.metrics.SetColumnWidth(0, wx.LIST_AUTOSIZE)
        # The last row's position includes the native header. Leave room for
        # a horizontal scrollbar when a long status exceeds the window width.
        rows_bottom = self.metrics.GetItemRect(len(labels) - 1).GetBottom() + 1
        scrollbar = wx.SystemSettings.GetMetric(wx.SYS_HSCROLL_Y, self.metrics)
        self.metrics.SetMinSize((1, rows_bottom + scrollbar + self.FromDIP(6)))
        self.metrics.Select(0)
        self.metrics.Focus(0)
        self.details = wx.Button(box, label=_("Run detai&ls..."))
        self.cancel = wx.Button(box, label=_("&Cancel transfer..."))
        self.hide_area = wx.Button(box, label=_("Hide area"))
        self.hide_area.Bind(wx.EVT_BUTTON, self._dismiss)
        self.hide_area.Hide()
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        gap = self.FromDIP(6)
        buttons.Add(self.details, 0, wx.RIGHT, gap)
        buttons.Add(self.cancel)
        buttons.Add(self.hide_area, 0, wx.LEFT, gap)
        for item in (label, self.gauge, self.metrics, buttons):
            group.Add(item, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, gap)
        self.SetSizer(group)
        self.Hide()

    def focus_metrics(self, event: wx.CommandEvent) -> None:
        """Focus the selected measurement when the group is visible."""
        if self.IsShownOnScreen():
            self.metrics.SetFocus()

    def set_run(self, run: TransferRun) -> None:
        """Keep the confirmed review until its actual run is available."""
        # The review and execution have different run IDs for the same draft.
        if run.profile.profile_id == self._dismissed_draft_id:
            return
        self.run = run
        self.launch_issue = Issue.NONE

    def _dismiss(self, event: wx.CommandEvent) -> None:
        if self.run is None or not self.hide_area.IsShownOnScreen():
            return
        focus = wx.Window.FindFocus()
        restore_focus = focus is not None and self.IsDescendant(focus)
        self._dismissed_draft_id = self.run.profile.profile_id
        self.run = None
        self.Hide()
        self.GetParent().Layout()
        if restore_focus:
            self._return_focus.SetFocus()

    def refresh(
        self,
        size_unit: SizeUnit,
        *,
        can_cancel: bool,
        cancel_requested: bool,
        launch_active: bool = False,
    ) -> None:
        run = self.run
        if run is None:
            return
        _ = self.translation.gettext
        if self.launch_issue != Issue.NONE:
            state = issue_text(self.launch_issue, _)
        elif cancel_requested or run.state == TransferState.CANCELLING:
            state = _(
                "Cancellation requested; waiting for the owned process to exit. Completed changes cannot be undone."
            )
        elif run.preview:
            state = _("Preparing transfer")
        else:
            state = run_state_text(run, _)
        status = _("%(operation)s · %(state)s") % {
            "operation": operation_text(run.profile.kind, _),
            "state": state,
        }
        percentage = transfer_percentage(run)
        self._update_values(
            (status, *self._measurement_values(run, size_unit, percentage))
        )
        gauge_changed = self.gauge.render(
            percentage,
            active=self.launch_issue == Issue.NONE
            and (run.preview or run.state.active),
        )
        finished = (
            self.launch_issue != Issue.NONE and not launch_active
            if run.preview
            else not run.state.active
        )
        hide_changed = self.hide_area.Show(finished)
        if self.Show() or gauge_changed or hide_changed:
            self.GetParent().Layout()
            self.Layout()
        self.details.Enable(not run.preview)
        if self.cancel.IsEnabled() != can_cancel:
            if not can_cancel and self.cancel.HasFocus():
                (self.details if self.details.IsEnabled() else self.metrics).SetFocus()
            self.cancel.Enable(can_cancel)

    def _update_values(self, values: tuple[str, ...]) -> None:
        changed = False
        for index, text in enumerate(values):
            if self.metrics.GetItemText(index, 1) != text:
                self.metrics.SetItem(index, 1, text)
                changed = True
        if changed:
            self.metrics.SetColumnWidth(1, wx.LIST_AUTOSIZE)

    def _measurement_values(
        self, run: TransferRun, size_unit: SizeUnit, percentage: int | None
    ) -> tuple[str, ...]:
        _ = self.translation.gettext
        language = self.translation.language
        unknown = _("Unknown")
        transferred = unknown
        speed = eta = unknown
        m = run.metrics
        if not run.preview and m.bytes is not None:
            amount = byte_size(m.bytes, language, size_unit)
            if m.total is None:
                transferred = amount
            else:
                transferred = _("%(bytes)s of %(total)s") % {
                    "bytes": amount,
                    "total": byte_size(m.total, language, size_unit),
                }
        if run.state == TransferState.RUNNING:
            if m.speed is not None:
                speed = _("%(size)s/s") % {
                    "size": byte_size(m.speed, language, size_unit)
                }
            if m.eta is not None:
                eta = format_timedelta(int(m.eta), format="short", locale=language)
        elif not run.preview and not run.state.active:
            speed = eta = _("Unavailable")
        return (
            transferred,
            percentage_text(percentage, self.translation),
            speed,
            eta,
        )
