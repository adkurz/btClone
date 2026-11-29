"""One native assistant owns provider questions and live authorization."""

import queue
from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from btclone.application.remote_oauth import reauthorize, request_cancel
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import (
    Question,
    RemoteResult,
    RemoteSetupError,
    SetupFailureReason,
    SetupOutcome,
)
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
from btclone.ui.option_input import OptionInput
from btclone.ui.rclone_diagnostics import cause_guidance, cause_text, diagnostic_fields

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
                "Setup expires ten minutes after the first request. Rclone can save changes before setup finishes. Cancelling stops setup and keeps changes already written."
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
                "Next starts setup in the selected configuration. Rclone may write to the file while asking questions or signing in."
            ),
        )
        notice.Wrap(form.FromDIP(560))
        form.pages[0].GetSizer().Add(notice, 0, wx.EXPAND | wx.ALL, 8)
        form.pages[0].FitInside()
        form.on_prepare = self.start
        form.on_continue = self.continue_setup
        self.timer = wx.Timer(form)
        form.Bind(wx.EVT_TIMER, self.poll, self.timer)
        self.timer.Start(100)

    def start(self) -> None:
        self.service.auth_cancel.clear()
        while True:
            try:
                self.service.auth_urls.get_nowait()
            except queue.Empty:
                break
        editor = self.form.editor
        name, parameters, removed, ask_all = (
            self.form.name,
            dict(self.form.parameters),
            self.form.removed,
            self.form.ask_all.GetValue(),
        )

        def prepare() -> RemoteResult:
            if self.authorize_again and editor.remote is not None:
                return reauthorize(
                    self.service,
                    editor.remote,
                    parameters,
                    removed,
                )
            return self.service.begin(
                name,
                editor.provider.name,
                parameters,
                editor.remote,
                removed,
                ask_all,
                expected_config_id=editor.config_id,
            )

        self.started = True
        self.run(
            prepare,
            cancellable=False,
            step=self._("Update the remote settings")
            if editor.remote is not None
            else self._("Create the remote"),
        )

    def display(self, message: str) -> None:
        self.form.step = 2
        self.form.heading.SetLabel(self._("Complete remote setup"))
        for page in self.form.pages:
            page.Show(page is self.page)
        self.form.back.Disable()
        self.form.error.Hide()
        self.status.SetName(self._("Setup status"))
        self.form.error_label.Hide()
        self.status.ChangeValue(message)
        self.form.Layout()
        self.page.FitInside()

    def run(
        self,
        work: Callable[[], RemoteResult | None],
        *,
        cancellable: bool = True,
        step: str = "",
    ) -> None:
        self.busy = True
        self.form.next.Disable()
        self.cancel.Enable(cancellable)
        self.fields.Disable()
        self.manual.Disable()
        self.open.Disable()
        self.display(
            self._(
                "Waiting for rclone. Changes may already be present in the configuration."
            )
        )
        self.status.SetFocus()

        def guarded() -> SetupOutcome:
            try:
                return SetupOutcome(result=work())
            except Exception as exc:
                issue = (
                    exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
                )
                error = exc if isinstance(exc, RemoteSetupError) else None
                version = ""
                try:
                    config = self.service.service
                    selected = config.executable
                    version = selected.version if selected is not None else ""
                    view = config.reload()
                except Exception:
                    # A readback failure must not replace the setup failure.
                    view = ConfigView(None, ConfigState.UNAVAILABLE)
                return SetupOutcome(
                    issue=issue,
                    reason=error.reason if error else None,
                    config_view=view,
                    provider_status=error.provider_status if error else None,
                    control_status=error.control_status if error else None,
                    rclone_version=version,
                    rclone_message=error.rclone_message if error else "",
                )

        def delivered(outcome: SetupOutcome) -> None:
            view = outcome.config_view
            result = outcome.result if outcome.issue == Issue.NONE else outcome.issue
            if self.cancelled and view is None and isinstance(result, RemoteResult):
                view = result.config_view
            try:
                if view is not None and self.owner.configuration is not None:
                    self.owner.configuration.render(view)
            finally:
                self.completed(result, outcome, step=step)

        self.owner.submit(guarded, delivered, "configuration", failed=self.failed)

    def failed(self, issue: Issue) -> None:
        """A rejected submission leaves the active provider question available."""
        self.cancelled = False
        self.completed(issue, notify=False)

    def completed(
        self,
        result: RemoteResult | Issue | None,
        outcome: SetupOutcome | None = None,
        *,
        step: str = "",
        notify: bool = True,
    ) -> None:
        self.busy = self.authorizing = False
        self.url = ""
        self.open.Hide()
        self.manual.Hide()
        self.cancel.Enable()
        if self.cancelled:
            if self.service.setup is not None:
                self.run(
                    self.service.abort,
                    cancellable=False,
                    step=self._("Cancel remote setup"),
                )
                return
            if not isinstance(result, Issue) or result == Issue.CANCELLED:
                self.form.EndModal(wx.ID_CANCEL)
                return
            self.cancelled = False
        if isinstance(result, Issue):
            self.question = None
            message = self.failure_message(result)
            reason = outcome.reason if outcome else None
            if reason is not None:
                message = "\n\n".join(
                    (
                        cause_text(reason, self._),
                        cause_guidance(reason, self._),
                        message,
                    )
                )
            self.display(message)
            self.status.SetFocus()
            if notify and outcome is not None:
                _ = self._
                if reason == SetupFailureReason.CONFIG_SAVE:
                    step = _("Write the selected configuration")
                details = diagnostic_fields(
                    _("Remote setup"),
                    step or _("Complete remote setup"),
                    result.value,
                    _,
                    reason=cause_text(reason, _) if reason is not None else "",
                    backend=self.form.editor.provider.name,
                    version=outcome.rclone_version,
                    provider_status=outcome.provider_status,
                    control_status=outcome.control_status,
                )
                show_details(
                    self.form,
                    _("Remote setup failed"),
                    message,
                    technical_details="\n".join(details),
                    rclone_message=outcome.rclone_message,
                    _=_,
                )
        elif result is not None and result.question is not None:
            self.show_question(result.question)
            if (
                result.question.option.name == "config_is_local"
                and result.question.option.kind == "bool"
                and self.browser.GetValue()
            ):
                self.answer("true")
        elif result is not None:
            self.result = result
            self.form.EndModal(wx.ID_OK)

    def failure_message(self, issue: Issue) -> str:
        if issue == Issue.TIMEOUT:
            message = self._(
                "Remote setup timed out. Review the current remote definition before trying again."
            )
        else:
            message = issue_text(issue, self._)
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
                "Open the provider's sign-in in your browser? Rclone saves authorization to the selected configuration as part of setup."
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
        self.run(
            lambda: self.service.answer(question, value),
            step=self._("Complete browser authorization")
            if self.authorizing
            else self._("Send the provider's setup answer"),
        )
        if self.authorizing:
            self.display(
                self._(
                    "Waiting for rclone to start browser authorization. Complete the provider's sign-in in your browser, then return here. Provider pages may have their own accessibility limitations."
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
            request_cancel(self.service)
            self.cancelled = True
            self.cancel.Disable()
            self.open.Disable()
            self.status.ChangeValue(
                self._(
                    "Cancellation requested. Waiting for rclone to stop and reloading the configuration."
                )
            )
        elif self.service.setup is not None:
            self.cancelled = True
            self.run(
                self.service.abort,
                cancellable=False,
                step=self._("Cancel remote setup"),
            )
        else:
            self.form.EndModal(wx.ID_CANCEL)

    def poll(self, event: wx.TimerEvent) -> None:
        if not self.started or not self.busy:
            return
        if self.authorizing and not self.cancelled:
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
