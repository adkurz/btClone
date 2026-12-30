"""Native review with persistent summary, searchable changes and explicit renewal."""

import time

import wx

from btclone.domain.models import OperationError
from btclone.domain.transfers import TransferKind
from btclone.infrastructure.bisync_runtime import BisyncPreview
from btclone.ui.preview_browser import PreviewBrowser

PREVIEW_WARNING_AGE_SECONDS = 5 * 60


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
        layout = wx.BoxSizer(wx.VERTICAL)
        self.warning = wx.StaticText(self)
        self.warning_text = ""
        self.warning.Hide()
        layout.Add(self.warning, 0, wx.EXPAND | wx.ALL, 8)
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
        self.browser = None
        self.report = None
        if run.profile.kind == TransferKind.BISYNC:
            panel = wx.Panel(self.notebook)
            report_layout = wx.BoxSizer(wx.VERTICAL)
            report_layout.Add(
                wx.StaticText(
                    panel,
                    label=_(
                        "rclone Bisync dry-run report (sensitive details removed; original language)"
                    ),
                ),
                0,
                wx.ALL,
                8,
            )
            catalog = controller.service.preview_catalog
            self.report = catalog if isinstance(catalog, BisyncPreview) else None
            text = (
                self.report.text
                if self.report
                else _("No detailed rclone error was recorded for this run.")
            )
            if self.report and self.report.deletions_with_copies:
                text = (
                    _(
                        "Review these deletions before starting. rclone also reported a skipped copy for the same file or for a file inside the directory. A deletion may appear only in the dry run, or it may still occur in the transfer. Check both sides."
                    )
                    + "\n\n"
                    + self.report.deletions_with_copies
                    + "\n\n"
                    + _("Other dry-run messages")
                    + "\n"
                    + text
                )
            if self.report and self.report.truncated:
                text += "\n\n" + _(
                    "The displayed Bisync report was shortened. This does not limit the transfer; review both directories and the settings before starting."
                )
            text = (
                _(
                    "The Bisync report may omit changes or leave their direction unclear. Review both sides before starting."
                )
                + "\n\n"
                + text
            )
            # The initial, focused summary must expose the proposed files too;
            # users should not have to discover another tab to review Bisync.
            self.summary.ChangeValue(
                message + "\n\n" + _("Dry-run report") + "\n" + text
            )
            field = wx.TextCtrl(
                panel, value=text, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.HSCROLL
            )
            report_layout.Add(field, 1, wx.EXPAND | wx.ALL, 8)
            panel.SetSizer(report_layout)
            self.notebook.AddPage(panel, _("Dry-run report"))
        else:
            self.browser = PreviewBrowser(self.notebook, controller, run)
            self.notebook.AddPage(self.browser, _("Planned changes"))
        layout.Add(self.notebook, 1, wx.EXPAND | wx.ALL, 8)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self.refresh = wx.Button(self, wx.ID_APPLY, label=_("&Refresh preview"))
        self.start = wx.Button(self, wx.ID_YES, label=_("R&un directly"))
        self.enqueue = None
        if not run.bisync_resync:
            self.enqueue = wx.Button(self, wx.ID_ADD, label=_("Add to &queue"))
            self.enqueue.Bind(wx.EVT_BUTTON, lambda event: self.accept(queue=True))
            if run.temporary and controller.queue.reviewing:
                self.start.Hide()
                self.enqueue.SetLabel(_("Release for &queue"))
        self.cancel = wx.Button(self, wx.ID_CANCEL, label=_("&Cancel"))
        self.cancel.SetDefault()
        for button in (self.refresh, self.start, self.enqueue, self.cancel):
            if button is not None:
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
            and (
                (
                    self.browser is not None
                    and not self.browser.error
                    and self.browser.ready
                )
                or (
                    self.report is not None
                    and self.report.run_id == self.run.run_id
                    and self.report.complete
                    and not self.report.closed
                )
            )
        )

    def update(self, event=None) -> None:
        paused = self.controller.scheduling.launch_paused
        if paused:
            message = self._(
                "Starting the transfer or refreshing the preview is paused while Windows is shutting down or btClone is exiting."
            )
        elif (
            not self.reviewable
            or (self.browser is not None and self.browser.error)
            or (
                self.browser is None
                and (
                    self.report is None
                    or not self.report.complete
                    or self.report.closed
                )
            )
        ):
            message = self._(
                "This preview cannot authorize a start. Review the summary and create a new preview after correcting the reported problem."
            )
        else:
            message = ""
        # Explain an actual blocker without adding a redundant status input to
        # every review. The selectable summary and list retain error details.
        if self.warning_text != message:
            self.warning_text = message
            self.warning.SetLabel(message)
            self.warning.Wrap(max(1, self.GetClientSize().width - self.FromDIP(16)))
            self.warning.Show(bool(message))
            self.Layout()
        available = not paused and not self.controller.owner.busy
        self.start.Enable(available and self.valid())
        if self.enqueue:
            self.enqueue.Enable(available and self.valid())
        self.refresh.Enable(available)

    def _can_submit(self) -> bool:
        return (
            self.IsModal()
            and not self.controller.owner.busy
            and not self.controller.scheduling.launch_paused
        )

    def accept(self, event=None, *, queue: bool = False) -> None:
        review = self.controller.service.review
        if (
            review is None
            or (queue and self.enqueue is None)
            or not self._can_submit()
            or not self.valid()
        ):
            return
        if time.monotonic() - review[2] > PREVIEW_WARNING_AGE_SECONDS:
            choice = self.confirm_older_preview(queue=queue)
            if not self.IsModal():
                return
            if choice == wx.ID_YES:
                self.renew()
                return
            if choice != wx.ID_NO:
                self.EndModal(wx.ID_CANCEL)
                return
            # The nested dialog processes events while waiting for a choice.
            if not self._can_submit() or not self.valid():
                return
        deferred = self.run.temporary and self.controller.queue.reviewing is not None
        self.EndModal(wx.ID_ADD if queue or deferred else wx.ID_YES)

    def confirm_older_preview(self, *, queue: bool) -> int:
        """Ask what to do with an older preview, defaulting to refresh."""
        _ = self._
        dialog = wx.MessageDialog(
            self,
            _(
                "This preview is more than five minutes old. The source or destination may have changed, so the preview may no longer accurately show what the transfer will do."
            ),
            _("Transfer preview may be out of date"),
            wx.YES_NO | wx.CANCEL | wx.YES_DEFAULT | wx.ICON_WARNING,
        )
        try:
            dialog.SetYesNoCancelLabels(
                _("&Refresh preview"),
                _("Add to &queue anyway") if queue else _("Run transfer &anyway"),
                _("Cancel &transfer"),
            )
            return dialog.ShowModal()
        finally:
            dialog.Destroy()

    def renew(self, event=None) -> None:
        if self._can_submit():
            self.EndModal(wx.ID_APPLY)

    def key(self, event) -> None:
        if (
            self.browser is not None
            and event.ControlDown()
            and event.GetKeyCode() == ord("F")
        ):
            self.notebook.SetSelection(1)
            self.browser.search.SetFocus()
        else:
            event.Skip()

    def stop(self) -> None:
        self.alive = False
        self.timer.Stop()
        if self.browser:
            self.browser.stop()
