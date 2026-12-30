"""Thin GUI dispatch; all transfer/configuration/filesystem work uses the worker."""

import time
from dataclasses import dataclass
from functools import partial
from threading import Event
from typing import TYPE_CHECKING

import wx

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.models import Issue, NotificationMode, OperationError
from btclone.domain.remotes import Remote
from btclone.domain.scheduling import Schedule
from btclone.domain.transfer_queue import QueueSnapshot
from btclone.domain.transfers import (
    TransferDefaults,
    TransferKind,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.ui.config_dialog import confirmation
from btclone.ui.messages import issue_text
from btclone.ui.profile_copies import copy_draft
from btclone.ui.scheduling import SchedulingController
from btclone.ui.transfer_exit import TransferExit
from btclone.ui.transfer_form import TransferForm
from btclone.ui.transfer_history import TransferHistory
from btclone.ui.transfer_preview import TransferPreviewDialog
from btclone.ui.transfer_queue import QueueController
from btclone.ui.transfer_recovery import TransferRecovery
from btclone.ui.transfer_review import (
    TransferLaunch,
    confirm_transfer,
    discard_review,
    restore_profile_focus,
    review_and_start,
)
from btclone.ui.transfer_text import run_state_text, run_status_text
from btclone.ui.transfers_panel import selected_rows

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
    queue: QueueSnapshot = QueueSnapshot()
    active: tuple[TransferRun, ...] = ()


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
        self.progress = owner.frame.transfer_progress
        self.next_poll = 0.0
        self.loaded = False
        self.preparing = False
        self.launch: TransferLaunch | None = None
        self.menu_request = 0
        self.current: TransferRun | None = None
        self.active_runs: dict[str, TransferRun] = {}
        self.saved_profile_id = ""
        self.review_id = ""
        self.preview_dialog: TransferPreviewDialog | None = None
        self.recovery = TransferRecovery(self)
        self.history = TransferHistory(self)
        self.poll_issue = Issue.NONE
        self.exit = TransferExit(self)
        self.scheduling = SchedulingController(self, scheduler)
        self.queue = QueueController(self)
        self.captions = {
            "run_now": self._("R&un directly\tCtrl+Enter"),
            "enqueue": self._("Add to &queue\tShift+Enter"),
            "start": self._("&Show preview...\tCtrl+Shift+Enter"),
            "resync": self._("&Initialize / resync Bisync..."),
            "create": self._("&Add transfer..."),
            "edit": self._("&Edit...\tCtrl+E"),
            "duplicate": self._("Du&plicate...\tCtrl+D"),
            "delete": self._("&Remove..."),
            "cancel": self._("&Cancel transfer..."),
            "details": self._("Transfer &details..."),
            "schedule": self._("Sc&hedule..."),
        }
        self.handlers = {
            "create": self.create,
            "edit": self.edit,
            "duplicate": self.duplicate,
            "delete": self.delete,
            "start": self.start,
            "run_now": self.run_now,
            "enqueue": self.queue.add_profile,
            "resync": self.resync,
            "cancel": self.confirm_cancel,
            "details": self.details,
            "schedule": self.scheduling.open,
        }
        owner.frame.Bind(
            wx.EVT_MENU, self.create, id=owner.frame.actions["transfer_create"]
        )
        owner.frame.Bind(
            wx.EVT_MENU,
            self.create_temporary,
            id=owner.frame.actions["transfer_temporary"],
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
        self.history_view.run_details.Bind(wx.EVT_BUTTON, self.history.details)
        self.progress.details.Bind(wx.EVT_BUTTON, self.progress_details)
        self.progress.cancel.Bind(wx.EVT_BUTTON, self.cancel_progress)
        self._edit_id = wx.NewIdRef()
        self._duplicate_id = wx.NewIdRef()
        self._direct_id = wx.NewIdRef()
        self._queue_id = wx.NewIdRef()
        self._preview_id = wx.NewIdRef()
        self.view.table.SetAcceleratorTable(
            wx.AcceleratorTable(
                [
                    (wx.ACCEL_CTRL, ord("E"), int(self._edit_id)),
                    (wx.ACCEL_CTRL, ord("D"), int(self._duplicate_id)),
                    (wx.ACCEL_CTRL, wx.WXK_RETURN, int(self._direct_id)),
                    (wx.ACCEL_SHIFT, wx.WXK_RETURN, int(self._queue_id)),
                    (
                        wx.ACCEL_CTRL | wx.ACCEL_SHIFT,
                        wx.WXK_RETURN,
                        int(self._preview_id),
                    ),
                ]
            )
        )
        self.view.table.Bind(wx.EVT_MENU, self._edit_shortcut, id=int(self._edit_id))
        self.view.table.Bind(wx.EVT_MENU, self.duplicate, id=int(self._duplicate_id))
        self.view.table.Bind(wx.EVT_MENU, self.run_now, id=int(self._direct_id))
        self.view.table.Bind(
            wx.EVT_MENU, self.queue.add_profile, id=int(self._queue_id)
        )
        self.view.table.Bind(
            wx.EVT_MENU, self._preview_shortcut, id=int(self._preview_id)
        )
        self.view.table.Bind(wx.EVT_KEY_DOWN, self.key)
        self.enable()

    def history_selection_changed(self, event: wx.ListEvent | None = None) -> None:
        self.history_view.run_details.Enable(
            self.history_view.selected_run() is not None
        )

    def selection_changed(self, event=None) -> None:
        self.enable()
        if self.service.active() or self.preparing:
            return
        profile = self.view.selected()
        if (
            self.view.table.GetSelectedItemCount() > 1
            and self.owner.remotes
            and self.owner.remotes.ready
            and self.queue.matches(self.view.selection())
        ):
            message = self._(
                "Profiles selected: %(count)d. Add to queue places them in list order."
            ) % {"count": self.view.table.GetSelectedItemCount()}
        elif not self.owner.remotes or not self.owner.remotes.ready:
            message = self.recovery.blocked_text()
        elif any(
            p.config_id != self.owner.remotes.config_id for p in self.view.selection()
        ):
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
                run_status_text(run, self._, saved_profile=profile)
                if run
                else self._("No recorded run")
                if profile
                else self._("Add a transfer profile to run it or preview its changes.")
            )
        if self.view.status.text != message:
            self.view.status.set_text(message)

    def enable(self) -> None:
        frame = self.owner.frame
        availability = self.availability()
        menu = frame.GetMenuBar()
        menu.Enable(frame.actions["transfer_create"], availability["create"])
        menu.Enable(frame.actions["transfer_temporary"], availability["temporary"])
        self.history_selection_changed()
        self.history.enable()
        self.queue.enable()
        if run := self.progress.run:
            active = (
                self.preparing and self.progress.launch_issue == Issue.NONE
                if run.preview
                else run.state == TransferState.RUNNING and self.service.active()
            )
            cancel_requested = active and (
                self.service.cancel.is_set()
                or self.service.cancel_run_id == run.run_id
                or (
                    len(self.active_runs) > 1
                    and self.service.pool.cancelling(run.run_id)
                )
            )
            self.progress.refresh(
                self.view.size_unit,
                can_cancel=active and not cancel_requested and not self.owner.closing,
                cancel_requested=cancel_requested,
                launch_active=run.preview and self.service.active(),
            )

    def availability(self) -> dict[str, bool]:
        """Compute the current permissions for transfer profile actions."""
        available = (
            self.loaded
            and not self.owner.closing
            and not self.service.active()
            and not self.preparing
            and self.preview_dialog is None
        )
        idle = available and not self.owner.busy
        ready = bool(self.owner.remotes and self.owner.remotes.ready)
        can_create = (
            available and ready and (not self.owner.busy or self.owner.background)
        )
        selected = self.view.selected()
        correct = bool(
            selected
            and self.owner.remotes
            and selected.config_id == self.owner.remotes.config_id
        )
        can_queue = (
            self.loaded
            and ready
            and self.queue.available()
            and not self.preparing
            and self.preview_dialog is None
        )
        target = self.cancel_target()
        return {
            "enqueue": can_queue and self.queue.matches(self.view.selection()),
            "create": can_create
            and not self.owner.frame.dialog_preparing("transfer_create"),
            "temporary": (
                can_queue
                and not self.scheduling.launch_paused
                and not self.owner.frame.dialog_preparing("transfer_temporary")
            ),
            "edit": idle and ready and correct,
            "duplicate": can_create
            and correct
            and not self.owner.frame.dialog_preparing("transfer_create"),
            "delete": idle and bool(selected),
            "start": idle and ready and correct and not self.scheduling.launch_paused,
            "run_now": can_queue and correct and self._free_slot(selected),
            "resync": idle
            and ready
            and correct
            and not self.scheduling.launch_paused
            and selected is not None
            and selected.kind == TransferKind.BISYNC,
            "schedule": idle and bool(selected) and self.scheduling.service is not None,
            "cancel": target is not None
            and (target is self.launch or self.service.active())
            and not self.owner.closing,
            "details": selected is not None,
        }

    def _free_slot(self, profile: TransferProfile | None) -> bool:
        """Check visible owners only. Resolve storage conflicts on the worker."""
        if not self.service.active():
            return True
        runs = self.active_runs
        return bool(
            profile
            and runs
            and len(runs) < self.service.queue.limits.slots
            and self.service.queue.requested == self.service.queue.limits
            and not any(
                r.profile.profile_id == profile.profile_id
                or r.preview
                or r.failure_stage
                or r.bisync_resync
                for r in runs.values()
            )
        )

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
        elif not self.scheduling.poll():
            self.queue.poll()

    def reload(self) -> None:
        before = self.history.before
        scheduler = self.scheduling.service
        modal = any(
            isinstance(w, wx.Dialog) and w.IsModal() for w in wx.GetTopLevelWindows()
        )
        # A storage pause also covers the last completion, even with one slot.
        # Keep delivering its event without claiming the follow-up until Resume.
        allow_dispatch = not modal and not self.queue.storage_error
        parallel = (
            allow_dispatch
            and self.service.queue.snapshot.capacity in range(2, 9)
            and not self.owner.startup_discovery
            and not self.queue.pending
            and not self.preparing
            and not self.preview_dialog
            and not self.scheduling.opened
        )

        def work() -> TransferReadback:
            run = self.service.poll()
            completed = run if run is not None and not run.state.active else None
            try:
                if scheduler is not None:
                    with self.scheduling.dispatch(allow_dispatch) as dispatch:
                        run = scheduler.advance(run, allow_launch=dispatch)
                    if completed is None and not (parallel and run and not run.preview):
                        scheduler.tick(dispatch=False)
                if parallel and run and run.state.active and not run.preview:
                    run = self.scheduling.fill_slot() or run
                if completed:
                    self.service.queue.finish(completed)
                    if scheduler is not None:
                        run = (
                            self.scheduling.tick(
                                completed,
                                allowed=allow_dispatch
                                and not (parallel and self.service.active()),
                            )
                            or run
                        )
                return TransferReadback(
                    profiles=self.service.profiles(),
                    history=self.service.history(before),
                    latest=self.service.latest(),
                    schedules=scheduler.store.schedules() if scheduler else (),
                    run=run,
                    completed=completed,
                    queue=self.service.queue.snapshot,
                    active=tuple(self.service.pool.runs()),
                )
            except Exception:
                # Retry delivery even if only some dependent schedules saved
                # the event. Dispatch can retain a newer launch failure here
                # only after saving the previous run's event.
                pending = completed
                if pending is not None and self.service.completed is None:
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
        self.active_runs = {r.run_id: r for r in result.active}
        if result.completed and self.active_runs:
            self.next_poll = 0
        # A scheduled launch can replace result.run on the same poll.
        self._track_progress(result.completed)
        self._track_progress(result.run)
        if (
            (pending := self.progress.run)
            and pending.preview
            and self.progress.launch_issue != Issue.NONE
        ):
            # A launch failure may have been saved without starting a child.
            self._track_progress(
                next(
                    (
                        run
                        for run in result.history
                        if not run.preview
                        and run.profile.profile_id == pending.profile.profile_id
                    ),
                    None,
                )
            )
        if self.saved_profile_id:
            self.view.select_profile(self.saved_profile_id)
            self.saved_profile_id = ""
        if self.active_runs:
            temporary = next(
                (r for r in self.active_runs.values() if r.temporary), None
            )
            if temporary and temporary != result.run:
                self._track_progress(temporary)
        if run := (
            next(iter(self.active_runs.values()), None)
            if result.completed and result.active
            else result.run
        ):
            self.current = run
            self.review_id = run.run_id if run.state == TransferState.REVIEW else ""
            message = run_status_text(
                run, self._, saved_profile=self.view.saved_profile(run)
            )
            if self.view.status.text != message:
                self.view.status.set_text(message)
            if self.preview_dialog:
                self.preview_dialog.update(run)
                if not run.state.active:
                    self.preview_dialog.finish()
        else:
            self.selection_changed()
        self.queue.render(result.queue)
        self.enable()
        if (
            result.completed
            and result.completed.run_id == result.queue.last_completed_id
        ):
            self.history.notify_queue(result.completed, result.queue)
        else:
            if result.completed is not None:
                self.history.notify(result.completed)
            self.history.finish_batch(result.queue)

    def failed(self, issue: Issue) -> None:
        self.launch = None
        self.recovery.request(issue)
        if issue == Issue.STATE_STORAGE and self.owner.background:
            self.queue.storage_error = True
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
            cancelled_for_exit = issue == Issue.CANCELLED and self.exit.waiting
            if (
                not cancelled_for_exit
                and self.owner.service.settings.notifications != NotificationMode.QUIET
            ):
                self.owner.error(issue)

    def create(self, event: wx.CommandEvent | None = None) -> None:
        if self.availability()["create"]:
            self.form()

    def create_temporary(self, event: wx.CommandEvent | None = None) -> None:
        if self.availability()["temporary"]:
            self.form(temporary=True)

    def edit(self, event=None) -> None:
        if self.view.selected():
            self.form(self.view.selected())

    def duplicate(self, event: wx.Event | None = None) -> None:
        profile = self.view.selected()
        if profile and self.availability()["duplicate"]:
            self.form(profile, duplicate=True)

    def form(
        self,
        profile: TransferProfile | None = None,
        *,
        temporary: bool = False,
        duplicate: bool = False,
    ) -> None:
        if not self.owner.remotes or not self.owner.configuration:
            return
        binding = self.owner.configuration.current.binding
        if binding is None:
            return
        rows = self.owner.frame.remotes.rows
        focus = wx.Window.FindFocus()
        # A visible active transfer allows a draft for later review. Never
        # silently switch an ordinary request to draft mode during admission.
        draft_only = temporary and self.service.active()

        def load() -> TransferDefaults:
            # A scheduled transfer can start in the background before our turn.
            if (
                not draft_only
                and (profile is None or duplicate)
                and self.service.active()
            ):
                raise OperationError(Issue.TRANSFER_BUSY)
            return self.service.defaults(
                binding.config_id, include_bisync=not temporary
            )

        def show(defaults: TransferDefaults) -> None:
            self.show_form(
                binding.config_id,
                rows,
                profile,
                defaults,
                focus,
                temporary=temporary,
                duplicate=duplicate,
            )

        if profile is not None and not duplicate:
            self.owner.prepare_dialog(
                "transfer_edit", load, show, "transfer", failed=self.failed
            )
            return

        def failed(issue: Issue) -> None:
            if issue not in {Issue.TRANSFER_BUSY, Issue.WORK_QUEUE_FULL}:
                self.failed(issue)

        self.owner.prepare_dialog(
            "transfer_temporary" if temporary else "transfer_create",
            load,
            show,
            "transfer",
            failed=failed,
        )

    def show_form(
        self,
        config_id: str,
        rows: tuple[Remote, ...],
        profile: TransferProfile | None,
        defaults: TransferDefaults,
        focus: wx.Window | None,
        *,
        temporary: bool = False,
        duplicate: bool = False,
    ) -> None:
        """Build widgets only after the worker resolved the selected rclone defaults."""

        def submit(result: TransferProfile) -> None:
            def failed(issue: Issue) -> None:
                dialog.save_failed()
                self.recovery.request(issue)

            self.review_id = ""

            def save() -> None:
                if duplicate and profile is not None:
                    self.service.save_duplicate(profile, result)
                else:
                    self.service.save(result)

            self.owner.submit(
                save,
                lambda _: dialog.saved(result),
                "transfer",
                failed=failed,
            )

        dialog = TransferForm(
            self.owner.frame,
            self.owner.frame.translation,
            config_id,
            rows,
            copy_draft(profile, self.view.rows, self._)
            if duplicate and profile
            else profile,
            defaults=defaults,
            submit=None if temporary else submit,
            picker=self.owner.directory_picker,
            temporary=temporary,
            duplicate=duplicate,
        )
        if temporary and self.service.active():
            dialog.defer.SetValue(True)
            dialog.defer.Disable()
        try:
            result = dialog.result if dialog.ShowModal() == wx.ID_OK else None
            defer = temporary and dialog.defer.GetValue()
        finally:
            dialog.Destroy()
        if result and not temporary:
            self.saved_profile_id = result.profile_id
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
        if result and defer:
            self.queue.add(result, draft=True)
        elif result and temporary:
            self.start(draft=result)

    def delete(self, event=None) -> None:
        profile = self.view.selected()
        if not profile:
            return
        message = self._(
            "Remove this transfer profile? Run history and all local and remote content are preserved."
        )
        if any(
            e.profile.profile_id == profile.profile_id
            for e in self.queue.view.snapshot.manual
        ):
            message += "\n\n" + self._(
                "Jobs already in the queue will still run with their saved settings. Remove them separately if they are no longer needed."
            )
        if confirmation(
            self.owner.frame,
            self._("Remove transfer profile"),
            message,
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
        if launch := self.launch:
            launch.run_id = run.run_id
            if launch.parallel_cancel and launch.parallel_cancel.is_set():
                # The worker may have launched before the GUI received the result.
                self.service.cancel_run_id = run.run_id
            self.launch = None
        self.preparing = False
        self.current = run
        self.active_runs[run.run_id] = run
        self._track_progress(run)
        if not run.preview:
            self.queue.render(self.service.queue.snapshot)
        if not run.preview and not run.temporary:
            self.view.show_started(run)
        self.next_poll = 0
        self.view.status.set_text(
            run_state_text(run, self._, saved_profile=self.view.saved_profile(run))
        )
        self.enable()

    def resync(self, event=None) -> None:
        from btclone.ui.bisync_options import choose_resync

        profile = self.view.selected()
        if profile is None or profile.kind != TransferKind.BISYNC:
            return

        def show(default: str | None) -> None:
            if (
                self.owner.frame.notebook.GetCurrentPage() != self.view
                or self.view.selected() != profile
                or not self.availability()["resync"]
            ):
                return
            mode = choose_resync(self.owner.frame, self._, default)
            if mode and self.view.selected() == profile:
                self.run_now(bisync_resync=mode)

        self.owner.submit(
            lambda: self.service.resync_default(profile.config_id),
            show,
            "transfer",
            failed=self.failed,
        )

    def run_now(self, event=None, *, bisync_resync: str = "") -> None:
        """Start one profile directly without changing the queue or its pause state."""
        profile = self.view.selected()
        if (
            profile is None
            or not self.availability()["resync" if bisync_resync else "run_now"]
        ):
            return
        if self.owner.busy:
            # Only a background poll can be pending here. Check its result before
            # taking cancellation ownership, and never start a replacement selection.
            def checked(allowed: bool) -> None:
                if allowed and self.view.selected() == profile:
                    self.run_now()

            self.owner.submit(
                lambda: self.service.can_run_now(profile),
                checked,
                "transfer",
                failed=self.failed,
            )
            return
        self.review_id = ""
        self.history.before = ""
        self.preparing = True
        # A second launch must never use the signal that cancels every child.
        cancel = Event() if self.service.active() else None
        self.launch = TransferLaunch(profile, parallel_cancel=cancel)
        if cancel is None:
            self.service.cancel.clear()
        self.owner.submit(
            lambda: self.service.start(
                profile.profile_id,
                reset_cancel=False,
                bisync_resync=bisync_resync,
                launch_cancel=cancel,
            ),
            self.started,
            "transfer",
            failed=self.failed,
        )
        self.enable()

    def start(
        self,
        event: wx.CommandEvent | None = None,
        *,
        bisync_resync: str = "",
        draft: TransferProfile | None = None,
    ) -> None:
        """Prepare a fresh dry-run, then offer explicit review on the GUI thread."""
        profile = draft if draft is not None else self.view.selected()
        if (
            profile is None
            or (self.owner.busy and not (draft is not None and self.owner.background))
            or self.owner.closing
            or self.scheduling.launch_paused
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
                    draft if draft is not None else profile.profile_id,
                    reset_cancel=False,
                    bisync_resync=bisync_resync,
                    temporary=draft is not None,
                ),
                self.started,
                "transfer",
                failed=self.failed,
            )
            if not self.preparing:
                return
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
                or (draft if draft is not None else self.view.selected()) != run.profile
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
            if draft is None:
                restore_profile_focus(self)
            self.enable()
            if abandoned is not None and abandoned.state == TransferState.REVIEW:
                discard_review(self, abandoned)

        review_and_start(self, run, confirm_transfer)

    def cancel(self, event=None, *, run_id: str | None = None) -> None:
        if run_id is None:
            if self.launch and self.launch.parallel_cancel:
                self.launch.parallel_cancel.set()
            self.service.cancel.set()
        else:
            self.service.cancel_run_id = run_id
        self.view.status.set_text(
            self._(
                "Cancellation requested; waiting for the owned process to exit. Completed changes cannot be undone."
            )
        )
        self.next_poll = 0
        self.enable()

    def cancel_target(self) -> TransferRun | TransferLaunch | None:
        """A profile menu must never cancel an unrelated parallel job."""
        if self.launch and (
            not self.launch.parallel_cancel
            or self.view.selected() == self.launch.profile
        ):
            return self.launch
        if len(self.active_runs) > 1 or self.launch:
            selected = self.view.selected()
            return next(
                (
                    r
                    for r in self.active_runs.values()
                    if selected and r.profile.profile_id == selected.profile_id
                ),
                None,
            )
        return self.current if self.current and self.current.state.active else None

    def confirm_cancel(
        self, target: TransferRun | TransferLaunch | None, event=None
    ) -> None:
        """Only cancel the displayed operation, even if it starts or ends meanwhile."""
        if target is None or self.owner.closing:
            return
        name = self._("Temporary transfer") if target.temporary else target.profile.name
        if (
            not confirmation(
                self.owner.frame,
                self._("Cancel transfer"),
                self._(
                    "Do you really want to cancel “%(name)s”? Changes already made to files cannot be undone."
                )
                % {"name": name},
                yes_no=(self._("Yes"), self._("No")),
            )
            or self.owner.closing
        ):
            return
        if target is self.launch:
            if self.launch.parallel_cancel:
                self.launch.parallel_cancel.set()
            else:
                self.cancel()
        elif target.run_id and (
            target.run_id in self.active_runs
            or (
                self.current
                and self.current.run_id == target.run_id
                and self.current.state.active
            )
        ):
            self.cancel(run_id=target.run_id)

    def _track_progress(self, run: TransferRun | None) -> None:
        if run is not None and run.temporary and not run.preview:
            self.progress.set_run(run)

    def progress_details(self, event: wx.CommandEvent) -> None:
        if (run := self.progress.run) is not None and not run.preview:
            self.history.show(run)

    def cancel_progress(self, event: wx.CommandEvent) -> None:
        run = self.progress.run
        if run is None or not self.progress.cancel.IsEnabled():
            return
        self.confirm_cancel(self.launch if run.preview else run)

    def details(self, event=None) -> None:
        self.history.profile_details()

    def context(self, event) -> None:
        self.menu_request += 1
        table = event.GetEventObject()
        position = event.GetPosition()
        if position != wx.DefaultPosition:
            row = table.HitTest(table.ScreenToClient(position))[0]
            if row < 0 or not table.IsSelected(row):
                for previous in selected_rows(table):
                    table.Select(previous, False)
                if row >= 0:
                    table.Select(row)
            if row >= 0:
                table.Focus(row)
        table.SetFocus()
        profile = self.view.selected()
        if (
            table == self.view.table
            and profile
            and self.service.active()
            and self.availability()["run_now"]
        ):
            request = self.menu_request

            def checked(allowed: bool) -> None:
                if (
                    request == self.menu_request
                    and not self.owner.closing
                    and table.HasFocus()
                    and self.view.selected() == profile
                ):
                    self._popup(table, direct_allowed=allowed)

            self.owner.submit(
                lambda: self.service.can_run_now(profile),
                checked,
                "transfer",
                background=not self.owner.busy,
                failed=self.failed,
            )
            return
        self._popup(table, direct_allowed=not self.service.active())

    def _popup(self, table: wx.ListCtrl, *, direct_allowed: bool) -> None:
        menu = wx.Menu()
        try:
            if table == self.history_view.table:
                self.history.context(menu)
                return
            availability = self.availability()
            availability["run_now"] &= direct_allowed
            selected = self.view.selected()
            multiple = table.GetSelectedItemCount() > 1
            current = self.cancel_target()
            for key, caption in self.captions.items():
                # A single run remains cancellable without a selected profile.
                without_selection = (
                    key == "create"
                    or (multiple and key in {"enqueue", "start", "run_now"})
                    or (key == "cancel" and availability[key])
                )
                if selected is None and not without_selection:
                    continue
                if key == "resync" and (
                    selected is None or selected.kind != TransferKind.BISYNC
                ):
                    continue
                if key == "create" and menu.GetMenuItemCount():
                    menu.AppendSeparator()
                item = menu.Append(wx.ID_ANY, caption)
                item.Enable(availability[key])
                handler = self.handlers[key]
                if key == "cancel":
                    handler = partial(handler, current)
                menu.Bind(wx.EVT_MENU, handler, id=item.GetId())
            self.recovery.append_context_action(menu)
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

    def _edit_shortcut(self, event: wx.CommandEvent) -> None:
        if self.availability()["edit"]:
            self.edit()

    def _preview_shortcut(self, event: wx.CommandEvent) -> None:
        if self.availability()["start"]:
            self.start()

    def key(self, event) -> None:
        if event.GetKeyCode() == wx.WXK_DELETE and self.availability()["delete"]:
            self.delete()
        else:
            event.Skip()
