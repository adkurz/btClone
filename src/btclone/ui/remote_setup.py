"""One native assistant owns provider questions and candidate authorization."""

import queue
from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from btclone.application.remote_oauth import reauthorize, request_cancel
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import (
    Question,
    RemoteDraftCleanupError,
    RemoteDraftCleanupFailure,
    RemoteResult,
)
from btclone.ui.config_dialog import confirmation
from btclone.ui.messages import issue_text
from btclone.ui.option_input import OptionInput

if TYPE_CHECKING:
    from btclone.ui.remote_form import RemoteForm
    from btclone.ui.remote_workflows import RemoteWorkflows


class RemoteSetup:
    """Keep the modal form alive until its serialized worker really finishes.

    All I/O stays on the owner's worker. Questions and progress are delivered on
    the GUI thread. Only a real config_is_local continuation offers a browser;
    provider names, OAuth endpoints and client credentials are never hardcoded.
    """

    def __init__(
        self,
        form: RemoteForm,
        workflow: RemoteWorkflows,
        *,
        authorize_again: bool = False,
    ) -> None:
        self.form, self.workflow = form, workflow
        self.authorize_again = authorize_again
        self.service, self.owner, self._ = workflow.service, workflow.owner, workflow._
        self.result: RemoteResult | None = None
        self.question: Question | None = None
        self.input: OptionInput | None = None
        self.started = self.busy = self.cancelled = self.authorizing = False
        self.ready = self.returning = False
        self.url = ""
        self.page = wx.ScrolledWindow(form)
        self.page.SetScrollRate(0, 12)
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self.page, label=self._("Setup status")), 0, wx.ALL, 8)
        self.status = wx.TextCtrl(self.page, style=wx.TE_MULTILINE | wx.TE_READONLY)
        self.status.SetMinSize(form.FromDIP((-1, 100)))
        layout.Add(self.status, 0, wx.EXPAND | wx.ALL, 8)
        expiry = wx.StaticText(
            self.page,
            label=self._(
                "Setup expires ten minutes after the first request. Cancelling preserves the original configuration."
            ),
        )
        expiry.Wrap(form.FromDIP(560))
        layout.Add(expiry, 0, wx.EXPAND | wx.ALL, 8)
        self.fields = wx.Panel(self.page)
        self.fields.SetSizer(wx.BoxSizer(wx.VERTICAL))
        layout.Add(self.fields, 0, wx.EXPAND)
        self.manual = wx.Button(
            self.page, label=self._("Use a token from another computer")
        )
        self.manual.Bind(wx.EVT_BUTTON, lambda event: self.answer("false"))
        layout.Add(self.manual, 0, wx.ALL, 8)
        self.open = wx.Button(self.page, label=self._("&Open authorization in browser"))
        self.open.Bind(wx.EVT_BUTTON, lambda event: wx.LaunchDefaultBrowser(self.url))
        layout.Add(self.open, 0, wx.ALL, 8)
        self.page.SetSizer(layout)
        # Insert directly after the assistant's own pages and before validation.
        form.GetSizer().Insert(
            1 + len(form.pages), self.page, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12
        )
        form.pages.append(self.page)
        self.page.Hide()
        self.manual.Hide()
        self.open.Hide()
        self.cancel = form.cancel
        self.cancel.Bind(wx.EVT_BUTTON, self.close)
        form.Bind(wx.EVT_CLOSE, self.close)
        self.browser = wx.CheckBox(
            form.pages[0],
            label=self._("Start browser sign-in automatically when available"),
        )
        self.browser.SetValue(True)
        form.pages[0].GetSizer().Add(self.browser, 0, wx.ALL, 8)
        notice = wx.StaticText(
            form.pages[0],
            label=self._(
                "Next prepares the remote and starts browser sign-in when enabled and supported. You can review and save afterward."
            ),
        )
        notice.Wrap(form.FromDIP(560))
        form.pages[0].GetSizer().Add(notice, 0, wx.EXPAND | wx.ALL, 8)
        form.pages[0].FitInside()
        form.on_prepare, form.on_submit = self.start, self.save
        form.on_continue, form.on_back = self.continue_setup, self.back
        self.timer = wx.Timer(form)
        form.Bind(wx.EVT_TIMER, self.poll, self.timer)
        self.timer.Start(100)

    def start(self) -> None:
        acknowledged = self.form.editor.provider.name == "crypt"
        if acknowledged and not confirmation(
            self.form,
            self._("Crypt configuration"),
            self._(
                "Rclone applies the selected Crypt options. no_data_encryption can store file contents unencrypted; pass_bad_blocks can return damaged data instead of failing. Use a dedicated empty target: existing files are not converted. Losing passwords or changing keys, paths or filename settings can make existing files inaccessible. Keep a secure backup of your keys. Continue with these settings?"
            ),
        ):
            return
        self.service.auth_cancel.clear()
        self.service.auth_committing.clear()
        while True:
            try:
                self.service.auth_urls.get_nowait()
            except queue.Empty:
                break
        editor = self.form.editor
        name, parameters, removed, ask_all = (
            self.form.name.GetValue(),
            dict(self.form.parameters),
            self.form.removed,
            self.form.ask_all.GetValue(),
        )

        # begin resets cancellation when it creates a candidate. During that
        # first request close waits for the result rather than racing the reset.
        def prepare() -> RemoteResult:
            if self.authorize_again and editor.remote is not None:
                return reauthorize(
                    self.service,
                    editor.remote,
                    parameters,
                    removed,
                    defer_save=True,
                )
            return self.service.begin(
                name,
                editor.provider.name,
                parameters,
                editor.remote,
                removed,
                ask_all,
                editor.scope,
                acknowledge_crypt=acknowledged,
                defer_save=True,
            )

        self.run(prepare, cancellable=False)
        self.started = True

    def save(self) -> None:
        if self.ready and not self.busy:
            self.ready = False
            self.run(self.service.save_setup)

    def back(self) -> None:
        if self.ready and not self.busy:
            self.returning = True
            self.ready = False
            self.run(self.service.abort, cancellable=False)

    def display(self, message: str) -> None:
        self.form.step = 2
        self.form.heading.SetLabel(self._("Complete remote setup"))
        for page in self.form.pages:
            page.Show(page is self.page)
        self.form.back.Disable()
        self.form.error.Hide()
        self.form.error_label.Hide()
        self.status.ChangeValue(message)
        self.form.Layout()
        self.page.FitInside()

    def run(
        self, work: Callable[[], RemoteResult | None], *, cancellable: bool = True
    ) -> None:
        self.busy = True
        self.form.next.Disable()
        self.cancel.Enable(cancellable)
        self.fields.Disable()
        self.manual.Disable()
        self.open.Disable()
        self.display(
            self._(
                "Checking remote setup. The configuration is saved only after all provider steps and validation finish."
            )
        )
        self.status.SetFocus()

        def guarded() -> RemoteResult | RemoteDraftCleanupFailure | Issue | None:
            try:
                return work()
            except RemoteDraftCleanupError as exc:
                return RemoteDraftCleanupFailure(exc.issue)
            except Exception as exc:
                # Never expose exception strings or provider output to the form.
                return (
                    exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
                )

        self.owner.submit(guarded, self.completed, "configuration", failed=self.failed)

    def failed(self, issue: Issue) -> None:
        """Release a rejected step without automatically retrying draft cleanup.

        Submission can fail before guarded runs. Keep any candidate owned by the
        service so an explicit Cancel can request cleanup on the worker again.
        """
        self.cancelled = self.returning = self.ready = False
        self.completed(issue)

    def completed(
        self, result: RemoteResult | RemoteDraftCleanupFailure | Issue | None
    ) -> None:
        cleanup_failed = False
        if isinstance(result, RemoteDraftCleanupFailure):
            cleanup_failed = True
            result = result.issue
        self.busy = self.authorizing = False
        self.url = ""
        self.open.Hide()
        self.manual.Hide()
        self.cancel.Enable()
        if self.returning:
            self.returning = False
            if not isinstance(result, Issue):
                self.started = False
                self.question = None
                self.form.next.Enable()
                self.form.show_step(0)
                return
        if self.cancelled:
            if self.service.setup is not None:
                self.run(self.service.abort)
                return
            if not isinstance(result, Issue) or (
                result == Issue.CANCELLED and not cleanup_failed
            ):
                self.form.EndModal(wx.ID_CANCEL)
                return
            self.cancelled = False
        if isinstance(result, Issue):
            self.question = None
            self.display(self.failure_message(result, cleanup_failed=cleanup_failed))
            self.status.SetFocus()
        elif result is not None and result.question is not None:
            self.show_question(result.question)
            if (
                result.question.option.name == "config_is_local"
                and result.question.option.kind == "bool"
                and self.browser.GetValue()
            ):
                self.answer("true")
        elif result is not None and result.ready_to_save:
            self.ready = True
            self.question = None
            if self.input:
                self.input.clear()
            self.form.review.AppendText(
                "\n\n"
                + self._(
                    "Setup is complete. Save to apply the remote to the configuration. Back or Cancel discards the draft; the current configuration is unchanged."
                )
            )
            self.form.next.Enable()
            self.form.show_step(1)
        elif result is not None:
            self.result = result
            self.form.EndModal(wx.ID_OK)

    def failure_message(self, issue: Issue, *, cleanup_failed: bool = False) -> str:
        if issue == Issue.TIMEOUT:
            message = self._(
                "Remote setup timed out. Close this dialog and review the configuration and any pending recovery before trying again."
            )
        else:
            message = issue_text(issue, self._)
        if cleanup_failed and issue != Issue.CLEANUP:
            message += "\n\n" + issue_text(Issue.CLEANUP, self._)
        return message

    def show_question(self, question: Question) -> None:
        self.question = question
        if self.input:
            self.input.clear()
            self.input = None
        self.fields.GetSizer().Clear(True)
        self.fields.Enable()
        self.form.next.Enable()
        self.form.next.SetLabel(self._("&Next"))
        browser = (
            question.option.name == "config_is_local" and question.option.kind == "bool"
        )
        self.manual.Show(browser)
        self.manual.Enable()
        self.display(
            self._(
                "Open the provider's sign-in in your browser? Tokens are saved only after rclone completes authorization and the original configuration is checked for external changes. Cancellation or timeout before saving preserves the original."
            )
            if browser
            else self._(
                "Your storage provider needs one more detail. Open field help if you need an explanation."
            )
        )
        if browser:
            self.form.next.SetLabel(self._("&Sign in with browser"))
            self.form.next.SetDefault()
            self.form.next.SetFocus()
        else:
            layout = self.fields.GetSizer()
            if question.retry:
                layout.Add(
                    wx.StaticText(
                        self.fields,
                        label=self._(
                            "The backend rejected the previous answer. Review its field type and allowed values."
                        ),
                    ),
                    0,
                    wx.ALL,
                    8,
                )
            if question.option.name in {"config_token", "config_verification_code"}:
                label = wx.StaticText(
                    self.fields,
                    label=self._(
                        "Paste the token or code from a trusted rclone authorization flow. This is private input; never include it in diagnostics. Use browser authorization on this computer when available."
                    ),
                )
                label.Wrap(self.form.FromDIP(560))
                layout.Add(label, 0, wx.EXPAND | wx.ALL, 8)
            self.input = OptionInput(
                self.fields,
                layout,
                question.option,
                self._,
                question.option.default,
                metadata=self.form.metadata,
            )
            self.fields.Layout()
            self.page.FitInside()
            (self.input.suggestions or self.input.control).SetFocus()

    def continue_setup(self) -> None:
        if self.busy or self.question is None:
            return
        self.answer(self.input.value() if self.input else "true")

    def answer(self, value: str) -> None:
        if self.busy or self.question is None:
            return
        question = self.question
        try:
            question.option.validate(value)
        except OperationError:
            self.status.ChangeValue(issue_text(Issue.REMOTE_INPUT, self._))
            self.status.SetFocus()
            return
        self.authorizing = question.option.name == "config_is_local" and value == "true"
        if self.input:
            self.input.clear()
        self.run(lambda: self.service.answer(question, value))
        if self.authorizing:
            self.display(
                self._(
                    "Waiting for rclone to start browser authorization. Complete the provider's sign-in in your browser, then return here. Provider pages may have their own accessibility limitations. The original configuration remains unchanged until validation and save finish."
                )
            )
            self.status.SetFocus()

    def close(self, event: wx.Event) -> None:
        if isinstance(event, wx.CloseEvent) and event.CanVeto():
            event.Veto()
        if not self.started:
            self.form.EndModal(wx.ID_CANCEL)
        elif not self.cancel.IsEnabled():
            return
        elif self.busy:
            if request_cancel(self.service):
                self.cancelled = True
                self.cancel.Disable()
                self.open.Disable()
                self.status.ChangeValue(
                    self._(
                        "Cancellation requested. Waiting for the owned authorization process to stop."
                    )
                )
            else:
                self.cancel.Disable()
                self.open.Disable()
                self.status.ChangeValue(
                    self._(
                        "Setup validation has finished and saving has started. Waiting for the verified save outcome; cancellation is no longer available."
                    )
                )
        elif self.service.setup is not None:
            self.cancelled = True
            self.run(self.service.abort, cancellable=False)
        else:
            self.form.EndModal(wx.ID_CANCEL)

    def poll(self, event: wx.TimerEvent) -> None:
        if not self.started or not self.busy:
            return
        if self.service.auth_committing.is_set():
            self.cancel.Disable()
            self.open.Disable()
            message = self._(
                "Setup validation has finished and saving has started. Waiting for the verified save outcome; cancellation is no longer available."
            )
            if self.status.GetValue() != message:
                self.status.ChangeValue(message)
        elif self.authorizing and not self.cancelled:
            try:
                self.url = self.service.auth_urls.get_nowait()
            except queue.Empty:
                return
            self.open.Show()
            self.open.Enable()
            self.status.ChangeValue(
                self._(
                    "Authorization is running. Complete sign-in in your browser. This setup expires ten minutes after it began."
                )
            )
            self.page.Layout()
            self.page.FitInside()
            wx.LaunchDefaultBrowser(self.url)

    def dispose(self) -> None:
        self.timer.Stop()
        if self.input:
            self.input.clear()
        self.url = ""
