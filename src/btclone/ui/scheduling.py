"""Native schedule workflow and bounded idle dispatch through the existing worker."""

import time
from collections.abc import Generator
from contextlib import contextmanager
from threading import Lock
from typing import TYPE_CHECKING

import wx

from btclone.application.scheduling import Scheduler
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

    @contextmanager
    def dispatch(self, allowed: bool = True) -> Generator[bool]:
        """Reserve launch permission without holding a lock during worker I/O."""
        with self._dispatch_lock:
            dispatch = self._dispatching = allowed and not self.paused
        try:
            yield dispatch
        finally:
            with self._dispatch_lock:
                self._dispatching = False

    def poll(self) -> bool:
        parent, service = self.parent, self.service
        if (
            service is None
            or self.opened
            or self.paused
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

        def work() -> TransferRun | None:
            with self.dispatch() as allowed:
                return service.tick() if allowed else None

        parent.owner.submit(
            work,
            self.started,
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
            # Reopening a changed profile explicitly prepares a fresh disabled
            # draft; old authorization cannot silently follow an edited profile.
            if existing is not None and existing.profile != profile:
                from dataclasses import replace

                from btclone.domain.scheduling import ScheduleState

                existing = replace(
                    existing,
                    profile=profile,
                    state=ScheduleState.DISABLED,
                    automatic_run=False,
                    next_at="",
                    event_run="",
                )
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
            return existing, parent.service.profiles(), service.store.history()

        def show(result):
            schedule, profiles, history = result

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
                )
                if dialog.ShowModal() == wx.ID_OK:
                    parent.loaded = False
            finally:
                self.opened = False
                if dialog is not None:
                    dialog.Destroy()
                parent.view.table.SetFocus()

        parent.owner.submit(load, show, "transfer")
