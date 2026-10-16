"""Native setup and continuation dialogs around the serialized remote service."""

from datetime import datetime
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue
from btclone.domain.remotes import ProviderCatalog, RemoteEditor, RemoteResult
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.option_input import OptionInput
from btclone.ui.remote_advanced import RemoteAdvanced
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_setup import RemoteSetup

if TYPE_CHECKING:
    from btclone.ui.remote_controller import RemoteController


class RemoteWorkflows:
    def __init__(self, controller: RemoteController) -> None:
        self.controller = controller
        self.owner, self.service, self.view, self._ = (
            controller.owner,
            controller.service,
            controller.view,
            controller._,
        )
        self.advanced = RemoteAdvanced(self)

    def create(self, event: wx.Event | None = None) -> None:
        if not self.controller.allowed("remote_create"):
            return
        self.owner.submit(
            self.service.catalog,
            self.choose_provider,
            "configuration",
        )

    def choose_provider(self, catalog: ProviderCatalog) -> None:
        providers = catalog.providers
        dialog = wx.SingleChoiceDialog(
            self.view,
            self._(
                "Choose the remote type. Provider descriptions supplied by rclone are in English."
            ),
            self._("Choose remote type"),
            [f"{p.name} — {p.description}" for p in providers],
        )
        try:
            if dialog.ShowModal() == wx.ID_OK:
                # Leave the owner's result-timer callback before entering the
                # modal setup loop: that timer must deliver every worker step.
                wx.CallAfter(
                    self.form,
                    RemoteEditor(
                        None,
                        providers[dialog.GetSelection()],
                        {},
                        scope=(catalog.config_id, catalog.revision),
                        targets=catalog.remotes,
                    ),
                )
        finally:
            dialog.Destroy()
            self.view.table.SetFocus()

    def edit(self, event: wx.Event | None = None) -> None:
        if not self.controller.allowed("remote_edit"):
            return
        remote = self.view.selected()
        if remote:
            self.owner.submit(
                lambda: self.service.editor(remote),
                lambda editor: wx.CallAfter(self.form, editor),
                "configuration",
            )

    def consent(self, message: str) -> bool:
        configuration = self.owner.configuration
        return bool(configuration and configuration.shared_confirmation(message))

    def form(self, editor: RemoteEditor) -> None:
        form = RemoteForm(self.view, editor, self._)
        setup = RemoteSetup(form, self)
        try:
            response = form.ShowModal()
            result = setup.result
        finally:
            setup.dispose()
            form.dispose()
            self.view.table.SetFocus()
        if response == wx.ID_OK and result is not None:
            self.completed(result)
        elif setup.started:
            self.controller.refresh()

    def completed(self, result: RemoteResult) -> None:
        if question := result.question:
            dialog = wx.Dialog(
                self.view,
                title=self._("Continue remote setup"),
                style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
            )
            layout = wx.BoxSizer(wx.VERTICAL)
            layout.Add(
                wx.StaticText(
                    dialog,
                    label=self._(
                        "Your storage provider needs one more detail. Open field help if you need an explanation."
                    ),
                ),
                0,
                wx.ALL,
                12,
            )
            if question.retry:
                layout.Add(
                    wx.StaticText(
                        dialog,
                        label=self._(
                            "The backend rejected the previous answer. Review its field type and allowed values."
                        ),
                    ),
                    0,
                    wx.ALL,
                    12,
                )
            if question.option.name in {"config_token", "config_verification_code"}:
                guidance = wx.StaticText(
                    dialog,
                    label=self._(
                        "Paste the token or code from a trusted rclone authorization flow. This is private input; never include it in diagnostics. Use browser authorization on this computer when available."
                    ),
                )
                guidance.Wrap(dialog.FromDIP(600))
                layout.Add(guidance, 0, wx.EXPAND | wx.ALL, 12)
            control = OptionInput(
                dialog, layout, question.option, self._, question.option.default
            )
            expiry = wx.StaticText(
                dialog,
                label=self._(
                    "Setup expires ten minutes after the first request. Cancelling preserves the original configuration."
                ),
            )
            expiry.Wrap(dialog.FromDIP(600))
            layout.Add(expiry, 0, wx.EXPAND | wx.ALL, 12)
            layout.Add(
                dialog.CreateButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 12
            )
            dialog.SetSizerAndFit(layout)
            dialog.SetMinSize(dialog.FromDIP((650, 300)))
            control.control.SetFocus()
            try:
                answer = control.value() if dialog.ShowModal() == wx.ID_OK else None
            finally:
                control.clear()
                dialog.Destroy()
            if answer is None:
                self.owner.submit(
                    self.service.abort,
                    lambda _: self.controller.refresh(),
                    "configuration",
                )
            else:
                if question.option.name == "config_is_local" and answer == "true":
                    self.advanced.authorization(question, answer)
                    return
                self.owner.submit(
                    lambda: self.service.answer(question, answer),
                    self.completed,
                    "configuration",
                )
            return
        new = {r.remote_id for r in result.remotes} - {
            r.remote_id for r in self.view.rows
        }
        if result.config_view is not None and self.owner.configuration:
            self.owner.configuration.render(result.config_view)
        else:
            self.view.render(result.remotes)
        if len(new) == 1:
            row = next(i for i, r in enumerate(self.view.rows) if r.remote_id in new)
            current = self.view.table.GetFirstSelected()
            if current >= 0:
                self.view.table.Select(current, False)
            self.view.table.Select(row)
            self.view.table.Focus(row)
        if result.config_view is None or not self.owner.configuration:
            self.controller.refresh()

    def basic(self, action: str) -> None:
        if not self.controller.allowed("remote_" + action):
            return
        remote = self.view.selected()
        if remote is None:
            return
        name = ""
        if action != "delete":
            dialog = wx.TextEntryDialog(
                self.view,
                self._("New remote name"),
                self._("Duplicate remote")
                if action == "duplicate"
                else self._("Rename remote"),
            )
            try:
                if dialog.ShowModal() != wx.ID_OK:
                    return
                name = dialog.GetValue()
            finally:
                dialog.Destroy()
        if action == "delete" and not confirmation(
            self.view,
            self._("Delete remote definition"),
            self._(
                "Remove the definition %(name)s from this configuration? Cloud files are not deleted. Dependent or uncertain configurations are blocked; a same-mode backup is retained."
            )
            % {"name": remote.name},
        ):
            return
        if (
            action == "duplicate"
            and remote.backend == "crypt"
            and not confirmation(
                self.view,
                self._("Duplicate crypt remote"),
                self._(
                    "The duplicate will use the same target, passwords and encryption keys. It does not create an independent encrypted store. Continue?"
                ),
            )
        ):
            return
        if action in {"rename", "delete"}:
            self.advanced.review_change(action, remote, name)
        elif self.consent(self._("Change remote definition")):
            self.owner.submit(
                lambda: self.service.basic(action, remote, name),
                self.completed,
                "configuration",
            )

    def details(self, event: wx.Event | None = None) -> None:
        if not self.controller.allowed("remote_details"):
            return
        remote = self.view.selected()
        if remote is None:
            return

        def completed(editor: RemoteEditor) -> None:
            text = self._(
                "Name: %(name)s\nBackend: %(backend)s\nConfig ID: %(config)s\nRemote ID: %(remote)s\nRevision: %(revision)s\nRead-only diagnostics: every stored option value is redacted."
            ) % {
                "name": remote.name,
                "backend": remote.backend,
                "config": remote.config_id,
                "remote": remote.remote_id,
                "revision": remote.revision,
            }
            text += "\n\n" + "\n".join(
                f"{key} = " + self._("Redacted") for key in sorted(editor.present)
            )
            if tested := self.view.tests.get(remote.remote_id):
                from btclone.ui.remote_text import connection_text

                text += (
                    "\n\n"
                    + connection_text(tested.state, self._)
                    + "\n"
                    + self._(
                        "Checked: %(time)s; applies only to revision %(revision)s."
                    )
                    % {
                        "time": self.owner.frame.translation.time(
                            datetime.fromisoformat(tested.checked_at)
                        ),
                        "revision": tested.remote.revision,
                    }
                )
            show_details(self.view, self._("Remote details"), text)
            self.view.table.SetFocus()

        self.owner.submit(
            lambda: self.service.editor(remote, diagnostics=True),
            completed,
            "configuration",
        )

    def unavailable(self) -> None:
        self.owner.error(Issue.REMOTE_UNSUPPORTED)
