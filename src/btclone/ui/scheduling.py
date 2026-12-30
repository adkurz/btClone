"""Native schedule workflow and bounded idle dispatch through the existing worker."""

import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from threading import Lock
from typing import TYPE_CHECKING

import wx

from btclone.application.scheduling import Scheduler
from btclone.domain.configuration import ConfigState
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import Schedule
from btclone.domain.transfers import TransferRun
from btclone.ui.schedule_dialog import ScheduleDialog

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


class SchedulingController:
    def __init__(self, parent: TransferController, scheduler: Scheduler | None) -> None:
        self.parent, self.service = parent, scheduler
        self.next_poll = 0.0
        self.opened = False
        self.paused = False
        self._exit_paused = False
        self._dispatching = False
        self._dispatch_lock = Lock()

    def pause(self) -> bool:
        """Suspend new dispatch and report worker work already allowed to launch."""
        with self._dispatch_lock:
            self.paused = True
            return self._dispatching

    def resume(self) -> None:
        with self._dispatch_lock:
            self.paused = False

    @property
    def launch_paused(self) -> bool:
        return self.paused or self._exit_paused

    def pause_for_exit(self) -> bool:
        """Hold dispatch for application Exit and report any admitted launch."""
        with self._dispatch_lock:
            self._exit_paused = True
            return self._dispatching

    def resume_after_exit(self) -> None:
        with self._dispatch_lock:
            self._exit_paused = False

    def dispatching(self) -> bool:
        with self._dispatch_lock:
            return self._dispatching

    @contextmanager
    def dispatch(
        self, allowed: bool = True, *, reset_cancel: bool = False
    ) -> Generator[bool]:
        """Reserve launch permission without holding a lock during worker I/O."""
        with self._dispatch_lock:
            dispatch = allowed and not self.launch_paused
            if dispatch and reset_cancel:
                # Exit must either block dispatch or cancel work whose event
                # has already been reset for this launch.
                self.parent.service.cancel.clear()
            self._dispatching = dispatch
        try:
            yield dispatch
        finally:
            with self._dispatch_lock:
                self._dispatching = False

    def tick(
        self, event: TransferRun | None = None, *, allowed: bool = True
    ) -> TransferRun | None:
        """Run a scheduler tick with cancellation initialized at admission."""
        if self.service is None:
            return None
        with self.dispatch(allowed, reset_cancel=True) as dispatch:
            if dispatch or event is not None:
                return self.service.tick(
                    event=event, dispatch=dispatch, reset_cancel=False
                )
        return None

    def fill_slot(self) -> TransferRun | None:
        """Use the same guarded worker turn for a scheduled or manual admission."""
        with self.dispatch(reset_cancel=True) as admitted:
            if not admitted:
                return None
            if self.service:
                return self.service.tick(reset_cancel=False, include_manual=True)
            return self.parent.service.queue.dispatch()

    def poll(self) -> bool:
        parent, service = self.parent, self.service
        if (
            service is None
            or self.opened
            or self.launch_paused
            or parent.queue.pending
            or parent.owner.startup_discovery
            or not parent.loaded
            or parent.preparing
            or parent.preview_dialog
            or parent.service.active()
            or time.monotonic() < self.next_poll
            or any(
                isinstance(w, wx.Dialog) and w.IsModal()
                for w in wx.GetTopLevelWindows()
            )
        ):
            return False
        self.next_poll = time.monotonic() + 5

        allow_launch = not parent.queue.storage_error

        def work():
            run = self.tick(allowed=allow_launch)
            return run, parent.service.queue.snapshot

        def done(result):
            run, snapshot = result
            self.started(run)
            parent.queue.render(snapshot)
            parent.history.finish_batch(snapshot)

        parent.owner.submit(
            work,
            done,
            "transfer",
            background=True,
            failed=parent.failed,
        )
        return True

    def started(self, run: TransferRun | None) -> None:
        if run:
            self.parent.started(run)
            self.parent.loaded = False

    def open(self, event: wx.Event | None = None) -> None:
        parent, service = self.parent, self.service
        profile = parent.view.selected()
        if (
            service is None
            or profile is None
            or (parent.owner.busy and not parent.owner.background)
            or parent.owner.closing
        ):
            return

        def load():
            parent.service.idle()
            existing = next(
                (
                    s
                    for s in service.store.schedules()
                    if s.schedule_id == profile.profile_id
                ),
                None,
            )
            # Show the saved pause and its reason while preparing the current
            # profile for a new decision in the editor.
            if existing is not None and existing.profile != profile:
                existing = replace(existing, profile=profile)
            if existing is None:
                binding = parent.service.configurations.verified_active()
                if binding.config_id != profile.config_id:
                    raise OperationError(Issue.CONFIG_CONFLICT)
                existing = Schedule(
                    profile,
                    binding.source,
                    binding.path,
                    binding.cwd,
                    binding.location_context,
                )
            return (
                existing,
                parent.service.profiles(),
                service.store.history(existing.schedule_id),
            )

        def show(result):
            schedule, profiles, history = result
            # Use only the adopted selection shown in the main window. Save
            # verifies it again on the worker. Revocation needs no source I/O.
            configuration = parent.owner.configuration
            view = configuration.current if configuration else None
            activation = (
                schedule.activation_draft(view.binding)
                if view
                and view.state == ConfigState.READY
                and not view.is_preview
                and view.binding is not None
                else None
            )

            def save(value, dialog):
                parent.owner.submit(
                    lambda: service.save(value),
                    lambda _: dialog.EndModal(wx.ID_OK),
                    "transfer",
                    failed=dialog.failed,
                )

            # Native construction can dispatch events before IsModal is true.
            # Reserve this workflow before creating any widgets, so automatic
            # recovery cannot occupy the worker and discard the user's Save.
            self.opened = True
            dialog = None
            try:
                dialog = ScheduleDialog(
                    parent.owner.frame,
                    parent.view.translation,
                    schedule,
                    profiles,
                    history,
                    save,
                    activation,
                )
                if dialog.ShowModal() == wx.ID_OK:
                    parent.loaded = False
            finally:
                self.opened = False
                if dialog is not None:
                    dialog.Destroy()
                parent.view.table.SetFocus()

        parent.owner.submit(load, show, "transfer")
