"""Transfer queue commands and serialized dispatch on the application worker."""

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

import wx

from btclone.domain.models import Issue
from btclone.domain.transfer_queue import QueueEntry, QueueSnapshot, QueueState
from btclone.domain.transfers import TransferProfile, TransferRun
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
from btclone.ui.transfer_queue_panel import JobRow, job_id
from btclone.ui.transfer_text import profile_text

if TYPE_CHECKING:
    from btclone.ui.transfer_controller import TransferController


class QueueController:
    def __init__(self, parent: TransferController) -> None:
        self.parent, self.owner = parent, parent.owner
        self.view = view = self.owner.frame.transfer_queue
        self._ = _ = parent._
        self.pending = False
        self.storage_error = False
        self.reviewing: QueueEntry | None = None
        self.captions = {
            "details": _("Job details..."),
            "review": _("Review and queue..."),
            "hold": _("Put on hold"),
            "release": _("Release job"),
            "up": _("Move up\tAlt+Up"),
            "down": _("Move down\tAlt+Down"),
            "first": _("Move to top\tAlt+Home"),
            "last": _("Move to bottom\tAlt+End"),
            "remove": _("Remove from queue\tDel"),
            "cancel": _("Cancel transfer"),
        }
        view.table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        self._shortcuts = {
            "up": (wx.ACCEL_ALT, wx.WXK_UP, wx.NewIdRef()),
            "down": (wx.ACCEL_ALT, wx.WXK_DOWN, wx.NewIdRef()),
            "first": (wx.ACCEL_ALT, wx.WXK_HOME, wx.NewIdRef()),
            "last": (wx.ACCEL_ALT, wx.WXK_END, wx.NewIdRef()),
            "remove": (wx.ACCEL_NORMAL, wx.WXK_DELETE, wx.NewIdRef()),
        }
        view.table.SetAcceleratorTable(
            wx.AcceleratorTable(list(self._shortcuts.values()))
        )
        for action, (_, _, identity) in self._shortcuts.items():
            view.table.Bind(
                wx.EVT_MENU, lambda event, key=action: self.key(key), id=int(identity)
            )
        view.table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.details)
        for event in (wx.EVT_LIST_ITEM_SELECTED, wx.EVT_LIST_ITEM_DESELECTED):
            view.table.Bind(event, self.enable)
        view.pause.Bind(
            wx.EVT_BUTTON,
            lambda event: self.change("pause", enabled=not view.snapshot.paused),
        )
        view.pause_all.Bind(
            wx.EVT_BUTTON, lambda event: self.change("pause", enabled=True)
        )
        view.clear.Bind(wx.EVT_BUTTON, self.clear)
        view.details.Bind(wx.EVT_BUTTON, self.details)
        view.on_error.Bind(
            wx.EVT_CHECKBOX,
            lambda event: self.change("error", enabled=event.IsChecked()),
        )
        view.resume.Bind(
            wx.EVT_CHECKBOX,
            lambda event: self.change("resume", enabled=event.IsChecked()),
        )

    def available(self) -> bool:
        return (
            not self.pending
            and not self.owner.closing
            and (not self.owner.busy or self.owner.background)
            and not self.parent.scheduling.launch_paused
        )

    def enable(self, event=None) -> None:
        view = self.view
        ready = self.available()
        view.pause.Enable(ready)
        view.pause_all.Enable(ready)
        view.clear.Enable(
            ready and any(e.state != QueueState.RUNNING for e in view.snapshot.manual)
        )
        view.details.Enable(view.selected() is not None)
        view.on_error.Enable(ready)
        view.resume.Enable(ready)

    def render(self, snapshot: QueueSnapshot) -> None:
        self.view.Enable()
        if self.storage_error:
            # A failed durable claim cannot save its own pause. Require an
            # explicit Resume even if another edit succeeds in the meantime.
            snapshot = replace(snapshot, paused=True, restored=False)
        self.view.render(
            snapshot,
            self.parent.current,
            self.parent.view.size_unit,
            self.parent.active_runs,
        )
        self.enable()

    def submit(
        self,
        work: Callable[[], QueueSnapshot],
        *,
        added: bool = False,
        review: bool = False,
        resume: bool = False,
    ) -> None:
        self.pending = True
        self.enable()

        def done(snapshot: QueueSnapshot) -> None:
            if resume:
                self.storage_error = False
            if review:
                self.parent.preparing = False
            self.pending = False
            self.render(snapshot)
            self.parent.history.finish_batch(snapshot)
            self.parent.next_poll = 0
            self.parent.scheduling.next_poll = 0
            self.parent.enable()
            if added:
                self.owner.frame.SetStatusText(self._("Added to the transfer queue."))

        def failed(issue: Issue) -> None:
            if review:
                self.parent.preparing = False
            self.pending = False
            self.render(self.view.snapshot)
            self.parent.enable()

        self.owner.submit(work, done, "transfer", failed=failed)

    def matches(self, profiles: tuple[TransferProfile, ...]) -> bool:
        remotes = self.owner.remotes
        return bool(
            profiles
            and remotes
            and all(p.config_id == remotes.config_id for p in profiles)
        )

    def add_profile(self, event=None) -> None:
        profiles = self.parent.view.selection()
        if not profiles or not self.parent.availability()["enqueue"]:
            return
        if len(profiles) == 1:
            self.add(profiles[0])
            return
        binding = self.owner.configuration.current.binding
        if binding and confirmation(
            self.owner.frame,
            self._("Add to queue"),
            self._(
                "Add %(count)d selected profiles in list order? Each job starts automatically when its turn comes. Files and connection settings may change. Jobs can overwrite, move or delete files."
            )
            % {"count": len(profiles)},
        ):
            self.submit(
                lambda: self.parent.service.queue.add_profiles(profiles, binding),
                added=True,
            )

    def add(self, profile: TransferProfile, *, draft: bool = False) -> None:
        binding = self.owner.configuration.current.binding
        if not binding or (not draft and not self.confirm()):
            return
        self.submit(
            lambda: self.parent.service.queue.add(profile, binding, draft=draft),
            added=True,
        )

    def confirm(self) -> bool:
        return confirmation(
            self.owner.frame,
            self._("Add to queue"),
            self._(
                "Run this job automatically when it reaches the front of the queue? Files and connection settings may change before it starts. Depending on the operation, files can be overwritten, moved or deleted."
            ),
        )

    def approve(self, run: TransferRun) -> None:
        from btclone.ui.transfer_review import discard_review

        if (
            not self.available()
            or not self.confirm()
            or self.parent.service.cancel.is_set()
            or self.parent.scheduling.launch_paused
        ):
            discard_review(self.parent, run)
            return
        draft = self.reviewing
        self.submit(
            lambda: self.parent.service.queue.approve(run.run_id, draft),
            added=True,
            review=True,
        )

    def change(
        self, action: str, entry: QueueEntry | None = None, *, enabled: bool = False
    ) -> None:
        if self.available():
            self.submit(
                lambda: self.parent.service.queue.change(
                    action, entry, enabled=enabled
                ),
                resume=action == "pause" and not enabled,
            )

    def clear(self, event=None) -> None:
        if confirmation(
            self.owner.frame,
            self._("Clear queue"),
            self._(
                "Remove all pending manual jobs? Running transfers and scheduled jobs are unaffected."
            ),
        ):
            self.change("clear")

    def details(self, event=None, *, entry: JobRow | None = None) -> None:
        entry = entry or self.view.selected()
        if not entry:
            return
        if isinstance(entry, TransferRun):
            self.parent.history.show(self.parent.active_runs.get(entry.run_id, entry))
            return
        current = self.parent.active_runs.get(entry.entry_id, self.parent.current)
        if current and current.run_id == entry.entry_id:
            self.parent.history.show(current)
            return
        text = self.view.state_text(entry)
        if entry.trigger:
            text += "\n" + self.view.trigger_text(entry)
            text += "\n" + self._(
                "Disable the schedule in Transfer profiles to withdraw this automatic job."
            )
        if entry.issue != Issue.NONE:
            text += "\n" + issue_text(entry.issue, self._)
        if entry.state == QueueState.REVIEW:
            text += "\n" + self._(
                "Choose Review and queue from the context menu when no transfer is running."
            )
        names = {
            row.remote_id: row.name
            for row in self.owner.frame.remotes.rows
            if row.config_id == entry.profile.config_id
        }
        source, destination = entry.profile.source, entry.profile.destination
        if source.remote_id:
            text += "\n" + self._("Source remote: %(name)s") % {
                "name": names.get(source.remote_id, self._("Unavailable"))
            }
        if destination.remote_id:
            text += "\n" + self._("Destination remote: %(name)s") % {
                "name": names.get(destination.remote_id, self._("Unavailable"))
            }
        text += "\n\n" + profile_text(
            entry.profile, self._, self.parent.view.translation.language
        )
        show_details(self.owner.frame, self._("Job details"), text)

    def actions(self, entry: JobRow) -> list[str]:
        if isinstance(entry, TransferRun) or entry.state == QueueState.RUNNING:
            return ["details", "cancel"]
        actions = ["details"]
        command = {
            QueueState.WAITING: "hold",
            QueueState.HELD: "release",
            QueueState.BLOCKED: "release",
            QueueState.REVIEW: "review",
        }.get(entry.state)
        if command and not entry.trigger:
            actions.append(command)
        queue = self.view.snapshot
        index = queue.entries.index(entry)
        if index > len(queue.active_entries):
            actions.extend(("up", "first"))
        if index < len(queue.entries) - 1:
            actions.extend(("down", "last"))
        return actions if entry.trigger else [*actions, "remove"]

    def invoke(self, action: str, entry: JobRow) -> None:
        if action == "details":
            self.details(entry=entry)
        elif action == "cancel":
            self.parent.cancel(run_id=job_id(entry))
        elif isinstance(entry, TransferRun):
            return
        elif action == "review":
            self.review(entry)
        else:
            self.change(action, entry)

    def review(self, entry: QueueEntry) -> None:
        if entry not in self.view.snapshot.entries or not self.available():
            return
        self.reviewing = entry
        try:
            self.parent.start(draft=entry.profile)
        finally:
            self.reviewing = None

    def context(self, event) -> None:
        table = self.view.table
        if event.GetPosition() != wx.DefaultPosition:
            row = table.HitTest(table.ScreenToClient(event.GetPosition()))[0]
            if row < 0:
                return
            table.Select(row)
            table.Focus(row)
        entry = self.view.selected()
        if not entry:
            return
        table.SetFocus()
        menu = wx.Menu()
        try:
            for action in self.actions(entry):
                item = menu.Append(wx.ID_ANY, self.captions[action])
                enabled = self.available()
                if action == "review" and isinstance(entry, QueueEntry):
                    enabled = enabled and self.can_review(entry)
                item.Enable(action == "details" or enabled)
                menu.Bind(
                    wx.EVT_MENU,
                    lambda event, key=action: self.invoke(key, entry),
                    id=item.GetId(),
                )
            table.PopupMenu(menu)
        finally:
            menu.Destroy()

    def can_review(self, entry: QueueEntry) -> bool:
        return bool(
            not self.parent.service.active()
            and not self.parent.preparing
            and self.owner.remotes
            and self.owner.remotes.ready
            and self.owner.remotes.config_id == entry.profile.config_id
        )

    def key(self, action: str) -> None:
        entry = self.view.selected()
        if entry and action in self.actions(entry):
            self.invoke(action, entry)

    def poll(self) -> None:
        """Admit one waiting item between runs, respecting exit and modal guards."""
        parent = self.parent
        if (
            not self.view.snapshot.next_entry
            or self.view.snapshot.next_entry.trigger
            or self.storage_error
            or not self.available()
            or parent.preparing
            or parent.preview_dialog
            or self.owner.startup_discovery
            or any(
                isinstance(w, wx.Dialog) and w.IsModal()
                for w in wx.GetTopLevelWindows()
            )
        ):
            return

        def work():
            with parent.scheduling.dispatch(reset_cancel=True) as admitted:
                run = parent.service.queue.dispatch() if admitted else None
                return run, parent.service.queue.snapshot

        def started(result):
            run, snapshot = result
            if run:
                parent.started(run)
            self.render(snapshot)

        def failed(issue):
            parent.loaded = False
            parent.next_poll = 0
            parent.recovery.request(issue)
            self.owner.frame.SetStatusText(issue_text(issue, self._))
            if issue == Issue.STATE_STORAGE:
                self.storage_error = True
                self.owner.error(issue)

        self.owner.submit(work, started, "transfer", background=True, failed=failed)
