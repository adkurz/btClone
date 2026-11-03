"""Thin GUI dispatch; all transfer/configuration/filesystem work uses the worker."""

import time
from typing import TYPE_CHECKING

import wx

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, NotificationMode
from btclone.domain.transfers import (
    TransferDefaults,
    TransferKind,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.ui.config_dialog import confirmation
from btclone.ui.messages import issue_text
from btclone.ui.scheduling import SchedulingController
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_history import TransferHistory
from btclone.ui.transfer_preview import TransferPreviewDialog
from btclone.ui.transfer_recovery import TransferRecovery
from btclone.ui.transfer_review import (
    confirm_transfer,
    discard_review,
    review_and_start,
)
from btclone.ui.transfers_panel import (
    run_state_text,
    run_status_text,
)

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


class TransferController:
    def __init__(
        self,
        owner: Controller,
        service: TransferService,
        scheduler: Scheduler | None = None,
    ) -> None:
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
        self.history = TransferHistory(self)
        self.poll_issue = Issue.NONE
        self.scheduling = SchedulingController(self, scheduler)
        self.handlers = {
            "create": self.create,
            "edit": self.edit,
            "delete": self.delete,
            "start": self.start,
            "resync": self.resync,
            "cancel": self.cancel,
            "details": self.details,
            "schedule": self.scheduling.open,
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
                "This profile belongs to another configuration. Select its original configuration through Tools > Configuration. It will not follow a same-named remote in this configuration."
            )
        else:
            run = next(
                (
                    r
                    for r in self.view.latest_runs
                    if profile and r.profile.profile_id == profile.profile_id
                ),
                None,
            )
            message = (
                run_status_text(run, self._)
                if run
                else self._("No recorded run")
                if profile
                else self._(
                    "Use Transfer > Add to prepare a real job. Preview is required before every start. Only one transfer runs at a time; running mounts require an additional start confirmation."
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
            "resync": idle
            and ready
            and correct
            and selected is not None
            and selected.kind == TransferKind.BISYNC,
            "schedule": idle and bool(selected) and self.scheduling.service is not None,
            "cancel": (self.service.active() or self.preparing)
            and not self.owner.closing,
            "details": bool(selected or self.view.history.GetFirstSelected() >= 0),
        }
        for key, enabled in flags.items():
            self.owner.frame.GetMenuBar().Enable(
                self.owner.frame.actions["transfer_" + key], enabled
            )
        self.history.enable()

    def poll(self) -> None:
        if self.owner.busy or self.owner.closing or time.monotonic() < self.next_poll:
            return
        if self.scheduling.opened and not self.service.active():
            return
        if self.recovery.poll():
            return
        if (
            not self.loaded
            or self.service.active()
            or (
                self.scheduling.service is not None
                and self.scheduling.service.pending_preview is not None
            )
        ):
            self.next_poll = time.monotonic() + 1
            self.reload()
        else:
            self.scheduling.poll()

    def reload(self) -> None:
        before = self.history.before
        allow_schedule = self.scheduling.service is not None and not any(
            isinstance(w, wx.Dialog) and w.IsModal() for w in wx.GetTopLevelWindows()
        )

        def work():
            run = self.service.poll()
            if self.scheduling.service:
                run = self.scheduling.service.advance(run, allow_launch=allow_schedule)
                if run and not run.state.active:
                    started = self.scheduling.service.tick(
                        event=run, dispatch=allow_schedule
                    )
                    run = started or run
            try:
                return (
                    run,
                    self.service.profiles(),
                    self.service.history(before),
                    self.service.latest(),
                    self.scheduling.service.store.schedules()
                    if self.scheduling.service
                    else (),
                )
            except Exception:
                if run is not None:
                    self.service.completed = run
                raise

        self.owner.submit(
            work, self.render, "transfer", background=True, failed=self.failed
        )
        self.history.enable()

    def render(self, result) -> None:
        run, profiles, history, latest, *schedules = result
        self.loaded = True
        self.poll_issue = Issue.NONE
        self.view.render(profiles, history, latest, schedules[0] if schedules else None)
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
        if run:
            self.history.notify(run)

    def failed(self, issue: Issue) -> None:
        self.recovery.request(issue)
        reload = self.preparing or self.owner.background
        self.preparing = False
        self.loaded = not reload
        if reload:
            self.next_poll = time.monotonic() + 1
        self.review_id = ""
        if self.preview_dialog:
            self.preview_dialog.finish()
        self.view.status.set_text(issue_text(issue, self._))
        self.enable()
        if self.owner.background and self.poll_issue != issue:
            self.poll_issue = issue
            if self.owner.service.settings.notifications != NotificationMode.QUIET:
                self.owner.error(issue)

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
            def failed(issue: Issue) -> None:
                self.recovery.request(issue)
                dialog.save_failed()

            self.review_id = ""
            self.owner.submit(
                lambda: self.service.save(result),
                lambda _: dialog.saved(result),
                "transfer",
                failed=failed,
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

            def work():
                self.service.delete(profile.profile_id)
                if self.scheduling.service:
                    self.scheduling.service.reconcile_profiles()

            self.owner.submit(
                work,
                lambda _: self.reload(),
                "transfer",
            )

    def started(self, run: TransferRun) -> None:
        self.preparing = False
        self.current = run
        self.next_poll = 0
        self.view.status.set_text(run_state_text(run, self._))
        self.enable()

    def resync(self, event=None) -> None:
        from btclone.ui.bisync_options import choose_resync

        profile = self.view.selected()
        if profile and profile.kind == TransferKind.BISYNC:
            mode = choose_resync(self.owner.frame, self._)
            if mode:
                self.start(bisync_resync=mode)

    def start(self, event=None, *, bisync_resync="") -> None:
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
        self.history.before = ""
        self.preparing = True
        self.service.cancel.clear()
        dialog = self.preview_dialog = TransferPreviewDialog(
            self.owner.frame, self._, self.cancel
        )
        abandoned: TransferRun | None = None
        try:
            self.owner.submit(
                lambda: self.service.preview(
                    profile.profile_id,
                    reset_cancel=False,
                    **({"bisync_resync": bisync_resync} if bisync_resync else {}),
                ),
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
                or run.state == TransferState.FAILED
                or (
                    run.state != TransferState.REVIEW
                    and (
                        self.service.preview_catalog is None
                        or self.service.preview_catalog.complete
                    )
                )
                or (run.state == TransferState.REVIEW and self.review_id != run.run_id)
                or self.view.selected() != run.profile
            ):
                abandoned = run
                return
        finally:
            self.preview_dialog = None
            self.review_id = ""
            dialog.finish()
            dialog.Destroy()
            self.view.table.SetFocus()
            self.enable()
            if abandoned is not None and abandoned.state == TransferState.REVIEW:
                discard_review(self, abandoned)

        review_and_start(self, run, confirm_transfer)

    def cancel(self, event=None) -> None:
        self.service.cancel.set()
        self.view.status.set_text(
            self._(
                "Cancellation requested; waiting for the owned process to exit. Completed changes cannot be undone."
            )
        )
        self.next_poll = 0

    def details(self, event=None) -> None:
        self.history.details(event)

    def context(self, event) -> None:
        table = event.GetEventObject()
        position = event.GetPosition()
        previous = table.GetFirstSelected()
        if position == wx.DefaultPosition:
            row = table.GetFocusedItem() if previous >= 0 else -1
        else:
            row = table.HitTest(table.ScreenToClient(position))[0]
        if previous >= 0:
            table.Select(previous, False)
        if row >= 0:
            table.Select(row)
            table.Focus(row)
        table.SetFocus()
        menu = wx.Menu()
        try:
            self.enable()
            captions = self.owner.frame.transfer_captions
            selected = self.view.selected()
            for key in (
                "start",
                "resync",
                *(key for key in captions if key not in {"start", "resync"}),
            ):
                if table == self.view.history and key != "details":
                    continue
                if row < 0 and key != "create":
                    continue
                if key == "resync" and (
                    selected is None or selected.kind != TransferKind.BISYNC
                ):
                    continue
                item = menu.Append(wx.ID_ANY, captions[key])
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
