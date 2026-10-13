"""Native setup and continuation dialogs around the serialized remote service."""

from datetime import datetime
from typing import TYPE_CHECKING

import wx

from rclone_manager.domain.models import Issue
from rclone_manager.domain.remotes import ProviderCatalog, RemoteEditor, RemoteResult
from rclone_manager.ui.config_dialog import confirmation
from rclone_manager.ui.dialogs import show_details
from rclone_manager.ui.remote_form import OptionInput, RemoteForm

if TYPE_CHECKING:
    from rclone_manager.ui.remote_controller import RemoteController


class RemoteWorkflows:
    def __init__(self, controller: RemoteController) -> None:
        self.controller = controller
        self.owner, self.service, self.view, self._ = (
            controller.owner,
            controller.service,
            controller.view,
            controller._,
        )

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
                "Providers discovered from the selected rclone. Original descriptions are English; advanced authorization may require the next phase."
            ),
            self._("Choose backend"),
            [f"{p.name} — {p.description}" for p in providers],
        )
        try:
            if dialog.ShowModal() == wx.ID_OK:
                if providers[dialog.GetSelection()].name == "crypt":
                    self.unavailable()
                    return
                self.form(
                    RemoteEditor(
                        None,
                        providers[dialog.GetSelection()],
                        {},
                        scope=(catalog.config_id, catalog.revision),
                    )
                )
        finally:
            dialog.Destroy()
            self.view.table.SetFocus()

    def edit(self, event: wx.Event | None = None) -> None:
        if not self.controller.allowed("remote_edit"):
            return
        remote = self.view.selected()
        if remote:
            if remote.backend == "crypt":
                self.unavailable()
                return
            self.owner.submit(
                lambda: self.service.editor(remote), self.form, "configuration"
            )

    def consent(self, message: str) -> bool:
        configuration = self.owner.configuration
        return bool(configuration and configuration.shared_confirmation(message))

    def form(self, editor: RemoteEditor) -> None:
        form = RemoteForm(self.view, editor, self._)
        try:
            if form.ShowModal() != wx.ID_OK:
                return
            name, parameters, removed = (
                form.name.GetValue(),
                dict(form.parameters),
                form.removed,
            )
            ask_all = form.ask_all.GetValue()
        finally:
            form.dispose()
            self.view.table.SetFocus()
        if self.consent(self._("Save remote configuration")):
            self.owner.submit(
                lambda: self.service.begin(
                    name,
                    editor.provider.name,
                    parameters,
                    editor.remote,
                    removed,
                    ask_all,
                    editor.scope,
                ),
                self.completed,
                "configuration",
            )

    def completed(self, result: RemoteResult) -> None:
        if question := result.question:
            dialog = wx.Dialog(
                self.view,
                title=self._("Backend setup question"),
                style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
            )
            layout = wx.BoxSizer(wx.VERTICAL)
            layout.Add(
                wx.StaticText(
                    dialog,
                    label=self._(
                        "The backend requires another value. Its original question is available through Help; current secrets are hidden."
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
            control.action.SetSelection(1)
            control.control.Enable(True)
            control.action.Hide()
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
                self.owner.submit(
                    lambda: self.service.answer(question, answer),
                    self.completed,
                    "configuration",
                )
            return
        new = {r.remote_id for r in result.remotes} - {
            r.remote_id for r in self.view.rows
        }
        self.view.render(result.remotes)
        if len(new) == 1:
            row = next(i for i, r in enumerate(self.view.rows) if r.remote_id in new)
            current = self.view.table.GetFirstSelected()
            if current >= 0:
                self.view.table.Select(current, False)
            self.view.table.Select(row)
            self.view.table.Focus(row)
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
        if self.consent(self._("Change remote definition")):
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
                from rclone_manager.ui.remote_text import connection_text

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
