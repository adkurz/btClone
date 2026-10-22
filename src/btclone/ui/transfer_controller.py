"""Thin GUI dispatch; all transfer/configuration/filesystem work uses the worker."""

import time
from typing import TYPE_CHECKING

import wx

from btclone.application.transfers import TransferService
from btclone.domain.models import Issue
from btclone.domain.transfers import (
    TransferDefaults,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_preview import TransferPreviewDialog
from btclone.ui.transfer_recovery import TransferRecovery
from btclone.ui.transfer_review import confirm_transfer
from btclone.ui.transfers_panel import (
    detail_text,
    profile_text,
    review_text,
    run_state_text,
    run_status_text,
)

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class TransferController:
    def __init__(self, owner: Controller, service: TransferService) -> None:
        self.owner, self.service, self.view, self._ = (
            owner,
            service,
            owner.frame.transfers,
            owner._,
        )
        self.next_poll = 0.0
        self.loaded = False
        self.preparing = False
        self.current: TransferRun | None = None
        self.review_id = ""
        self.preview_dialog: TransferPreviewDialog | None = None
        self.recovery = TransferRecovery(self)
        self.handlers = {
            "create": self.create,
            "edit": self.edit,
            "delete": self.delete,
            "start": self.start,
            "cancel": self.cancel,
            "details": self.details,
            "resolve": self.recovery.check,
        }
        for key, handler in self.handlers.items():
            owner.frame.Bind(
                wx.EVT_MENU, handler, id=owner.frame.actions["transfer_" + key]
            )
        for table in (self.view.table, self.view.history):
            table.Bind(wx.EVT_LIST_ITEM_SELECTED, self.selection_changed)
            table.Bind(wx.EVT_LIST_ITEM_DESELECTED, self.selection_changed)
            table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.details)
            table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        self.view.table.Bind(wx.EVT_KEY_DOWN, self.key)
        self.view.resolve.Bind(wx.EVT_BUTTON, self.recovery.check)
        self.enable()

    def selection_changed(self, event=None) -> None:
        self.enable()
        if self.service.active() or self.preparing:
            return
        profile = self.view.selected()
        if not self.owner.remotes or not self.owner.remotes.ready:
            message = self.recovery.blocked_text()
        elif profile and profile.config_id != self.owner.remotes.config_id:
            message = self._(
                "This profile belongs to another configuration. Select its original configuration through Tools > Configuration; details show the bound configuration UUID. It will not follow a same-named remote in this configuration."
            )
        else:
            run = next(
                (
                    r
                    for r in self.view.runs
                    if profile and r.profile.profile_id == profile.profile_id
                ),
                None,
            )
            message = (
                run_status_text(run, self._)
                if run
                else self._("Not run")
                if profile
                else self._(
                    "Use Transfer > Add to prepare a real job. Preview is required before every start. Only one transfer runs at a time; stop mounts before starting transfers."
                )
            )
        if self.view.status.text != message:
            self.view.status.set_text(message)

    def enable(self) -> None:
        available = self.loaded and not self.owner.busy and not self.owner.closing
        idle = (
            available
            and not self.service.active()
            and not self.preparing
            and self.preview_dialog is None
        )
        ready = bool(self.owner.remotes and self.owner.remotes.ready)
        selected = self.view.selected()
        correct = bool(
            selected
            and self.owner.remotes
            and selected.config_id == self.owner.remotes.config_id
        )
        flags = {
            "create": idle and ready,
            "edit": idle and ready and correct,
            "delete": idle and bool(selected),
            "start": idle and ready and correct,
            "cancel": (self.service.active() or self.preparing)
            and not self.owner.closing,
            "details": bool(selected or self.view.history.GetFirstSelected() >= 0),
            "resolve": self.recovery.available(),
        }
        for key, enabled in flags.items():
            self.owner.frame.GetMenuBar().Enable(
                self.owner.frame.actions["transfer_" + key], enabled
            )
        self.view.resolve.Enable(flags["resolve"])

    def poll(self) -> None:
        if self.owner.busy or self.owner.closing or time.monotonic() < self.next_poll:
            return
        if not self.loaded or self.service.active():
            self.next_poll = time.monotonic() + 1
            self.reload()

    def reload(self) -> None:
        def work():
            return self.service.poll(), self.service.profiles(), self.service.history()

        self.owner.submit(
            work, self.render, "transfer", background=True, failed=self.failed
        )

    def render(self, result) -> None:
        run, profiles, history = result
        self.loaded = True
        self.view.render(profiles, history)
        if run:
            self.current = run
            self.review_id = run.run_id if run.state == TransferState.REVIEW else ""
            message = run_status_text(run, self._)
            if self.view.status.text != message:
                self.view.status.set_text(message)
            if self.preview_dialog:
                self.preview_dialog.update(run)
                if not run.state.active:
                    self.preview_dialog.finish()
        else:
            self.selection_changed()
        self.enable()

    def failed(self, issue: Issue) -> None:
        reload = self.preparing
        self.preparing = False
        self.loaded = not reload
        if reload:
            self.next_poll = 0
        self.review_id = ""
        if self.preview_dialog:
            self.preview_dialog.finish()
        self.view.status.set_text(issue_text(issue, self._))
        self.enable()

    def create(self, event=None) -> None:
        self.form()

    def edit(self, event=None) -> None:
        if self.view.selected():
            self.form(self.view.selected())

    def form(self, profile=None) -> None:
        if not self.owner.remotes or not self.owner.configuration:
            return
        binding = self.owner.configuration.current.binding
        if binding is None:
            return
        rows = self.owner.frame.remotes.rows
        self.owner.submit(
            lambda: self.service.defaults(binding.config_id),
            lambda defaults: self.show_form(binding.config_id, rows, profile, defaults),
            "transfer",
            failed=self.failed,
        )

    def show_form(
        self,
        config_id: str,
        rows,
        profile: TransferProfile | None,
        defaults: TransferDefaults,
    ) -> None:
        """Build widgets only after the worker resolved the selected rclone defaults."""

        def submit(result: TransferProfile) -> None:
            self.review_id = ""
            self.owner.submit(
                lambda: self.service.save(result),
                lambda _: dialog.saved(result),
                "transfer",
                failed=lambda issue: dialog.save_failed(),
            )

        dialog = TransferForm(
            self.owner.frame,
            self.owner.frame.translation,
            config_id,
            rows,
            profile,
            defaults=defaults,
            submit=submit,
        )
        try:
            if dialog.ShowModal() == wx.ID_OK and dialog.result:
                self.reload()
                self.owner.frame.notebook.SetSelection(
                    self.owner.frame.notebook.FindPage(self.view)
                )
        finally:
            dialog.Destroy()
            self.view.table.SetFocus()

    def delete(self, event=None) -> None:
        if (profile := self.view.selected()) and confirmation(
            self.owner.frame,
            self._("Remove transfer profile"),
            self._(
                "Remove this transfer profile? Run history and all local and remote content are preserved."
            ),
        ):
            self.review_id = ""
            self.owner.submit(
                lambda: self.service.delete(profile.profile_id),
                lambda _: self.reload(),
                "transfer",
            )

    def started(self, run: TransferRun) -> None:
        self.preparing = False
        self.current = run
        self.next_poll = 0
        self.view.status.set_text(run_state_text(run, self._))
        self.enable()

    def start(self, event=None) -> None:
        """Prepare a fresh dry-run, then offer explicit review on the GUI thread."""
        profile = self.view.selected()
        if (
            profile is None
            or self.owner.busy
            or self.owner.closing
            or self.preparing
            or self.preview_dialog is not None
            or self.service.active()
            or not self.owner.remotes
            or not self.owner.remotes.ready
            or profile.config_id != self.owner.remotes.config_id
        ):
            return
        self.review_id = ""
        self.preparing = True
        self.service.cancel.clear()
        dialog = self.preview_dialog = TransferPreviewDialog(
            self.owner.frame, self._, self.cancel
        )
        try:
            self.owner.submit(
                lambda: self.service.preview(profile.profile_id, reset_cancel=False),
                self.started,
                "transfer",
                failed=self.failed,
            )
            dialog.ShowModal()
            run = self.current
            if (
                dialog.cancelled
                or self.owner.closing
                or run is None
                or run.state != TransferState.REVIEW
                or self.review_id != run.run_id
                or self.view.selected() != run.profile
            ):
                return
        finally:
            self.preview_dialog = None
            self.review_id = ""
            dialog.finish()
            dialog.Destroy()
            self.view.table.SetFocus()
            self.enable()

        try:
            if confirm_transfer(
                self.owner.frame,
                self._("Review and start transfer"),
                review_text(run, self._),
                self._,
            ):
                self.review_id = ""
                self.preparing = True
                self.service.cancel.clear()
                self.owner.submit(
                    lambda: self.service.execute(run.run_id, confirmed=True),
                    self.started,
                    "transfer",
                    failed=self.failed,
                )
        finally:
            self.review_id = ""
            self.view.table.SetFocus()

    def cancel(self, event=None) -> None:
        self.service.cancel.set()
        self.view.status.set_text(
            self._(
                "Cancellation requested; waiting for the owned process to exit. Completed changes cannot be undone."
            )
        )
        self.next_poll = 0

    def details(self, event=None) -> None:
        row = self.view.history.GetFirstSelected()
        history_focused = wx.Window.FindFocus() == self.view.history
        selected = self.view.selected()
        run = (
            self.view.runs[row]
            if history_focused and 0 <= row < len(self.view.runs)
            else next(
                (
                    r
                    for r in self.view.runs
                    if selected and r.profile.profile_id == selected.profile_id
                ),
                None,
            )
        )
        if run:
            show_details(
                self.owner.frame, self._("Transfer details"), detail_text(run, self._)
            )
        elif selected:
            show_details(
                self.owner.frame,
                self._("Transfer details"),
                profile_text(selected, self._) + "\n\n" + self._("Not run"),
            )

    def context(self, event) -> None:
        table = event.GetEventObject()
        position = event.GetPosition()
        row = (
            table.GetFocusedItem()
            if position == wx.DefaultPosition
            else table.HitTest(table.ScreenToClient(position))[0]
        )
        previous = table.GetFirstSelected()
        if previous >= 0:
            table.Select(previous, False)
        if row >= 0:
            table.Select(row)
            table.Focus(row)
        table.SetFocus()
        menu = wx.Menu()
        try:
            self.enable()
            for key, caption in self.owner.frame.transfer_captions.items():
                if table == self.view.history and key not in {"details", "resolve"}:
                    continue
                if row < 0 and key not in {"create", "resolve"}:
                    continue
                item = menu.Append(wx.ID_ANY, caption)
                item.Enable(
                    self.owner.frame.GetMenuBar().IsEnabled(
                        self.owner.frame.actions["transfer_" + key]
                    )
                )
                menu.Bind(wx.EVT_MENU, self.handlers[key], id=item.GetId())
            if menu.GetMenuItemCount():
                table.PopupMenu(menu)
        finally:
            menu.Destroy()
            table.SetFocus()

    def request_exit(self) -> bool:
        if not self.service.active() and not self.preparing:
            return True
        self.owner.frame.SetStatusText(
            self._(
                "A transfer is active. Cancel it from Transfer > Cancel and wait for its result before exiting."
            )
        )
        return False

    def key(self, event) -> None:
        if (
            event.GetKeyCode() == wx.WXK_DELETE
            and self.owner.frame.GetMenuBar().IsEnabled(
                self.owner.frame.actions["transfer_delete"]
            )
        ):
            self.delete()
        else:
            event.Skip()

    def help(self) -> None:
        self.recovery.help()
