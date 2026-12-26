"""Native setup and continuation dialogs around the serialized remote service."""

from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue
from btclone.domain.remotes import (
    ConnectionState,
    Provider,
    ProviderCatalog,
    RemoteEditor,
    RemoteResult,
)
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.provider_picker import ProviderPicker
from btclone.ui.remote_advanced import RemoteAdvanced
from btclone.ui.remote_form import RemoteForm
from btclone.ui.remote_name_dialog import RemoteNameDialog
from btclone.ui.remote_setup import RemoteSetup
from btclone.ui.remote_text import (
    connection_details,
    connection_status,
    connection_text,
    saved_settings_rows,
)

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
        self.owner.prepare_dialog(
            "remote_create",
            self.service.catalog,
            self.choose_name,
            "configuration",
        )

    def choose_name(self, catalog: ProviderCatalog) -> None:
        focus = wx.Window.FindFocus()
        dialog = RemoteNameDialog(
            wx.GetTopLevelParent(self.view),
            {remote.name for remote in catalog.remotes},
            self._,
        )
        try:
            name = dialog.name if dialog.ShowModal() == wx.ID_OK else ""
        finally:
            dialog.Destroy()
            self._restore_focus(focus)
        if name:
            self.choose_provider(catalog, name)

    def choose_provider(self, catalog: ProviderCatalog, name: str) -> None:
        if provider := self.pick_provider(wx.GetTopLevelParent(self.view), catalog):
            # Let the result timer return before the assistant needs worker results.
            wx.CallAfter(self.create_form, catalog, provider, name)

    def create_form(
        self, catalog: ProviderCatalog, provider: Provider, name: str
    ) -> None:
        self.form(
            RemoteEditor(
                None,
                provider,
                {},
                config_id=catalog.config_id,
                targets=catalog.remotes,
            ),
            catalog=catalog,
            initial_name=name,
        )

    def pick_provider(
        self,
        parent: wx.Window,
        catalog: ProviderCatalog,
        selected: Provider | None = None,
    ) -> Provider | None:
        focus = wx.Window.FindFocus()
        metadata = self.view.translation.remote_metadata
        dialog = ProviderPicker(
            parent,
            catalog.providers,
            lambda provider: metadata(provider.name).description(provider),
            self._,
            selected=selected,
        )
        try:
            return dialog.selected if dialog.ShowModal() == wx.ID_OK else None
        finally:
            dialog.Destroy()
            self._restore_focus(focus)

    @staticmethod
    def _restore_focus(focus: wx.Window | None) -> None:
        # Ctrl+N can originate on any notebook page.
        if (
            focus
            and not focus.IsBeingDeleted()
            and focus.IsShownOnScreen()
            and focus.IsEnabled()
        ):
            focus.SetFocus()

    def edit(self, event: wx.Event | None = None) -> None:
        if not self.controller.allowed("remote_edit"):
            return
        remote = self.view.selected()
        if remote:
            self.owner.prepare_dialog(
                "remote_edit",
                lambda: self.service.editor(remote),
                lambda editor: wx.CallAfter(self.form, editor),
                "configuration",
            )

    def form(
        self,
        editor: RemoteEditor,
        *,
        authorize_again: bool = False,
        catalog: ProviderCatalog | None = None,
        initial_name: str = "",
    ) -> None:
        focus = wx.Window.FindFocus()
        replacement: tuple[Provider, str] | None = None

        def change_type(catalog: ProviderCatalog, form: RemoteForm) -> None:
            nonlocal replacement
            provider = self.pick_provider(form, catalog, editor.provider)
            if provider is not None and provider != editor.provider:
                replacement = provider, form.name
                form.EndModal(wx.ID_CANCEL)

        form = RemoteForm(
            wx.GetTopLevelParent(self.view),
            editor,
            self._,
            metadata=self.view.translation.remote_metadata(editor.provider.name),
            picker=self.owner.directory_picker,
            initial_name=initial_name,
            on_change_type=(
                partial(change_type, catalog) if catalog is not None else None
            ),
        )
        if authorize_again:
            form.SetTitle(self._("Authorize remote again"))
        setup = RemoteSetup(form, self, authorize_again=authorize_again)
        try:
            response = form.ShowModal()
            result = setup.result
            name = form.name
        finally:
            setup.dispose()
            form.dispose()
            self._restore_focus(focus)
        if replacement is not None and catalog is not None:
            wx.CallAfter(self.create_form, catalog, *replacement)
        elif response == wx.ID_OK and result is not None:
            self.completed(result)
            if editor.remote is None:
                show_details(
                    wx.GetTopLevelParent(self.view),
                    self._("Remote added"),
                    self._(
                        "Rclone added the remote %(name)s to the selected configuration."
                    )
                    % {"name": name},
                )
        elif setup.started:
            self.controller.refresh()

    def completed(self, result: RemoteResult) -> None:
        """Render live results; continuations belong to the shared assistant."""
        if result.question is not None:
            self.owner.error(Issue.REMOTE_SETUP)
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
                value=remote.name if action == "rename" else "",
            )
            try:
                if dialog.ShowModal() != wx.ID_OK:
                    return
                name = dialog.GetValue()
            finally:
                dialog.Destroy()
        if action == "delete" and not confirmation(
            self.view,
            self._("Remove remote definition"),
            self._(
                "Remove the definition %(name)s from this configuration? Remotes that reference this name may stop working."
            )
            % {"name": remote.name},
        ):
            return

        def refresh_after_failure(issue: Issue) -> None:
            self.controller.refresh()

        self.owner.submit(
            lambda: self.service.basic(action, remote, name),
            self.completed,
            "configuration",
            failed=refresh_after_failure,
        )

    def details(self, event: wx.Event | None = None) -> None:
        if not self.controller.allowed("remote_details"):
            return
        remote = self.view.selected()
        if remote is None:
            return

        def completed(editor: RemoteEditor) -> None:
            current = editor.remote or remote
            text = self._(
                "Name: %(name)s\nBackend: %(backend)s\nConfig ID: %(config)s\nRemote ID: %(remote)s\nRevision: %(revision)s"
            ) % {
                "name": current.name,
                "backend": current.backend,
                "config": current.config_id,
                "remote": current.remote_id,
                "revision": current.revision,
            }
            if editor.values:
                metadata = self.view.translation.remote_metadata(editor.provider.name)
                rows = saved_settings_rows(editor, metadata, self._)
                text += "\n\n" + self._("Saved settings") + "\n" + rows
            if tested := self.view.tests.get(remote.remote_id):
                text += (
                    "\n\n"
                    + connection_status(tested.state, self._, cause=tested.cause)
                    + "\n"
                    + connection_text(tested.state, self._, cause=tested.cause)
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
            if tested and tested.state != ConnectionState.SUCCESS:
                show_details(
                    self.view,
                    self._("Remote details"),
                    text,
                    technical_details=connection_details(tested, self._),
                    rclone_message=tested.rclone_message,
                    _=self._,
                )
            else:
                show_details(self.view, self._("Remote details"), text)
            self.view.table.SetFocus()

        self.owner.submit(
            lambda: self.service.editor(remote, diagnostics=True),
            completed,
            "configuration",
        )
