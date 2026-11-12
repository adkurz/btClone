"""Mount menus, keyboard parity and explicit shutdown consent on the GUI thread."""

import time
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Literal

import wx

from btclone.application.mounts import MountService
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountObservation, MountProfile, MountState
from btclone.domain.remotes import Remote
from btclone.infrastructure import mount_targets
from btclone.infrastructure.mount_activity import MountActivity, MountActivityResult
from btclone.ui import vfs_diagnostics
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.messages import issue_text
from btclone.ui.mount_actions import MountActions
from btclone.ui.mount_form import MountForm
from btclone.ui.mount_notifications import MountNotifications
from btclone.ui.mounts_panel import (
    detail_text,
    help_text,
    recovery_text,
    state_text,
    write_text,
)

if TYPE_CHECKING:
    from btclone.ui.controller import Controller

type MountRows = tuple[tuple[MountProfile, ...], tuple[MountObservation, ...]]


class MountController:
    def __init__(self, owner: Controller, service: MountService) -> None:
        self.owner, self.service, self.view, self._ = (
            owner,
            service,
            owner.frame.mounts,
            owner._,
        )
        self.loaded = False
        self.next_poll = 0.0
        self.starting = False
        self.stop_cancel: Event | None = None
        self.activity = MountActivity(owner.operation_activity)
        self.notifications = MountNotifications(owner)
        self.handlers = {
            "create": self.create,
            "edit": self.edit,
            "delete": self.delete,
            "start": self.start,
            "stop": self.stop,
            "remount": self.remount,
            "refresh": self.refresh,
            "vfs": lambda event: vfs_diagnostics.show(self, event),
            "forget": lambda event: vfs_diagnostics.forget(self, event),
            "open": self.open,
            "details": self.details,
            "resolve": MountActions(self).show,
            "force": self.force,
            "cancel": lambda event: service.cancel.set(),
            "cancel_stop": self.cancel_unmount,
            "automatic": self.automatic,
            "disable": self.disable,
        }
        for key, handler in self.handlers.items():
            owner.frame.Bind(
                wx.EVT_MENU, handler, id=owner.frame.actions["mount_" + key]
            )
        self.view.table.Bind(wx.EVT_LIST_ITEM_SELECTED, self.selection_changed)
        self.view.table.Bind(wx.EVT_LIST_ITEM_DESELECTED, self.selection_changed)
        self.view.table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.details)
        self.view.table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        self.view.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.enable()

    def selection_changed(self, event: wx.ListEvent) -> None:
        self.enable()
        self.view.render_attention()

    def enable(self) -> None:
        frame = self.owner.frame
        profile = self.view.selected()
        problem = self.has_problem(profile)
        identity = frame.actions["mount_resolve"]
        item = frame.mount_menu.FindItemById(identity)
        if problem and item is None:
            frame.mount_menu.Insert(
                list(frame.mount_captions).index("resolve"),
                frame.mount_problem_item,
            )
        elif not problem and item is not None:
            frame.mount_menu.Remove(identity)
        for key, enabled in self.availability(profile).items():
            if key == "resolve" and not problem:
                continue
            self.owner.frame.GetMenuBar().Enable(
                self.owner.frame.actions["mount_" + key], enabled
            )

    def has_problem(self, profile: MountProfile | None) -> bool:
        """Use the same measured issue evidence as the selected-row warning."""
        observation = (
            self.view.observations.get(profile.profile_id) if profile else None
        )
        return bool(observation and observation.issue != Issue.NONE)

    def availability(self, profile: MountProfile | None) -> dict[str, bool]:
        """One permission snapshot for native main, context and tray menus."""
        observation = (
            self.view.observations.get(profile.profile_id) if profile else None
        )
        active = bool(observation and observation.pid)
        available = self.loaded and not self.owner.busy and not self.owner.closing
        ready = bool(self.owner.remotes and self.owner.remotes.ready)
        recovery = bool(
            observation
            and (observation.retained or observation.issue == Issue.MOUNT_RECOVERY)
        )
        removing = bool(observation and observation.issue == Issue.MOUNT_CACHE_REMOVAL)
        # These actions add only a saved-preference/issue requirement. Process,
        # source and busy guards still apply uniformly before this final filter.
        requirements = {
            "automatic": bool(
                profile
                and (
                    not profile.automatic_recovery
                    or (active and not observation.automatic)
                )
            ),
            "disable": bool(profile and profile.automatic_recovery),
            "resolve": self.has_problem(profile),
        }
        result: dict[str, bool] = {}
        for key in self.handlers:
            enabled = available and (ready if key == "create" else bool(profile))
            if key == "edit" and self.owner.busy and self.owner.background:
                # submit() queues the editor read behind status work. Saving still
                # checks this profile's process and retained launch on the worker.
                enabled = self.loaded and not self.owner.closing and bool(profile)
            if key in {"start", "edit", "delete"}:
                enabled = enabled and not active
                if recovery and key != "start":
                    enabled = False
            if key in {"start", "remount"}:
                enabled = (
                    enabled
                    and (ready or (key == "start" and recovery))
                    and self.owner.winfsp_ready
                    and bool(
                        profile
                        and self.owner.remotes
                        and profile.config_id == self.owner.remotes.config_id
                    )
                )
            if key in {"stop", "remount", "force", "refresh", "open", "vfs", "forget"}:
                enabled = enabled and active
            if key in {"open", "refresh"}:
                enabled = enabled and bool(observation and observation.ready)
            if key == "refresh":
                enabled = enabled and bool(observation and observation.rc)
            if key in {"vfs", "forget"}:
                enabled = enabled and bool(observation and observation.rc)
            if key == "forget":
                enabled = enabled and bool(
                    observation and observation.ready and observation.writes.clear
                )
            if key == "cancel":
                enabled = self.owner.busy and self.starting
            if key == "cancel_stop":
                enabled = (
                    self.owner.busy
                    and self.stop_cancel is not None
                    and not self.stop_cancel.is_set()
                )
            if key in {"start", "automatic", "disable"} and removing:
                enabled = False
            enabled = enabled and requirements.get(key, True)
            result[key] = enabled
        return result

    def tray_action(self, identity: str, action: str) -> None:
        """Recheck the popup's profile and dispatch without activating the frame."""
        profile = self._profile(identity)
        if profile is None or not self.availability(profile).get(action, False):
            return
        if action == "start":
            self.start(profile=profile)
        elif action == "details":
            self.details(profile=profile)
        elif action in {"stop", "remount"}:
            self.stop(profile=profile, remount=action == "remount")

    def _profile(self, identity: str) -> MountProfile | None:
        return next((p for p in self.view.rows if p.profile_id == identity), None)

    def _dialog_parent(self) -> wx.Window | None:
        frame = self.owner.frame
        return frame if frame.IsShown() and not frame.IsIconized() else None

    def poll(self) -> None:
        if self.owner.busy or self.owner.closing or time.monotonic() < self.next_poll:
            return
        if (
            not self.loaded
            or self.service.active()
            or self.service.supervisor.pending()
            or self.activity.pending
        ):
            self.next_poll = time.monotonic() + 2
            self.owner.submit(
                self.observe,
                self.observed,
                "mount",
                background=True,
                failed=self.notifications.inspection_failed,
            )

    def observe(self) -> tuple[MountRows, MountActivityResult]:
        """Queue sanitized transitions; a blocked log write cannot delay observations."""
        rows = (self.service.profiles(), self.service.supervisor.inspect_all())
        return rows, self.activity.observe(rows[1])

    def observed(self, result: tuple[MountRows, MountActivityResult]) -> None:
        rows, activity = result
        self.owner.events.extend(activity.events)
        self.render(rows)
        self.notifications.observe(*rows)

    def render(self, result: MountRows) -> None:
        profiles, observations = result
        names = {r.remote_id: r.name for r in self.owner.frame.remotes.rows}
        self.view.render(profiles, observations, names)
        self.loaded = True
        self.enable()

    def render_current(self) -> None:
        """Refresh UUID-derived names after configuration delivery, without I/O."""
        if self.loaded:
            self.render((self.view.rows, tuple(self.view.observations.values())))
        else:
            self.enable()

    def reload(self, event: wx.Event | None = None, *, select: str = "") -> None:
        def loaded(result: MountRows) -> None:
            self.render(result)
            self.notifications.observe(*result)
            if select:
                self.owner.frame.notebook.SetSelection(
                    self.owner.frame.notebook.FindPage(self.view)
                )
                for index, profile in enumerate(self.view.rows):
                    if profile.profile_id == select:
                        self.view.table.Select(index)
                        self.view.table.Focus(index)
                self.view.table.SetFocus()
                self.enable()

        self.owner.submit(
            lambda: (self.service.profiles(), self.service.supervisor.inspect_all()),
            loaded,
            "mount",
            failed=self.notifications.inspection_failed,
        )

    def form(self, profile: MountProfile | None = None) -> None:
        previous_focus = wx.Window.FindFocus()

        def load() -> tuple[tuple[Remote, ...], bool | None]:
            remotes = self.service.remotes.list()
            if profile is not None or not remotes:
                return remotes, False
            try:
                return remotes, mount_targets.folder_mounts_blocked()
            except OperationError:
                return remotes, None

        def ready(remotes: tuple[Remote, ...], folder_blocked: bool | None) -> None:
            if not remotes and profile is None:
                show_details(
                    self.owner.frame,
                    self._("Add mount"),
                    self._(
                        "The active configuration has no remotes. Set up a remote on the Remotes tab before adding a mount."
                    ),
                )
                return
            dialog = MountForm(
                self.owner.frame,
                self.owner.frame.translation,
                remotes,
                profile,
                self.owner.frame.remotes.selected(),
                default_parent=self.owner.service.settings.default_mount_parent,
                folder_blocked=folder_blocked,
            )
            try:
                if dialog.ShowModal() == wx.ID_OK and dialog.result:
                    result = dialog.result
                    self.owner.submit(
                        lambda: self.service.save(result),
                        lambda value: self.reload(select=result.profile_id),
                        "mount",
                    )
            finally:
                dialog.Destroy()
                if previous_focus and not previous_focus.IsBeingDeleted():
                    previous_focus.SetFocus()

        self.owner.submit(
            load,
            lambda result: wx.CallAfter(ready, *result),
            "mount",
        )

    def create(self, event: wx.Event | None = None) -> None:
        self.form()

    def edit(self, event: wx.Event | None = None) -> None:
        if profile := self.view.selected():
            self.form(profile)

    def delete(self, event: wx.Event | None = None) -> None:
        if (profile := self.view.selected()) and confirmation(
            self.owner.frame,
            self._("Remove mount profile"),
            self._(
                "Remove this profile? Cloud data and retained VFS caches are preserved."
            ),
        ):
            self.owner.submit(
                lambda: self.service.store.delete(profile.profile_id),
                lambda value: self.reload(),
                "mount",
            )

    def start(
        self, event: wx.Event | None = None, *, profile: MountProfile | None = None
    ) -> None:
        if profile := profile or self.view.selected():
            observation = self.view.observations.get(profile.profile_id)
            if observation and (
                observation.retained or observation.issue == Issue.MOUNT_RECOVERY
            ):
                self.resume(profile)
                return
            self.launch(profile)

    def retry_live(self, profile: MountProfile | None) -> None:
        """Reset health checks without granting authority to launch or replay writes."""
        if profile is None or not self.availability(profile)["resolve"]:
            return
        observation = self.view.observations.get(profile.profile_id)
        if observation and observation.pid:
            self.owner.submit(
                lambda: self.service.supervisor.retry(
                    profile.profile_id, live_only=True
                ),
                self.completed,
                "mount",
            )

    def automatic(self, event: wx.Event | None = None) -> None:
        if (profile := self.view.selected()) and confirmation(
            self.owner.frame,
            self._("Enable automatic recovery"),
            self._(
                "Save automatic recovery for this profile? It applies to the running mount and future regular mounts or confirmed resumes, with up to five attempts and increasing delays per run. Retained cached writes may overwrite newer cloud changes; interrupted writes may be incomplete. Changed configuration, write errors, low disk space or an uncertain target require review. After an application restart, interrupted mounts still require explicit resume. Enabling this setting never starts a stopped mount. This resets the running mount's retry budget."
            ),
        ):

            def work() -> MountObservation:
                self.service.supervisor.enable(profile.profile_id)
                return self.service.supervisor.inspect(profile.profile_id)

            self.owner.submit(
                work,
                lambda result: self.recovery_changed(result, enabled=True),
                "mount",
                failed=self.operation_failed,
            )

    def disable(self, event: wx.Event | None = None) -> None:
        if profile := self.view.selected():

            def work() -> MountObservation:
                self.service.supervisor.disable(profile.profile_id)
                return self.service.supervisor.inspect(profile.profile_id)

            self.owner.submit(
                work,
                lambda result: self.recovery_changed(result, enabled=False),
                "mount",
                failed=self.operation_failed,
            )

    def recovery_changed(self, observation: MountObservation, *, enabled: bool) -> None:
        """Report durable preference and effective authority as separate facts."""
        message = (
            self._("Automatic recovery is saved as enabled for this profile.")
            if enabled
            else self._("Automatic recovery is saved as disabled for this profile.")
        )
        self.view.status.set_text(message + "\n" + recovery_text(observation, self._))
        self.reload()

    def resume(self, profile: MountProfile) -> None:
        """Review a fresh same-source configuration before explicit cache replay."""

        def reviewed(view: ConfigView) -> None:
            if self.owner.closing:
                return
            if self.owner.configuration:
                self.owner.configuration.render(view)
            remote = next(
                (r for r in view.remote_rows or () if r.remote_id == profile.remote_id),
                None,
            )
            if view.state != ConfigState.READY or view.binding is None:
                self.notifications.problem(Issue.CONFIG_CONFLICT, profile.name)
                self.owner.error(Issue.CONFIG_CONFLICT)
                return
            if view.binding.config_id != profile.config_id or remote is None:
                self.notifications.problem(Issue.REMOTE_STALE, profile.name)
                self.owner.error(Issue.REMOTE_STALE)
                return
            if confirmation(
                self._dialog_parent(),
                self._("Resume interrupted mount"),
                self._(
                    "Resume profile %(profile)s using remote %(remote)s in %(path)s? Close all applications using the previous mount. Review that this is still the intended remote and cloud location. Retained cached writes may be uploaded again and overwrite cloud changes; interrupted writes may be incomplete. The original target and cache must be free. No cache or launch record is discarded."
                )
                % {
                    "profile": profile.name,
                    "remote": remote.name,
                    "path": view.binding.path,
                },
            ):
                self.launch(profile, recover=True)

        self.owner.submit(
            self.service.configurations.reload,
            lambda view: wx.CallAfter(reviewed, view),
            "configuration",
            failed=lambda issue: self.notifications.problem(issue, profile.name),
        )

    def launch(self, profile: MountProfile, *, recover: bool = False) -> None:
        self.starting = True
        self.service.cancel.clear()
        self.view.status.set_text(
            self._(
                "Starting mount; waiting for filesystem evidence. Cancel start retains any live process for safe stopping."
            )
        )
        self.owner.submit(
            lambda: self.service.supervisor.retry(
                profile.profile_id, reset_cancel=False, recover=recover
            ),
            self.completed,
            "mount",
            failed=lambda issue: self.start_failed(issue, profile=profile),
        )

    def start_failed(
        self, issue: Issue, *, profile: MountProfile | None = None
    ) -> None:
        """Release start-only actions and force an idle worker readback after errors."""
        self.starting = False
        self._reconcile_after_failure(issue)
        if profile is not None:
            self.notifications.problem(issue, profile.name)

    def operation_failed(self, issue: Issue) -> None:
        self._reconcile_after_failure(issue)
        self.notifications.problem(issue)

    def _reconcile_after_failure(self, issue: Issue) -> None:
        """Reconcile retained launches and partially saved settings after failure."""
        # A failed launch can retain recovery data without any active process.
        # A preference can also be saved before a subsequent policy write fails.
        # Invalidate the list so idle polling observes the actual durable state.
        self.loaded = False
        self.next_poll = 0.0
        self.view.status.set_text(issue_text(issue, self._))
        self.enable()

    def _notify(self, observation: MountObservation) -> None:
        if profile := self._profile(observation.profile_id):
            self.notifications.report(observation, profile.name)

    def completed(self, observation: MountObservation, *, refresh: bool = True) -> None:
        self.starting = False
        self._notify(observation)
        self.view.status.set_text(
            self._("Last mount operation at %(time)s: %(state)s\n%(writes)s")
            % {
                "time": observation.checked_at or self._("Unknown"),
                "state": state_text(observation.state, self._),
                "writes": write_text(observation, self._),
            }
            + "\n"
            + recovery_text(observation, self._)
        )
        if refresh:
            self.reload()
        else:
            self.view.observations[observation.profile_id] = observation
            self.render_current()

    def stop(
        self,
        event: wx.Event | None = None,
        *,
        remount: bool = False,
        profile: MountProfile | None = None,
    ) -> None:
        from_tray = profile is not None
        profile = profile or self.view.selected()
        if not profile or not confirmation(
            self._dialog_parent(),
            self._("Unmount safely"),
            self._(
                "Save your changes and close all files and programs using this mount.\n\nUnmount now? If changes have not finished uploading or their status is unclear, the mount stays active."
            ),
        ):
            return

        def complete(result: MountObservation) -> None:
            if (
                remount
                and result.state == MountState.STOPPED
                and result.issue == Issue.NONE
            ):
                self._notify(result)
                self.launch(profile)
            elif result.pid and result.state == MountState.BLOCKED:
                self.completed(result, refresh=False)
                wx.CallAfter(
                    self.force,
                    profile_id=profile.profile_id,
                    blocked=result.issue,
                    from_tray=from_tray,
                )
            else:
                self.completed(result)

        self._submit_unmount(
            lambda cancel: self.service.stop(
                profile.profile_id, writers_closed=True, cancel=cancel
            ),
            complete,
        )

    def _submit_unmount[T](
        self, work: Callable[[Event], T], complete: Callable[[T], None]
    ) -> None:
        """Keep cancellation scoped to one accepted unmount request or batch."""
        if (
            self.stop_cancel is not None
            or self.owner.closing
            or (self.owner.busy and not self.owner.background)
        ):
            return
        cancel = self.stop_cancel = Event()
        self.view.status.set_text(
            self._(
                "Checking cached files for safe unmount. To cancel, choose Mount > Cancel unmount."
            )
        )

        def run() -> T | Literal[Issue.CANCELLED]:
            try:
                return work(cancel)
            except OperationError as exc:
                if exc.issue == Issue.CANCELLED:
                    return Issue.CANCELLED
                raise

        def finished(result: T | Literal[Issue.CANCELLED]) -> None:
            self.stop_cancel = None
            if result is Issue.CANCELLED:
                self.loaded = False
                self.next_poll = 0.0
                self.view.status.set_text(
                    self._("Unmount cancelled. Review the current mount states.")
                )
                self.enable()
            else:
                complete(result)

        def failed(issue: Issue) -> None:
            self.stop_cancel = None
            self.operation_failed(issue)

        self.owner.submit(run, finished, "mount", failed=failed)

    def cancel_unmount(
        self, event: wx.Event | None = None, *, expected: Event | None = None
    ) -> None:
        if self.stop_cancel is not None and (
            expected is None or self.stop_cancel is expected
        ):
            self.stop_cancel.set()
            self.enable()

    def remount(self, event: wx.Event | None = None) -> None:
        self.stop(remount=True)

    def force(
        self,
        event: wx.Event | None = None,
        *,
        profile_id: str = "",
        blocked: Issue = Issue.NONE,
        from_tray: bool = False,
    ) -> None:
        profile = self._profile(profile_id) if from_tray else self.view.selected()
        if (
            profile is None
            or (profile_id and profile.profile_id != profile_id)
            or not self.availability(profile)["force"]
        ):
            return
        warning = self._(
            'Force stop "%(profile)s"? Changes that have not been uploaded may be lost. Locally cached files are kept for recovery.'
        ) % {"profile": profile.name}
        if blocked != Issue.NONE:
            warning = (
                self._("Safe unmount could not complete.")
                + "\n"
                + issue_text(blocked, self._)
                + "\n\n"
                + warning
            )
        if confirmation(
            self._dialog_parent(),
            self._("Force stop — risk of data loss"),
            warning,
        ):
            self.owner.submit(
                lambda: self.service.stop(profile.profile_id, force=True),
                self.completed,
                "mount",
                failed=self.operation_failed,
            )

    def refresh(self, event: wx.Event | None = None) -> None:
        if profile := self.view.selected():
            self.owner.submit(
                lambda: self.service.refresh(profile.profile_id),
                self.completed,
                "mount",
                failed=self.notifications.problem,
            )

    def open(self, event: wx.Event | None = None) -> None:
        if profile := self.view.selected():
            # Recheck readiness on the worker before asking Windows to open it.
            def checked(result: MountObservation) -> None:
                if result.ready:
                    wx.LaunchDefaultApplication(
                        result.target + ("\\" if len(result.target) == 2 else "")
                    )
                else:
                    self.owner.error(Issue.MOUNT_START)

            self.owner.submit(
                lambda: self.service.inspect(profile.profile_id), checked, "mount"
            )

    def details(
        self, event: wx.Event | None = None, *, profile: MountProfile | None = None
    ) -> None:
        if profile := profile or self.view.selected():
            o = self.view.observations.get(
                profile.profile_id, MountObservation(profile.profile_id)
            )
            root = (
                Path(profile.cache_root)
                if profile.cache_root
                else self.service.store.path.parent / "mount-cache"
            )
            message = detail_text(
                profile, o, str(root / profile.config_id / profile.profile_id), self._
            )
            show_details(self._dialog_parent(), self._("Mount details"), message)

    def help(self) -> None:
        show_details(
            self.owner.frame,
            self._("Mount help"),
            help_text(self._),
        )

    def request_exit(self) -> bool:
        launching = self.service.launch_pending() or (
            self.owner.busy and (self.starting or self.service.supervisor.pending())
        )
        if not self.service.active() and not launching:
            return True
        if self.owner.busy or launching:
            if self.starting:
                self.service.cancel.set()
            self.owner.frame.SetStatusText(
                self._(
                    "Wait for the current mount operation before exiting. The application remains open."
                )
            )
            return False
        if not confirmation(
            self.owner.frame,
            self._("Stop mounts and exit"),
            self._(
                "Save your changes and close all files and programs using the mounts.\n\nStop all mounts and exit? If changes have not finished uploading or their status is unclear, btClone stays open."
            ),
        ):
            return False

        def work(cancel: Event) -> tuple[bool, tuple[MountObservation, ...]]:
            results = tuple(
                self.service.stop(identity, writers_closed=True, cancel=cancel)
                for identity in tuple(self.service.processes)
            )
            return not self.service.active(), results

        def complete(result: tuple[bool, tuple[MountObservation, ...]]) -> None:
            stopped, observations = result
            for observation in observations:
                self._notify(observation)
            if stopped:
                self.owner.desktop.exit()
            else:
                self.view.status.set_text(
                    self._(
                        "Exit blocked: review write-back and mount details. The application remains open."
                    )
                )
                self.reload()

        self._submit_unmount(work, complete)
        return False

    def key(self, event: wx.KeyEvent) -> None:
        if (
            event.GetKeyCode() == wx.WXK_DELETE
            and not self.owner.busy
            and self.owner.frame.GetMenuBar().IsEnabled(
                self.owner.frame.actions["mount_delete"]
            )
        ):
            self.delete()
        else:
            event.Skip()

    def context(self, event: wx.ContextMenuEvent) -> None:
        table = self.view.table
        if event.GetPosition() != wx.DefaultPosition:
            row, _flags = table.HitTest(table.ScreenToClient(event.GetPosition()))
            previous = table.GetFirstSelected()
            if previous >= 0:
                table.Select(previous, False)
            if row >= 0:
                table.Select(row)
                table.Focus(row)
        elif table.GetFirstSelected() >= 0:
            row = table.GetFocusedItem()
            if row >= 0:
                previous = table.GetFirstSelected()
                if previous >= 0:
                    table.Select(previous, False)
                table.Select(row)
        menu = wx.Menu()
        try:
            self.enable()
            captions = self.owner.frame.mount_captions
            for key in (
                "start",
                "stop",
                *(key for key in captions if key not in {"start", "stop"}),
            ):
                if self.view.selected() is None and key not in {
                    "create",
                    "cancel_stop",
                }:
                    continue
                caption = captions[key]
                identity = self.owner.frame.actions["mount_" + key]
                if key == "resolve" and not self.has_problem(self.view.selected()):
                    continue
                enabled = self.owner.frame.GetMenuBar().IsEnabled(identity)
                # Keep profile actions discoverable, but omit inapplicable runtime actions.
                if not enabled and key not in {
                    "create",
                    "edit",
                    "delete",
                    "details",
                    "resolve",
                }:
                    continue
                menu.Append(identity, caption)
                menu.Enable(identity, enabled)
                menu.Bind(wx.EVT_MENU, self.handlers[key], id=identity)
            table.PopupMenu(menu)
        finally:
            menu.Destroy()
            table.SetFocus()
