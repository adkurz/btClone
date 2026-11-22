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
        _ = translation.gettext
        caption = _("Te&mporary transfer")
        self.mnemonic = caption.replace("&&", "").partition("&")[2][:1]
        group = wx.StaticBoxSizer(wx.VERTICAL, self, caption)
        box = group.GetStaticBox()
        self.status = wx.StaticText(box)
        self.metrics = wx.StaticText(box)
        self.metrics.Hide()
        self._text = ("", "")
        self._width = 0
        self.details = wx.Button(box, label=_("Run detai&ls..."))
        self.cancel = wx.Button(box, label=_("&Cancel transfer"))
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        gap = self.FromDIP(6)
        buttons.Add(self.details, 0, wx.RIGHT, gap)
        buttons.Add(self.cancel)
        for item in (self.status, self.metrics, buttons):
            group.Add(item, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, gap)
        self.SetSizer(group)
        self.Bind(wx.EVT_SIZE, self._resize)
        self.Hide()

    def focus_actions(self, event: wx.CommandEvent) -> None:
        """Enter the visible group at its first available action."""
        if self.IsShownOnScreen():
            if self.details.IsEnabled():
                self.details.SetFocus()
            elif self.cancel.IsEnabled():
                self.cancel.SetFocus()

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
        status = _("%(operation)s · %(state)s") % {
            "operation": operation_text(run.profile.kind, _),
            "state": state,
        }
        metrics = "" if run.preview else self._metrics_text(run, size_unit)
        if self._text != (status, metrics):
            previous = self._text
            self._text = (status, metrics)
            self._wrap(previous)
            self.Show()
            self.GetParent().Layout()
        self.details.Enable(not run.preview)
        if self.cancel.IsEnabled() != can_cancel:
            if not can_cancel and self.details.IsEnabled() and self.cancel.HasFocus():
                self.details.SetFocus()
            self.cancel.Enable(can_cancel)

    def _resize(self, event: wx.SizeEvent) -> None:
        if self.IsShown() and self._wrap_width() != self._width:
            self._wrap()
            self.GetParent().Layout()
        event.Skip()

    def _wrap_width(self) -> int:
        return max(1, self.GetParent().GetClientSize().width - self.FromDIP(42))

    def _wrap(self, previous: tuple[str, str] = ("", "")) -> None:
        width = self._wrap_width()
        for label, value, old in zip(
            (self.status, self.metrics), self._text, previous, strict=True
        ):
            if value != old or width != self._width:
                label.SetLabel(value)
                label.Wrap(width)
                label.Show(bool(value))
        self._width = width

    def _metrics_text(self, run: TransferRun, size_unit: SizeUnit) -> str:
        _ = self.translation.gettext
        language = self.translation.language
        m = run.metrics
        parts = []
        if m.bytes is not None:
            transferred = byte_size(m.bytes, language, size_unit)
            if m.total is None:
                parts.append(_("Transferred: %(size)s") % {"size": transferred})
            else:
                parts.append(
                    _("Transferred: %(bytes)s of %(total)s")
                    % {
                        "bytes": transferred,
                        "total": byte_size(m.total, language, size_unit),
                    }
                )
                if m.total > 0:
                    percent = min(100, m.bytes * 100 // m.total)
                    parts.append(
                        format_percent(percent / 100, format="0 %", locale=language)
                    )
        if run.state == TransferState.RUNNING:
            if m.speed is not None:
                parts.append(
                    _("%(size)s/s") % {"size": byte_size(m.speed, language, size_unit)}
                )
            if m.eta is not None:
                parts.append(
                    _("About %(time)s remaining")
                    % {
                        "time": format_timedelta(
                            int(m.eta), format="short", locale=language
                        )
                    }
                )
        return " · ".join(parts)
