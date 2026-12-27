"""Mount menus, keyboard parity and explicit shutdown consent on the GUI thread."""

import time
from collections.abc import Callable
from pathlib import Path
from threading import Event, Thread
from typing import TYPE_CHECKING, Literal

import wx

from btclone.application.mounts import MountService
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import (
    MountObservation,
    MountProfile,
    MountState,
    VfsDefaults,
)
from btclone.domain.remotes import Remote
from btclone.infrastructure import mount_targets
from btclone.infrastructure.mount_activity import MountActivity, MountActivityResult
from btclone.ui import vfs_diagnostics
from btclone.ui.config_dialog import confirmation
from btclone.ui.dialogs import show_details
from btclone.ui.mount_actions import MountActions
from btclone.ui.mount_form import MountForm
from btclone.ui.mount_guidance import (
    mount_diagnostic_fields,
    mount_failure_text,
    mount_issue_text,
)
from btclone.ui.mount_notifications import MountNotifications
from btclone.ui.mounts_panel import (
    detail_text,
    recovery_text,
    state_text,
    write_text,
)
from btclone.ui.profile_copies import copy_draft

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
        self._checking_status = Event()
        self._forcing: set[str] = set()
        self.activity = MountActivity(owner.operation_activity)
        self.notifications = MountNotifications(owner)
        actions = MountActions(self)
        self.captions = {
            "create": self._("&Add mount...\tCtrl+M"),
            "edit": self._("&Edit...\tCtrl+E"),
            "duplicate": self._("Du&plicate...\tCtrl+D"),
            "delete": self._("&Remove..."),
            "start": self._("&Mount"),
            "stop": self._("&Unmount..."),
            "remount": self._("Mount a&gain..."),
            "refresh": self._("Refresh root dire&ctory"),
            "vfs": self._("VFS &queue and capabilities..."),
            "forget": self._("Forget d&irectory metadata..."),
            "clear_cache": self._("De&lete cache..."),
            "open": self._("Open in E&xplorer"),
            "details": self._("Mount &details..."),
            "resolve": self._("Resolve pro&blem..."),
            "force": self._("&Force stop..."),
            "cancel": self._("Cancel &start"),
            "cancel_stop": self._("Ca&ncel unmount"),
            "automatic": self._("Enable automatic rec&overy..."),
            "disable": self._("Disable au&tomatic recovery"),
        }
        self.handlers = {
            "create": self.create,
            "edit": self.edit,
            "duplicate": self.duplicate,
            "delete": self.delete,
            "start": self.start,
            "stop": self.stop,
            "remount": self.remount,
            "refresh": self.refresh,
            "vfs": lambda event: vfs_diagnostics.show(self, event),
            "forget": lambda event: vfs_diagnostics.forget(self, event),
            "clear_cache": actions.clear_cache,
            "open": self.open,
            "details": self.details,
            "resolve": actions.show,
            "force": self.force,
            "cancel": lambda event: service.cancel.set(),
            "cancel_stop": self.cancel_unmount,
            "automatic": self.automatic,
            "disable": self.disable,
        }
        owner.frame.Bind(
            wx.EVT_MENU, self.create, id=owner.frame.actions["mount_create"]
        )
        self.view.table.Bind(wx.EVT_LIST_ITEM_SELECTED, self.selection_changed)
        self.view.table.Bind(wx.EVT_LIST_ITEM_DESELECTED, self.selection_changed)
        self.view.table.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.details)
        self.view.table.Bind(wx.EVT_CONTEXT_MENU, self.context)
        self._edit_id = wx.NewIdRef()
        self._duplicate_id = wx.NewIdRef()
        self.view.table.SetAcceleratorTable(
            wx.AcceleratorTable(
                [
                    (wx.ACCEL_CTRL, ord("E"), int(self._edit_id)),
                    (wx.ACCEL_CTRL, ord("D"), int(self._duplicate_id)),
                ]
            )
        )
        self.view.table.Bind(wx.EVT_MENU, self._edit_shortcut, id=int(self._edit_id))
        self.view.table.Bind(wx.EVT_MENU, self.duplicate, id=int(self._duplicate_id))
        self.view.Bind(wx.EVT_CHAR_HOOK, self.key)
        self.enable()

    def selection_changed(self, event: wx.ListEvent) -> None:
        self.enable()
        self.view.render_attention()

    def enable(self) -> None:
        frame = self.owner.frame
        frame.GetMenuBar().Enable(
            frame.actions["mount_create"], self.availability(None)["create"]
        )

    def _has_owned_process(self, profile: MountProfile | None) -> bool:
        return profile is not None and profile.profile_id in self.service.processes

    def status_check_pending(self, profile: MountProfile | None) -> bool:
        return self._checking_status.is_set() and self._has_owned_process(profile)

    def availability(self, profile: MountProfile | None) -> dict[str, bool]:
        """Compute the current permissions for mount actions."""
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
        can_read = profile is not None and not self.owner.closing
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
            "edit": not self.owner.frame.dialog_preparing("mount_edit"),
            "disable": bool(profile and profile.automatic_recovery),
            "clear_cache": not active
            and not (
                observation
                and observation.state in {MountState.STARTING, MountState.STOPPING}
            ),
        }
        result = {
            "create": (
                self.loaded
                and (not self.owner.busy or self.owner.background)
                and not self.owner.closing
                and ready
                and not self.owner.frame.dialog_preparing("mount_create")
            ),
            "details": can_read,
            "resolve": can_read
            and (
                bool(observation and observation.issue != Issue.NONE)
                or self.status_check_pending(profile)
            ),
            "force": self._has_owned_process(profile),
            "stop": can_read
            and (active or self._has_owned_process(profile))
            and (not self.owner.busy or self.owner.background),
        }
        result["duplicate"] = result["create"] and bool(
            profile
            and self.owner.remotes
            and profile.config_id == self.owner.remotes.config_id
        )
        for key in self.handlers:
            if key in result:
                continue
            enabled = available and bool(profile)
            if key == "edit" and self.owner.busy and self.owner.background:
                # The editor read queues behind status work. Saving still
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
            if key in {"remount", "refresh", "open", "vfs", "forget"}:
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
                enabled = (
                    self.owner.busy
                    and self.starting
                    and not self.service.cancel.is_set()
                )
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
        elif action == "force":
            self.force(profile_id=profile.profile_id, from_tray=True)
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
        rows = self._read_status()
        return rows, self.activity.observe(rows[1])

    def _read_status(self) -> MountRows:
        """Mark an active check even if the worker cannot yet publish a result."""
        self._checking_status.set()
        try:
            self.service.reload_after_session_stop()
            return self.service.profiles(), self.service.supervisor.inspect_all()
        finally:
            self._checking_status.clear()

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

    def render_login_profiles(self, profiles: tuple[MountProfile, ...]) -> None:
        """Expose the profiles before login mounts can block on their first check."""
        if self.starting and not self.owner.closing:
            self.render((profiles, tuple(self.view.observations.values())))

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
            self._read_status,
            loaded,
            "mount",
            failed=self.notifications.inspection_failed,
        )

    def form(
        self, profile: MountProfile | None = None, *, duplicate: bool = False
    ) -> None:
        previous_focus = wx.Window.FindFocus()
        creating = profile is None or duplicate

        def load() -> tuple[tuple[Remote, ...], bool | None, VfsDefaults | None]:
            remotes = self.service.remotes.list()
            defaults = self.service.defaults() if remotes or profile else None
            if not creating or not remotes:
                return remotes, False, defaults
            try:
                return remotes, mount_targets.folder_mounts_blocked(), defaults
            except OperationError:
                return remotes, None, defaults

        def ready(
            remotes: tuple[Remote, ...],
            folder_blocked: bool | None,
            defaults: VfsDefaults | None,
        ) -> None:
            if not remotes and creating:
                show_details(
                    self.owner.frame,
                    self._("Add mount"),
                    self._(
                        "The active configuration has no remotes. Set up a remote on the Remotes tab before adding a mount."
                    ),
                )
                return

            def submit(result: MountProfile) -> None:
                # Foreground work cannot queue behind another foreground action.
                if self.owner.closing or (
                    self.owner.busy and not self.owner.background
                ):
                    dialog.save_failed(Issue.MOUNT_BUSY)
                    if not self.owner.closing:
                        self.owner.error(Issue.MOUNT_BUSY)
                    return
                self.owner.submit(
                    lambda: self.service.save(result),
                    lambda _: dialog.saved(result),
                    "mount",
                    failed=dialog.save_failed,
                )

            dialog = MountForm(
                self.owner.frame,
                self.owner.frame.translation,
                remotes,
                profile,
                self.owner.frame.remotes.selected(),
                default_parent=self.owner.service.settings.default_mount_parent,
                picker=self.owner.directory_picker,
                folder_blocked=folder_blocked,
                vfs_defaults=defaults,
                copy_targets=tuple(p.target for p in self.view.rows)
                if duplicate
                else (),
                submit=submit,
            )
            try:
                if dialog.ShowModal() == wx.ID_OK and dialog.result:
                    self.reload(select=dialog.result.profile_id)
            finally:
                dialog.Destroy()
                if previous_focus and not previous_focus.IsBeingDeleted():
                    previous_focus.SetFocus()

        if creating:
            self.owner.prepare_dialog(
                "mount_create",
                load,
                lambda result: ready(*result),
                "mount",
            )
        else:
            self.owner.prepare_dialog(
                "mount_edit",
                load,
                lambda result: wx.CallAfter(ready, *result),
                "mount",
            )

    def create(self, event: wx.Event | None = None) -> None:
        if self.availability(None)["create"]:
            self.form()

    def edit(self, event: wx.Event | None = None) -> None:
        if profile := self.view.selected():
            self.form(profile)

    def duplicate(self, event: wx.Event | None = None) -> None:
        profile = self.view.selected()
        if profile and self.availability(profile)["duplicate"]:
            self.form(copy_draft(profile, self.view.rows, self._), duplicate=True)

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
            self.launch(profile)

    def retry_live(self, profile: MountProfile | None) -> None:
        """Reset health checks without granting authority to launch or replay writes."""
        if profile is None or not self.availability(profile)["resolve"]:
            return
        observation = self.view.observations.get(profile.profile_id)
        if observation and observation.pid and observation.issue != Issue.NONE:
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
                "Enable automatic recovery for this profile? btClone can retry an exited mount up to five times. Rclone uses the selected configuration and the existing cache each time."
            ),
        ):

            def work() -> MountObservation:
                self.service.supervisor.enable(profile.profile_id)
                return self.service.supervisor.inspect(profile.profile_id)

            self.owner.submit(
                work,
                lambda result: self.recovery_changed(result, enabled=True),
                "mount",
                failed=lambda issue: self.operation_failed(issue, profile.profile_id),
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
                failed=lambda issue: self.operation_failed(issue, profile.profile_id),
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

    def launch(self, profile: MountProfile) -> None:
        self.starting = True
        self.service.cancel.clear()
        self.view.status.set_text(
            self._(
                "Starting mount; waiting for filesystem evidence. Cancel start retains any live process for safe stopping."
            )
        )
        self.owner.submit(
            lambda: self.service.supervisor.retry(
                profile.profile_id, reset_cancel=False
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
            self.notifications.problem(
                issue, profile.name, profile_id=profile.profile_id
            )

    def operation_failed(self, issue: Issue, profile_id: str = "") -> None:
        self._reconcile_after_failure(issue)
        self.notifications.problem(issue, profile_id=profile_id)

    def _reconcile_after_failure(self, issue: Issue) -> None:
        """Reconcile retained launches and partially saved settings after failure."""
        # A failed launch can retain recovery data without any active process.
        # A preference can also be saved before a subsequent policy write fails.
        # Invalidate the list so idle polling observes the actual durable state.
        self.loaded = False
        self.next_poll = 0.0
        self.view.status.set_text(mount_issue_text(issue, self._))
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
                "state": state_text(observation, self._),
                "writes": write_text(observation, self._),
            }
            + "\n"
            + recovery_text(observation, self._)
            + (
                "\n" + mount_issue_text(observation.issue, self._)
                if observation.issue != Issue.NONE
                else ""
            )
            + (
                "\n" + failure
                if (failure := mount_failure_text(observation, self._))
                else ""
            )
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
        if (
            not profile
            or not self.availability(profile)["remount" if remount else "stop"]
        ):
            return
        observation = self.view.observations.get(profile.profile_id)
        status = "\n\n" + write_text(observation, self._) if observation else ""
        if not confirmation(
            self._dialog_parent(),
            self._("Unmount safely"),
            self._(
                "Save your changes and close all files and programs using this mount.\n\nRunning uploads keep the mount active. If writes are pending, failed or their status is unknown, btClone keeps the cache for rclone to use when you mount again. Unmount now?"
            )
            + status,
        ):
            return

        def complete(result: MountObservation) -> None:
            if remount and result.state == MountState.STOPPED:
                self._notify(result)
                self.launch(profile)
            elif result.pid and result.state == MountState.BLOCKED:
                self.completed(result, refresh=False)
                if result.issue != Issue.MOUNT_UPLOAD_ACTIVE:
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
            profile_id=profile.profile_id,
        )

    def _submit_unmount[T](
        self,
        work: Callable[[Event], T],
        complete: Callable[[T], None],
        *,
        profile_id: str = "",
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
                "Checking for running uploads. To cancel before the stop request, choose Cancel unmount in the mount list context menu."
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
            self.operation_failed(issue, profile_id)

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
        if profile is None or (profile_id and profile.profile_id != profile_id):
            return
        identity = profile.profile_id
        process = self.service.processes.get(identity)
        if process is None or identity in self._forcing:
            return
        warning = self._(
            'Force stop "%(profile)s"? Changes that have not been uploaded may be lost. Locally cached files are kept for recovery.'
        ) % {"profile": profile.name}
        if blocked != Issue.NONE:
            warning = (
                self._("Safe unmount could not complete.")
                + "\n"
                + mount_issue_text(blocked, self._)
                + "\n\n"
                + warning
            )
        if not confirmation(
            self._dialog_parent(),
            self._("Force stop — risk of data loss"),
            warning,
        ):
            return
        if (
            self.service.processes.get(identity) is not process
            or identity in self._forcing
        ):
            return
        self._forcing.add(identity)

        def finished(*, failed: bool) -> None:
            self._forcing.discard(identity)
            self.next_poll = 0.0
            if failed and not self.owner.closing:
                self.view.status.set_text(
                    self._(
                        "Could not terminate the owned mount process. Try Force stop again."
                    )
                )

        def terminate() -> None:
            try:
                process.request_force_stop()
            except Exception:
                wx.CallAfter(finished, failed=True)
            else:
                wx.CallAfter(finished, failed=False)

        try:
            Thread(target=terminate, name="mount-force-stop", daemon=True).start()
        except RuntimeError:
            finished(failed=True)

    def refresh(self, event: wx.Event | None = None) -> None:
        if profile := self.view.selected():
            self.owner.submit(
                lambda: self.service.refresh(profile.profile_id),
                self.completed,
                "mount",
                failed=lambda issue: self.notifications.problem(
                    issue, profile_id=profile.profile_id
                ),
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
                profile,
                o,
                str(root / profile.config_id / profile.profile_id),
                self._,
                self.view.language,
            )
            show_details(
                self._dialog_parent(),
                self._("Mount details"),
                message,
                technical_details=mount_diagnostic_fields(o, self._)
                if o.attention_issue != Issue.NONE or o.stage is not None
                else "",
                rclone_message=o.rclone_message,
                _=self._,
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
                "Save your changes and close all files and programs using the mounts.\n\nRunning uploads keep btClone open. Caches with pending, failed or unknown writes are kept for recovery. Stop all mounts and exit?"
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

    def _edit_shortcut(self, event: wx.CommandEvent) -> None:
        if self.availability(self.view.selected())["edit"]:
            self.edit()

    def key(self, event: wx.KeyEvent) -> None:
        if (
            event.GetKeyCode() == wx.WXK_DELETE
            and not self.owner.busy
            and self.availability(self.view.selected())["delete"]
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
            profile = self.view.selected()
            availability = self.availability(profile)
            observation = (
                self.view.observations.get(profile.profile_id) if profile else None
            )
            active = availability["force"] or bool(observation and observation.pid)
            mounted = bool(observation and observation.ready)
            toggle = "stop" if active else "start"
            recovery_paused = bool(
                observation and observation.pid and not observation.automatic
            )
            recovery_toggle = (
                "disable"
                if profile and profile.automatic_recovery and not recovery_paused
                else "automatic"
            )
            mounted_only = {"remount", "refresh", "vfs", "forget", "open", "force"}
            for key, caption in self.captions.items():
                if key in {"start", "stop"} and (profile is None or key != toggle):
                    continue
                if key in {"automatic", "disable"} and (
                    profile is None or key != recovery_toggle
                ):
                    continue
                if key in mounted_only and not mounted:
                    continue
                if key in {"cancel", "cancel_stop"} and not availability[key]:
                    continue
                item = menu.Append(wx.ID_ANY, caption)
                item.Enable(availability[key])
                menu.Bind(wx.EVT_MENU, self.handlers[key], id=item.GetId())
            table.PopupMenu(menu)
        finally:
            menu.Destroy()
            table.SetFocus()
