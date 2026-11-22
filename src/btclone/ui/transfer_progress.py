"""Persistent native progress for a confirmed temporary transfer."""

import wx
from babel.dates import format_timedelta
from babel.numbers import format_percent

from btclone.domain.models import Issue, SizeUnit
from btclone.domain.transfers import TransferRun, TransferState
from btclone.infrastructure.localization import Translation
from btclone.ui.messages import issue_text
from btclone.ui.transfer_metrics import byte_size
from btclone.ui.transfer_text import operation_text, run_state_text


class TransferProgressPanel(wx.Panel):
    def __init__(self, parent: wx.Window, translation: Translation) -> None:
        super().__init__(parent)
        self.translation = translation
        self.run: TransferRun | None = None
        self.launch_issue = Issue.NONE
        self._rows: tuple[str, ...] = ()
        _ = translation.gettext
        caption = _("Te&mporary transfer")
        self.mnemonic = caption.replace("&&", "").partition("&")[2][:1]
        group = wx.StaticBoxSizer(wx.VERTICAL, self, caption)
        box = group.GetStaticBox()
        label = wx.StaticText(box, label=_("Transfer progress"))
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
        self.metrics.Bind(wx.EVT_LIST_ITEM_FOCUSED, self._measurement_focus_changed)
        self.metrics.Bind(wx.EVT_KILL_FOCUS, self._measurement_focus_changed)
        self.details = wx.Button(box, label=_("Run detai&ls..."))
        self.cancel = wx.Button(box, label=_("&Cancel transfer"))
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        gap = self.FromDIP(6)
        buttons.Add(self.details, 0, wx.RIGHT, gap)
        buttons.Add(self.cancel)
        for item in (label, self.metrics, buttons):
            group.Add(item, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, gap)
        self.SetSizer(group)
        self.Hide()

    def focus_metrics(self, event: wx.CommandEvent) -> None:
        """Read the latest value on entry or when Alt+M is pressed again."""
        if self.IsShownOnScreen():
            self._update_measurements(include_focused=True)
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
        self._rows = (status, *self._measurement_rows(run, size_unit))
        self._update_measurements()
        if not self.IsShown():
            self.Show()
            self.GetParent().Layout()
        self.details.Enable(not run.preview)
        if self.cancel.IsEnabled() != can_cancel:
            if not can_cancel and self.cancel.HasFocus():
                (self.details if self.details.IsEnabled() else self.metrics).SetFocus()
            self.cancel.Enable(can_cancel)

    def _measurement_focus_changed(self, event: wx.ListEvent | wx.FocusEvent) -> None:
        event.Skip()
        wx.CallAfter(self._update_measurements)

    def _update_measurements(self, *, include_focused: bool = False) -> None:
        if not self or self.IsBeingDeleted():
            return
        reading = self.metrics.GetFocusedItem() if self.metrics.HasFocus() else -1
        changed = False
        for index, text in enumerate(self._rows):
            # Native list items announce name changes. Hold the measurement being read.
            if index > 0 and index == reading and not include_focused:
                continue
            if self.metrics.GetItemText(index) != text:
                self.metrics.SetItemText(index, text)
                changed = True
        if changed:
            self.metrics.SetColumnWidth(0, wx.LIST_AUTOSIZE)

    def _measurement_rows(
        self, run: TransferRun, size_unit: SizeUnit
    ) -> tuple[str, ...]:
        _ = self.translation.gettext
        language = self.translation.language
        unknown = _("Unknown")
        transferred = _("Transferred: %(size)s") % {"size": unknown}
        percent = speed = eta = unknown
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
                if m.total > 0:
                    percentage = min(100, m.bytes * 100 // m.total)
                    percent = format_percent(
                        percentage / 100, format="0 %", locale=language
                    )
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
            _("Progress: %(percent)s") % {"percent": percent},
            _("Speed: %(speed)s") % {"speed": speed},
            _("Remaining time: %(time)s") % {"time": eta},
        )
