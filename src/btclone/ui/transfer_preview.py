"""Native dry-run progress; cancellation waits for observed process completion."""

from collections.abc import Callable

import wx

from btclone.domain.transfers import TransferRun


class TransferPreviewDialog(wx.Dialog):
    """Keep the parent blocked until the worker releases the owned preview."""

    def __init__(
        self, parent, _: Callable[[str], str], cancel: Callable[[], None]
    ) -> None:
        super().__init__(
            parent,
            title=_("Preparing transfer preview"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._, self.cancel_work = _, cancel
        self.cancelled = False
        layout = wx.BoxSizer(wx.VERTICAL)
        self.status = wx.StaticText(
            self,
            label=_(
                "Comparing source and destination. The total amount of work is unknown. No transfer starts before your confirmation."
            ),
        )
        self.status.Wrap(self.FromDIP(520))
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 12)
        self.gauge = wx.Gauge(self)
        self.gauge.SetName(_("Preview progress (total unknown)"))
        layout.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        layout.Add(wx.StaticText(self, label=_("Observed comparisons")), 0, wx.ALL, 12)
        self.metrics = wx.TextCtrl(
            self, value=_("Unknown"), style=wx.TE_MULTILINE | wx.TE_READONLY
        )
        layout.Add(self.metrics, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        self.cancel_button = wx.Button(self, wx.ID_CANCEL, label=_("&Cancel"))
        layout.Add(self.cancel_button, 0, wx.ALIGN_RIGHT | wx.ALL, 12)
        self.SetSizer(layout)
        self.SetSize(self.FromDIP((580, 360)))
        self.SetMinSize(self.FromDIP((580, 360)))
        self.CentreOnParent()
        self.cancel_button.SetFocus()
        self.cancel_button.Bind(wx.EVT_BUTTON, self.request_cancel)
        self.Bind(wx.EVT_BUTTON, self.request_cancel, id=wx.ID_CANCEL)
        self.Bind(wx.EVT_CLOSE, self.request_cancel)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda event: self.gauge.Pulse(), self.timer)
        self.timer.Start(200)

    def request_cancel(self, event=None) -> None:
        """Escape, window close and Cancel all request the same safe stop."""
        if self.cancelled:
            return
        self.cancelled = True
        self.cancel_button.Disable()
        self.status.SetLabel(
            self._("Cancelling preview; waiting for the owned process to exit.")
        )
        self.status.Wrap(self.FromDIP(520))
        self.cancel_work()

    def update(self, run: TransferRun) -> None:
        _ = self._
        text = _(
            "Checks: %(checks)s\nNew files: %(added)s\nDiffering files: %(changed)s\nDestination-only files: %(removed)s"
        ) % {
            "checks": run.metrics.checks
            if run.metrics.checks is not None
            else _("Unknown"),
            "added": run.added,
            "changed": run.changed,
            "removed": run.removed,
        }
        if self.metrics.GetValue() != text:
            self.metrics.ChangeValue(text)

    def finish(self) -> None:
        """Called on the GUI thread only after terminal readback or launch failure."""
        self.timer.Stop()
        if self.IsModal():
            self.EndModal(wx.ID_OK)
