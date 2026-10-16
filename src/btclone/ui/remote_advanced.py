"""Native dependency review and bounded OAuth worker orchestration."""

from typing import TYPE_CHECKING

import wx

from btclone.application.remote_oauth import reauthorize
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Question, Remote, RemoteResult
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.oauth_dialog import OAuthDialog

if TYPE_CHECKING:
    from btclone.ui.remote_workflows import RemoteWorkflows


class RemoteAdvanced:
    def __init__(self, workflow: RemoteWorkflows) -> None:
        self.workflow = workflow
        self.owner, self.view, self.service, self._ = (
            workflow.owner,
            workflow.view,
            workflow.service,
            workflow._,
        )

    def reauthorize(self, event: wx.Event | None = None) -> None:
        if not self.workflow.controller.allowed("remote_authorize"):
            return
        remote = self.view.selected()
        if remote and self.workflow.consent(self._("Authorize remote again")):
            self.owner.submit(
                lambda: reauthorize(self.service, remote),
                self.workflow.completed,
                "configuration",
            )

    def dependencies(self, event: wx.Event | None = None) -> None:
        if not self.workflow.controller.allowed("remote_dependencies"):
            return
        remote = self.view.selected()
        if remote:

            def completed(names: tuple[str, ...]) -> None:
                show_details(
                    self.view,
                    self._("Dependent remotes"),
                    "\n".join(names)
                    or self._(
                        "No dependent remotes in this verified configuration revision."
                    ),
                )
                self.view.table.SetFocus()

            self.owner.submit(
                lambda: self.service.dependents(remote), completed, "configuration"
            )

    def review_change(self, action: str, remote: Remote, name: str) -> None:
        def completed(names: tuple[str, ...]) -> None:
            if action == "delete" and names:
                self.owner.error(Issue.REMOTE_DEPENDENCY)
                return
            if (
                action == "rename"
                and names
                and not confirmation(
                    self.view,
                    self._("Rename dependent remote graph"),
                    self._(
                        "Renaming %(name)s also updates references in these dependent remotes:\n%(remotes)s\n\nDefinitions and manager identities are committed together. Cloud files and encryption keys are preserved. Continue?"
                    )
                    % {"name": remote.name, "remotes": "\n".join(names)},
                )
            ):
                return
            # Deletion was already authorized by its definition-only confirmation.
            if action == "delete" or self.workflow.consent(
                self._("Change remote definition")
            ):
                self.owner.submit(
                    lambda: self.service.basic(action, remote, name),
                    self.workflow.completed,
                    "configuration",
                )

        self.owner.submit(
            lambda: self.service.dependents(remote), completed, "configuration"
        )

    def authorization(self, question: Question, answer: str) -> None:
        if not confirmation(
            self.view,
            self._("Browser authorization"),
            self._(
                "Open the provider's sign-in in your browser? Tokens are saved only after rclone completes authorization and the original configuration is checked for external changes. Cancellation or timeout before saving preserves the original."
            ),
        ):
            self.owner.submit(
                self.service.abort,
                lambda _: self.workflow.controller.refresh(),
                "configuration",
            )
            return
        self.service.auth_cancel.clear()
        self.service.auth_committing.clear()
        while not self.service.auth_urls.empty():
            self.service.auth_urls.get_nowait()
        progress = OAuthDialog(self.view, self.service, self._)
        progress.Show()
        progress.status.SetFocus()

        def work() -> RemoteResult | Issue:
            try:
                return self.service.answer(question, answer)
            except Exception as exc:
                return (
                    exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
                )

        def completed(result: RemoteResult | Issue) -> None:
            progress.dispose()
            self.view.table.SetFocus()
            if isinstance(result, Issue):
                self.owner.error(result)
            else:
                self.workflow.completed(result)

        self.owner.submit(work, completed, "configuration")
