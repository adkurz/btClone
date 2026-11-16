"""Thin GUI dispatch; all transfer/configuration/filesystem work uses the worker."""

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import wx

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, NotificationMode
from btclone.domain.scheduling import Schedule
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
    restore_profile_focus,
    review_and_start,
)
from btclone.ui.transfer_text import run_state_text, run_status_text

if TYPE_CHECKING:
    from btclone.ui.controller import Controller


@dataclass(frozen=True)
class TransferReadback:
    """Worker results for the current display and any completed run to notify."""

    profiles: tuple[TransferProfile, ...]
    history: tuple[TransferRun, ...]
    latest: tuple[TransferRun, ...]
    schedules: tuple[Schedule, ...] = ()
    run: TransferRun | None = None
    completed: TransferRun | None = None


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
        self.history_view = owner.frame.transfer_history
        self.next_poll = 0.0
        self.loaded = False
        self.preparing = False
        self.current: TransferRun | None = None
        self.saved_profile_id = ""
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
            "run": self.run,
            "resync": self.resync,
            "cancel": self.cancel,
            "details": self.details,
            "schedule": self.scheduling.open,
        }
        for key, handler in self.handlers.items():
            owner.frame.Bind(
                wx.EVT_MENU, handler, id=owner.frame.actions["transfer_" + key]
            )
        for table, details, selection_changed in (
            (self.view.table, self.details, self.selection_changed),
            (
                self.history_view.table,
                self.history.details,
                self.history_selection_changed,
            ),
        ):
            table.Bind(wx.EVT_LIST_ITEM_SELECTED, selection_changed)
            table.Bind(wx.EVT_LIST_ITEM_DESELECTED, selection_changed)
            table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, details)
            table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        self.view.add.Bind(wx.EVT_BUTTON, self.create)
        self.view.start.Bind(wx.EVT_BUTTON, self.start)
        self.view.run.Bind(wx.EVT_BUTTON, self.run)
        self.history_view.run_details.Bind(wx.EVT_BUTTON, self.history.details)
        owner.frame.Bind(
            wx.EVT_MENU,
            self.history.details,
            id=owner.frame.actions["transfer_run_details"],
        )
        owner.frame.notebook.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self.page_changed)
        self.view.table.Bind(wx.EVT_KEY_DOWN, self.key)
        self.enable()

    def history_active(self) -> bool:
        return self.owner.frame.notebook.GetCurrentPage() == self.history_view

    def page_changed(self, event: wx.BookCtrlEvent) -> None:
        self.enable()
        event.Skip()

    def history_selection_changed(self, event: wx.ListEvent | None = None) -> None:
        selected = self.history_view.selected_run() is not None
        self.history_view.run_details.Enable(selected)
        frame = self.owner.frame
        frame.GetMenuBar().Enable(
            frame.actions["transfer_run_details"], self.history_active() and selected
        )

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
                else self._("Add a transfer profile to run it or preview its changes.")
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
        selected = None if self.history_active() else self.view.selected()
        correct = bool(
            selected
            and self.owner.remotes
            and selected.config_id == self.owner.remotes.config_id
        )
        flags = {
            "create": idle and ready,
            "edit": idle and ready and correct,
            "delete": idle and bool(selected),
            "start": idle and ready and correct and not self.scheduling.paused,
            "run": idle and ready and correct and not self.scheduling.paused,
            "resync": idle
            and ready
            and correct
            and not self.scheduling.paused
            and selected is not None
            and selected.kind == TransferKind.BISYNC,
            "schedule": idle and bool(selected) and self.scheduling.service is not None,
            "cancel": (self.service.active() or self.preparing)
            and not self.owner.closing,
            "details": selected is not None,
        }
        for key, enabled in flags.items():
            self.owner.frame.GetMenuBar().Enable(
                self.owner.frame.actions["transfer_" + key], enabled
            )
        self.view.add.Enable(flags["create"])
        self.view.start.Enable(flags["start"])
        self.view.run.Enable(flags["run"])
        self.history_selection_changed()
        self.history.enable()

    def poll(self) -> None:
        if self.owner.busy or self.owner.closing or time.monotonic() < self.next_poll:
            return
        if self.scheduling.opened and not self.service.active():
            return
        if self.recovery.poll():
            return
        if not self.loaded or self.service.active():
            self.next_poll = time.monotonic() + 1
            self.reload()
        else:
            self.scheduling.poll()

    def reload(self) -> None:
        before = self.history.before
        scheduler = self.scheduling.service
        allow_schedule = scheduler is not None and not any(
            isinstance(w, wx.Dialog) and w.IsModal() for w in wx.GetTopLevelWindows()
        )

        def work() -> TransferReadback:
            run = self.service.poll()
            if scheduler is not None:
                with self.scheduling.dispatch(allow_schedule) as dispatch:
                    run = scheduler.advance(run, allow_launch=dispatch)
            completed = run if run is not None and not run.state.active else None
            if scheduler is not None and completed is not None:
                with self.scheduling.dispatch(allow_schedule) as dispatch:
                    run = scheduler.tick(event=completed, dispatch=dispatch) or run
            try:
                return TransferReadback(
                    profiles=self.service.profiles(),
                    history=self.service.history(before),
                    latest=self.service.latest(),
                    schedules=scheduler.store.schedules() if scheduler else (),
                    run=run,
                    completed=completed,
                )
            except Exception:
                # A subsequent preview can be observed again from its process.
                # Keep the completed run available even if that preview started.
                pending = completed or run
                if pending is not None:
                    self.service.completed = pending
                raise

        self.owner.submit(
            work, self.render, "transfer", background=True, failed=self.failed
        )
        self.history.enable()

    def render(self, result: TransferReadback) -> None:
        self.loaded = True
        self.poll_issue = Issue.NONE
        self.view.render(result.profiles, result.latest, result.schedules)
        self.history_view.render(result.history)
        if self.saved_profile_id:
            self.view.select_profile(self.saved_profile_id)
            self.saved_profile_id = ""
        if run := result.run:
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
        if result.completed is not None:
            self.history.notify(result.completed)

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
        focus = wx.Window.FindFocus()
        self.owner.submit(
            lambda: self.service.defaults(binding.config_id),
            lambda defaults: self.show_form(
                binding.config_id, rows, profile, defaults, focus
            ),
            "transfer",
            failed=self.failed,
        )

    def show_form(
        self,
        config_id: str,
        rows,
        profile: TransferProfile | None,
        defaults: TransferDefaults,
        focus: wx.Window | None,
    ) -> None:
        """Build widgets only after the worker resolved the selected rclone defaults."""

        def submit(result: TransferProfile) -> None:
            def failed(issue: Issue) -> None:
                dialog.save_failed()
                self.recovery.request(issue)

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
            saved = dialog.ShowModal() == wx.ID_OK and dialog.result
        finally:
            dialog.Destroy()
        if saved:
            self.saved_profile_id = saved.profile_id
            self.owner.frame.notebook.SetSelection(
                self.owner.frame.notebook.FindPage(self.view)
            )
            self.view.table.SetFocus()
            self.reload()
        elif (
            focus
            and not focus.IsBeingDeleted()
            and focus.IsShownOnScreen()
            and focus.IsEnabled()
        ):
            focus.SetFocus()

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
        if profile is None or profile.kind != TransferKind.BISYNC:
            return

        def show(default: str | None) -> None:
            if self.view.selected() != profile or not self.view.run.IsEnabled():
                return
            mode = choose_resync(self.owner.frame, self._, default)
            if mode and self.view.selected() == profile:
                self.run(bisync_resync=mode)

        self.owner.submit(
            lambda: self.service.resync_default(profile.config_id),
            show,
            "transfer",
            failed=self.failed,
        )

    def run(self, event=None, *, bisync_resync: str = "") -> None:
        profile = self.view.selected()
        if profile is None or not self.view.run.IsEnabled():
            return
        self.review_id = ""
        self.history.before = ""
        self.preparing = True
        self.service.cancel.clear()
        self.owner.submit(
            lambda: self.service.start(
                profile.profile_id, reset_cancel=False, bisync_resync=bisync_resync
            ),
            self.started,
            "transfer",
            failed=self.failed,
        )
        self.enable()

    def start(self, event=None, *, bisync_resync="") -> None:
        """Prepare a fresh dry-run, then offer explicit review on the GUI thread."""
        profile = self.view.selected()
        if (
            profile is None
            or self.owner.busy
            or self.owner.closing
            or self.scheduling.paused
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
            # Keep the exit guard across native focus changes before review.
            self.preparing = True
        finally:
            self.preview_dialog = None
            self.review_id = ""
            dialog.finish()
            dialog.Destroy()
            restore_profile_focus(self)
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
        self.history.profile_details()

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
            frame = self.owner.frame
            if table == self.history_view.table:
                if self.history_view.selected_run() is not None:
                    item = menu.Append(wx.ID_ANY, frame.transfer_run_details_caption)
                    menu.Bind(wx.EVT_MENU, self.history.details, id=item.GetId())
                    table.PopupMenu(menu)
                return
            captions = frame.transfer_captions
            selected = self.view.selected()
            for key in (
                "start",
                "resync",
                *(key for key in captions if key not in {"start", "resync"}),
            ):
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

    def blocks_exit(self) -> bool:
        """Keep in-progress transfer preparation and execution under supervision."""
        return (
            self.service.active() or self.preparing or self.preview_dialog is not None
        )

    def request_exit(self) -> bool:
        if not self.blocks_exit():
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
