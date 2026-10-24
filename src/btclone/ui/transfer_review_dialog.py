"""Native review with persistent summary, searchable changes and explicit renewal."""

import time

import wx

from btclone.domain.models import OperationError
from btclone.ui.preview_browser import PreviewBrowser


class TransferReviewDialog(wx.Dialog):
    def __init__(self, parent, title, message, _, controller, run) -> None:
        super().__init__(
            parent, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )
        self.controller, self.run, self._ = controller, run, _
        self.alive = True
        self.reviewable = True
        try:
            run.require_review()
        except OperationError:
            self.reviewable = False
        self.expires = (
            controller.service.review[2] + 300 if controller.service.review else 0
        )
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self, label=_("Preview status")), 0, wx.ALL, 8)
        self.status = wx.TextCtrl(self, style=wx.TE_READONLY | wx.TE_MULTILINE)
        self.status.SetMinSize(self.FromDIP((-1, 52)))
        layout.Add(self.status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.notebook = wx.Notebook(self)
        summary = wx.Panel(self.notebook)
        summary_layout = wx.BoxSizer(wx.VERTICAL)
        summary_layout.Add(
            wx.StaticText(
                summary, label=_("Review the operation and its possible changes")
            ),
            0,
            wx.ALL,
            8,
        )
        self.summary = wx.TextCtrl(
            summary, value=message, style=wx.TE_MULTILINE | wx.TE_READONLY
        )
        summary_layout.Add(self.summary, 1, wx.EXPAND | wx.ALL, 8)
        summary.SetSizer(summary_layout)
        self.notebook.AddPage(summary, _("Summary"))
        self.browser = PreviewBrowser(self.notebook, controller, run)
        self.notebook.AddPage(self.browser, _("Planned changes"))
        layout.Add(self.notebook, 1, wx.EXPAND | wx.ALL, 8)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self.refresh = wx.Button(self, wx.ID_APPLY, label=_("&Refresh preview"))
        self.start = wx.Button(self, wx.ID_YES, label=_("&Start this transfer"))
        self.cancel = wx.Button(self, wx.ID_CANCEL, label=_("&Cancel"))
        self.cancel.SetDefault()
        for button in (self.refresh, self.start, self.cancel):
            buttons.Add(button, 0, wx.ALL, 6)
        layout.Add(buttons, 0, wx.ALIGN_RIGHT)
        self.SetSizer(layout)
        # Keep the buttons within the working area on smaller/scaled desktops.
        display = wx.Display.GetFromWindow(parent)
        area = wx.Display(max(0, display)).GetClientArea()
        available = (max(320, area.width - 32), max(320, area.height - 32))
        preferred, minimum = self.FromDIP((960, 740)), self.FromDIP((600, 480))
        self.SetMinSize(
            (min(minimum.width, available[0]), min(minimum.height, available[1]))
        )
        self.SetSize(
            (min(preferred.width, available[0]), min(preferred.height, available[1]))
        )
        self.CentreOnParent()
        self.start.Bind(wx.EVT_BUTTON, self.accept)
        self.refresh.Bind(wx.EVT_BUTTON, self.renew)
        self.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.update, self.timer)
        self.timer.Start(200)
        self.update()
        self.summary.SetFocus()

    def valid(self) -> bool:
        review = self.controller.service.review
        return bool(
            self.reviewable
            and review
            and review[0].run_id == self.run.run_id
            and time.monotonic() < self.expires
            and not self.browser.error
            and self.browser.ready
        )

    def update(self, event=None) -> None:
        if self.valid():
            message = self._(
                "Preview ready. Source and destination may change before execution. Starting requires explicit confirmation."
            )
        elif not self.reviewable or self.browser.error:
            message = self._(
                "This preview cannot authorize a start. Review the summary and create a new preview after correcting the reported problem."
            )
        elif time.monotonic() >= self.expires:
            message = self._(
                "This preview has expired. You can keep reading it. Refresh the preview before starting."
            )
        else:
            message = self._(
                "Starting is unavailable while the preview list is loading or incomplete. You can inspect the list or refresh the preview."
            )
        if self.status.GetValue() != message:
            self.status.ChangeValue(message)
        self.start.Enable(self.valid() and not self.controller.owner.busy)
        self.refresh.Enable(not self.controller.owner.busy)

    def accept(self, event=None) -> None:
        if self.valid() and not self.controller.owner.busy:
            self.EndModal(wx.ID_YES)

    def renew(self, event=None) -> None:
        if not self.controller.owner.busy:
            self.EndModal(wx.ID_APPLY)

    def key(self, event) -> None:
        if event.ControlDown() and event.GetKeyCode() == ord("F"):
            self.notebook.SetSelection(1)
            self.browser.search.SetFocus()
        else:
            event.Skip()

    def stop(self) -> None:
        self.alive = False
        self.timer.Stop()
        self.browser.stop()
