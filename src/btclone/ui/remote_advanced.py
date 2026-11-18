"""Native dependency review and bounded OAuth worker orchestration."""

from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue
from btclone.domain.remotes import RemoteEditor
from btclone.ui.dialogs import show_details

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
        if remote:

            def prepared(editor: RemoteEditor) -> None:
                if "token" not in {option.name for option in editor.provider.options}:
                    editor.passwords.clear()
                    self.owner.error(Issue.REMOTE_UNSUPPORTED)
                    return
                # The result timer must return before the modal loop needs it.
                wx.CallAfter(self.workflow.form, editor, authorize_again=True)

            self.owner.submit(
                lambda: self.service.editor(remote),
                prepared,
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
