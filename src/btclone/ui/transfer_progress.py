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
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self.translation = translation
        self.run: TransferRun | None = None
        self.launch_issue = Issue.NONE
        _ = translation.gettext
        caption = _("Te&mporary transfer")
        self.mnemonic = caption.replace("&&", "").partition("&")[2][:1]
        group = wx.StaticBoxSizer(wx.VERTICAL, self, caption)
        box = group.GetStaticBox()
        label = wx.StaticText(box, label=_("Transfer progress"))
        self.gauge = TransferGauge(box, label.GetLabel())
        self.metrics = wx.ListCtrl(
            box,
            style=wx.LC_REPORT | wx.LC_NO_HEADER | wx.LC_SINGLE_SEL,
            name=label.GetLabel(),
        )
        self.metrics.InsertColumn(0, label.GetLabel())
        for index in range(5):
            self.metrics.InsertItem(index, "")
        self.metrics.SetMinSize(
            (
                1,
                self.metrics.GetItemRect(0).height * self.metrics.GetItemCount()
                + self.FromDIP(6),
            )
        )
        self.metrics.Select(0)
        self.metrics.Focus(0)
        self.details = wx.Button(box, label=_("Run detai&ls..."))
        self.cancel = wx.Button(box, label=_("&Cancel transfer"))
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        gap = self.FromDIP(6)
        buttons.Add(self.details, 0, wx.RIGHT, gap)
        buttons.Add(self.cancel)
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
        self.run = run
        self.launch_issue = Issue.NONE

    def refresh(
        self, size_unit: SizeUnit, *, can_cancel: bool, cancel_requested: bool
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
        status = _("Status: %(operation)s · %(state)s") % {
            "operation": operation_text(run.profile.kind, _),
            "state": state,
        }
        percentage = transfer_percentage(run)
        self._update_measurements(
            (status, *self._measurement_rows(run, size_unit, percentage))
        )
        gauge_changed = self.gauge.render(
            percentage,
            active=self.launch_issue == Issue.NONE
            and (run.preview or run.state.active),
        )
        if self.Show() or gauge_changed:
            self.GetParent().Layout()
        self.details.Enable(not run.preview)
        if self.cancel.IsEnabled() != can_cancel:
            if not can_cancel and self.cancel.HasFocus():
                (self.details if self.details.IsEnabled() else self.metrics).SetFocus()
            self.cancel.Enable(can_cancel)

    def _update_measurements(self, rows: tuple[str, ...]) -> None:
        changed = False
        for index, text in enumerate(rows):
            if self.metrics.GetItemText(index) != text:
                self.metrics.SetItemText(index, text)
                changed = True
        if changed:
            self.metrics.SetColumnWidth(0, wx.LIST_AUTOSIZE)

    def _measurement_rows(
        self, run: TransferRun, size_unit: SizeUnit, percentage: int | None
    ) -> tuple[str, ...]:
        _ = self.translation.gettext
        language = self.translation.language
        unknown = _("Unknown")
        transferred = _("Transferred: %(size)s") % {"size": unknown}
        speed = eta = unknown
        m = run.metrics
        if not run.preview and m.bytes is not None:
            amount = byte_size(m.bytes, language, size_unit)
            if m.total is None:
                transferred = _("Transferred: %(size)s") % {"size": amount}
            else:
                transferred = _("Transferred: %(bytes)s of %(total)s") % {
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
            _("Progress: %(percent)s")
            % {"percent": percentage_text(percentage, self.translation)},
            _("Speed: %(speed)s") % {"speed": speed},
            _("Remaining time: %(time)s") % {"time": eta},
        )
