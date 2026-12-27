"""Real independent mounts; serialized worker operations and conservative stop."""

import threading
import time
from collections.abc import Generator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from btclone.application.configurations import ConfigBindingService
from btclone.application.mount_identity import (
    cache_paths,
)
from btclone.application.mount_supervision import MountSupervisor
from btclone.application.remotes import RemoteService
from btclone.domain.configuration import ConfigBinding, ConfigState, ConfigView
from btclone.domain.live_configuration import LiveConfiguration
from btclone.domain.models import Issue, OperationError, State
from btclone.domain.mount_recovery import rc_grace_deadline
from btclone.domain.mounts import (
    CacheMode,
    MountObservation,
    MountProfile,
    MountStage,
    MountState,
    VfsDefaults,
    WriteStatus,
)
from btclone.domain.rclone_diagnostics import RcloneFailure, RcloneResponseError
from btclone.domain.remotes import Remote, remote_name
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.mount_cache import cache_open_files, stopped_cache_is_clean
from btclone.infrastructure.mount_cache_removal import discard_profile_caches
from btclone.infrastructure.mount_defaults import read_defaults
from btclone.infrastructure.mount_process import (
    CoreStatsSample,
    MountProcess,
    vfs_cache_errors,
)
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.mount_targets import (
    ready,
    reserve,
    reserve_cache,
    reserve_profile,
    unelevated,
)
from btclone.infrastructure.mount_uploads import active_uploads, upload_retry
from btclone.infrastructure.paths import prepare_private_directory
from btclone.infrastructure.rclone_diagnostics import classify_rclone_failure

# Status observations share a worker with interactive operations.
_CACHE_OBSERVATION_BUDGET = 8192


class _VfsStatsError(RcloneResponseError):
    """A failed VFS stats request still permits an independent transfer sample."""


@dataclass(frozen=True, repr=False)
class _MountStart:
    """Validated launch inputs; secret-bearing definitions are never diagnostic text."""

    profile: MountProfile
    binding: ConfigBinding
    previous: tuple[str, str] | None
    remote: Remote


@dataclass(frozen=True)
class _StoppedCacheCheck:
    paths: tuple[str, str]
    deadline: float
    error_generation: int


class MountService:
    """Own at most eight processes and reuse retained caches on launch.

    Interactive stop requires confirmation that applications have closed files.
    Confirmed active uploads block graceful stop. Uncertain cached writes keep
    their launch record even after the process exits normally.
    """

    def __init__(self, configurations: ConfigBindingService) -> None:
        configurations.guards.require_idle_mount_owner()
        self.configurations = configurations
        self.remotes = RemoteService(configurations)
        self.store = MountStore(configurations.repository.directory)
        self.cancel = threading.Event()
        self.processes: dict[str, MountProcess] = {}
        self.reservations: dict[str, ExitStack] = {}
        self.observations: dict[str, MountObservation] = {}
        self.polling: dict[str, bool | None] = {}
        self._configuration_view: ConfigView | None = None
        self._session_reload_pending = False
        self._launches = 0
        self.supervisor = MountSupervisor(self)
        configurations.guards.mounts = self

    def defaults(self) -> VfsDefaults | None:
        """Read the selected rclone defaults without requiring an unlock secret."""
        selected = self.configurations.executable
        if selected is None or selected.state != State.READY:
            return None
        try:
            return read_defaults(selected, self.configurations.cancel)
        except OperationError as exc:
            if exc.issue == Issue.CANCELLED:
                raise
            # The editor can still show saved settings and indicate inheritance.
            return None

    def remote_referenced(self, config: str, remote: str) -> bool:
        """Report saved profile references independently of process state."""
        return any(
            p.config_id == config and p.remote_id == remote
            for p in self.store.profiles()
        )

    def remote_recovering(self, config: str, remote: str) -> bool:
        """Report whether a saved profile for this remote has a retained run."""
        return any(
            p.config_id == config
            and p.remote_id == remote
            and p.profile_id in self.store.uncertain()
            for p in self.store.profiles()
        )

    def active(self) -> bool:
        # Thread-safe dictionary access is not used to publish widget state.
        return bool(self.processes)

    def running(self) -> bool:
        """Worker-only process evidence; retained/dead mounts need no warning."""
        return any(process.alive() for process in self.processes.values())

    def launch_pending(self) -> bool:
        """GUI Exit must also wait for preflight and maintenance restart work."""
        return self._launches > 0

    @contextmanager
    def launch_scope(self) -> Generator[None]:
        """Worker-owned nesting; GUI reads only, including before a PID exists.

        Keep actual-process quiescence separate: a maintenance operation must be
        able to change protection after its own verified stops while holding this
        Exit guard until all optional restarts finish or fail.
        """
        self._launches += 1
        try:
            yield
        finally:
            self._launches -= 1

    def take_configuration_view(self) -> ConfigView | None:
        """Consume the last stop's public view on the serialized worker.

        Deliver this with that operation's result, including failures. A reload
        can advance the durable revision or revoke readiness; neither may leave
        old remote rows actionable in the GUI. No configuration values are kept.
        """
        view, self._configuration_view = self._configuration_view, None
        return view

    def publish_configuration(self, view: ConfigView) -> None:
        """Queue an exact worker result for configuration-before-operation delivery."""
        self._configuration_view = view

    def reload_after_session_stop(self) -> None:
        """Read back the final configuration once Windows returns to the session."""
        if self._session_reload_pending:
            self._reload_stopped_configuration()

    def _reload_stopped_configuration(self) -> None:
        self._session_reload_pending = False
        # Revoke stale readiness if even the configuration read itself fails.
        self.publish_configuration(ConfigView(None, ConfigState.UNAVAILABLE))
        self.publish_configuration(self.configurations.reload())

    def failed_operation(self, identity: str, issue: Issue) -> MountObservation:
        """Keep an actionable, sanitized failure after a compound operation."""
        previous = self.observations.get(identity)
        if previous is not None and previous.stage in {
            MountStage.PREPARE,
            MountStage.START,
            MountStage.CACHE,
            MountStage.READINESS,
        }:
            result = replace(previous, state=MountState.NEEDS_ACTION, issue=issue)
            self.observations[identity] = result
            return result
        return self._update(
            identity, MountState.NEEDS_ACTION, issue, stage=MountStage.PREPARE
        )

    def profiles(self) -> tuple[MountProfile, ...]:
        return self.store.profiles()

    def save(self, profile: MountProfile) -> None:
        binding, _, remotes = self.remotes.snapshot()
        if binding.config_id != profile.config_id or not any(
            r.remote_id == profile.remote_id for r in remotes
        ):
            raise OperationError(Issue.REMOTE_STALE)
        if profile.profile_id in self.processes:
            raise OperationError(Issue.MOUNT_BUSY)
        self.store.save(profile)

    def profile(self, identity: str) -> MountProfile:
        """Read one validated durable profile on the serialized worker."""
        result = next((p for p in self.profiles() if p.profile_id == identity), None)
        if result is None:
            raise OperationError(Issue.MOUNT_INPUT)
        return result

    def force_remove(self, identity: str) -> None:
        """Discard an inactive retained run, including its owned cache files."""
        if identity in self.processes:
            raise OperationError(Issue.MOUNT_BUSY)
        with reserve_profile(identity):
            previous = self.store.previous(identity)
            if previous is None:
                raise OperationError(Issue.MOUNT_RECOVERY)
            self.supervisor.revoke(identity)
            discard_profile_caches(self.store, identity, previous[0])
        self.observations.pop(identity, None)
        self.polling.pop(identity, None)

    def clear_cache(self, identity: str) -> None:
        """Discard all known caches of an unmounted profile and reset its run."""
        if identity in self.processes:
            raise OperationError(Issue.MOUNT_BUSY)
        with reserve_profile(identity):
            profile = self.profile(identity)
            previous = self.store.previous(identity)
            self.supervisor.revoke(identity)
            discard_profile_caches(
                self.store,
                identity,
                previous[0] if previous else profile.target,
                keep_profile=True,
            )
        self.observations.pop(identity, None)
        self.polling.pop(identity, None)

    def _update(
        self,
        identity: str,
        state: MountState,
        issue: Issue = Issue.NONE,
        writes: WriteStatus | None = None,
        *,
        filesystem_ready: bool | None = None,
        stage: MountStage | None = None,
        failure: RcloneFailure | None = None,
        rclone_message: str = "",
    ) -> MountObservation:
        process = self.processes.get(identity)
        if stage is None and issue == Issue.RC:
            stage = MountStage.CONTROL
        pid = process.process.pid if process and process.process else None
        result = MountObservation(
            identity,
            state,
            process.target if process else "",
            pid,
            bool(process and process.filesystem_ready())
            if filesystem_ready is None and issue != Issue.RC
            else bool(filesystem_ready),
            bool(process and process.rc_verified),
            self.polling.get(identity),
            writes or WriteStatus(),
            issue,
            datetime.now(UTC).isoformat(),
            process.suppressed if process else 0,
            stage=stage,
            rclone_failure=failure or RcloneFailure(),
            rclone_message=rclone_message,
            backend=process.backend if process else "",
            rclone_version=process.context.rclone_version if process else "",
            rc_grace_until=rc_grace_deadline(
                self.observations.get(identity), pid, time.monotonic()
            )
            if state == MountState.DEGRADED and issue == Issue.RC
            else None,
        )
        self.observations[identity] = result
        return result

    def start(
        self, identity: str, *, reset_cancel: bool = True, recover: bool = False
    ) -> MountObservation:
        """Keep ownership intent visible through every preflight/launch outcome."""
        if self.configurations.guards.mounts is not self:
            raise OperationError(Issue.MOUNT_BUSY)
        with self.launch_scope():
            return self._start(identity, reset_cancel=reset_cancel)

    def _prepare_start(self, identity: str, *, reset_cancel: bool) -> _MountStart:
        """Validate source, backend and recovery evidence before reserving resources."""
        if reset_cancel:
            self.cancel.clear()
        unelevated()
        if len(self.processes) >= 8 or identity in self.processes:
            raise OperationError(Issue.MOUNT_BUSY)
        retained = self.store.retained(identity)
        if retained is not None and retained[2]:
            raise OperationError(Issue.MOUNT_CACHE_REMOVAL)
        previous = retained[:2] if retained is not None else None
        if WindowsDependencies(self.cancel).winfsp().state != State.READY:
            raise OperationError(Issue.MOUNT_DEPENDENCY)
        self.revalidate_executable()
        profile = self.profile(identity)
        binding, _, remotes = self.remotes.snapshot()
        if binding.config_id != profile.config_id:
            raise OperationError(Issue.CONFIG_CONTEXT)
        remote = next((r for r in remotes if r.remote_id == profile.remote_id), None)
        if remote is None:
            raise OperationError(Issue.REMOTE_STALE)
        remote_name(remote.name)
        return _MountStart(profile, binding, previous, remote)

    def _start(self, identity: str, *, reset_cancel: bool) -> MountObservation:
        reservation = ExitStack()
        try:
            # Keep recovery validation and cache preparation serialized with deletion.
            reservation.enter_context(reserve_profile(identity))
            previous = None
            prepared = self._prepare_start(identity, reset_cancel=reset_cancel)
            profile, binding, previous = (
                prepared.profile,
                prepared.binding,
                prepared.previous,
            )
            root = (
                Path(profile.cache_root)
                if profile.cache_root
                else self.store.path.parent / "mount-cache"
            )
            config_root = root / profile.config_id
            cache = config_root / identity
            runtime = self.store.path.parent / "mount-runtime"
            prepare_private_directory(root)
            prepare_private_directory(config_root)
            if previous is not None:
                cache = Path(previous[1])
            prepare_private_directory(cache)
            prepare_private_directory(runtime)
            reservation.enter_context(reserve_cache(cache))
            target = reservation.enter_context(reserve(profile))
            if self.cancel.is_set():
                raise OperationError(Issue.CANCELLED)
            self.store.launch(
                identity,
                target,
                str(cache),
                recover=previous is not None,
                remember_cache=bool(profile.cache_root),
            )
            process = MountProcess(
                self.configurations.context(binding), profile, target, cache, runtime
            )
            process.live_configuration = LiveConfiguration(binding)
            process.remote = prepared.remote.name + ":" + profile.subpath
            process.backend = prepared.remote.backend
            self.processes[identity] = process
            self.reservations[identity] = reservation
            self._update(identity, MountState.STARTING)
            process.start(self.cancel)
            self.supervisor.launched(identity)
            return self._await_start(identity, process)
        except Exception as exc:
            if self.reservations.get(identity) is reservation:
                if not self.processes[identity].alive():
                    self._finish(
                        identity,
                        clean=self.processes[identity].process is None
                        and previous is None,
                        state=MountState.FAILED,
                        issue=(
                            Issue.COMMAND_TOO_LONG
                            if isinstance(exc, OperationError)
                            and exc.issue == Issue.COMMAND_TOO_LONG
                            else Issue.MOUNT_START
                        ),
                        stage=MountStage.START,
                    )
                else:
                    self._update(
                        identity,
                        MountState.DEGRADED,
                        Issue.MOUNT_START,
                        stage=MountStage.START,
                    )
            else:
                reservation.close()
                if identity not in self.processes:
                    issue = (
                        exc.issue
                        if isinstance(exc, OperationError)
                        else Issue.UNEXPECTED
                    )
                    self._update(
                        identity,
                        MountState.NEEDS_ACTION,
                        issue,
                        stage=MountStage.PREPARE,
                    )
            raise

    def _await_start(self, identity: str, process: MountProcess) -> MountObservation:
        """Readiness/cancellation never release a still-live owned process."""
        deadline = time.monotonic() + 30
        while process.alive() and time.monotonic() < deadline:
            if process.filesystem_ready():
                process.mark_ready()
                return self.inspect(identity)
            if self.cancel.wait(0.1):
                # A live launch may already accept writes: keep it owned.
                # Cancellation must not leave saved recovery armed for it.
                self.supervisor.pause(identity)
                return self._update(identity, MountState.BLOCKED, Issue.CANCELLED)
        if process.alive():
            return self._update(
                identity,
                MountState.DEGRADED,
                Issue.TIMEOUT,
                stage=MountStage.READINESS,
                rclone_message=process.startup_diagnostics.message,
            )
        return self._finish(
            identity,
            clean=False,
            state=MountState.FAILED,
            issue=Issue.MOUNT_START,
            stage=MountStage.START,
        )

    def inspect(self, identity: str) -> MountObservation:
        process = self.processes.get(identity)
        if process is None:
            result = self.observations.get(identity, MountObservation(identity))
            previous = self.store.retained(identity)
            if previous is None:
                return result
            target, _cache, removing = previous
            # Durable intent, including a failed resume, remains actionable even
            # when the last in-memory observation reported a launch failure.
            return replace(
                result,
                state=MountState.NEEDS_ACTION if removing else MountState.STOPPED,
                target=target,
                pid=None,
                ready=False,
                rc=False,
                writes=result.writes
                if result.state == MountState.STOPPED
                else WriteStatus(),
                issue=Issue.MOUNT_CACHE_REMOVAL if removing else Issue.MOUNT_RECOVERY,
                retained=True,
                stage=None if removing else result.stage,
                rclone_failure=RcloneFailure() if removing else result.rclone_failure,
                rclone_message="" if removing else result.rclone_message,
            )
        if not process.alive():
            return self._finish(
                identity,
                clean=False,
                state=MountState.FAILED,
                issue=Issue.MOUNT_RECOVERY,
                stage=MountStage.EXIT if process.startup_complete else MountStage.START,
            )
        if process.drain_issue != Issue.NONE:
            return self._update(identity, MountState.DEGRADED, process.drain_issue)
        try:
            cached = process.profile.vfs.cache_mode not in {None, CacheMode.OFF}
            writes, metadata, stats, core = self._write_counters(process)
            writes = replace(
                writes,
                cache_open=cache_open_files(
                    process.cache,
                    entry_budget=_CACHE_OBSERVATION_BUDGET,
                    metadata=metadata,
                )
                if cached
                else False,
            )
            queue: dict[str, Any] = {"queue": []} if not cached else {}
            if writes.clear:
                # Closing the last native handle can enqueue an upload after
                # the first RC reads. Do not publish those stale zero counters.
                # This is still an observation, not a freeze of external writers.
                current_writes, _, stats, core = self._write_counters(process)
                writes = replace(current_writes, cache_open=False)
                if cached and writes.clear:
                    queue = process.call("vfs/queue")
                    if queue.get("queue") != []:
                        writes = replace(writes, queued=None, uploading=None)
            if cached and not queue:
                # Per-file details are optional. A large response may exceed
                # the RC byte budget while the aggregate counters remain valid.
                with suppress(OperationError):
                    queue = process.call("vfs/queue")
            writes = replace(
                writes,
                retry=upload_retry(writes, stats, core.values, queue),
                progress=process.uploads.observe(
                    writes,
                    core.values,
                    queue,
                    lambda: process.call("core/transferred"),
                    stats_window=core.window,
                ),
            )
            try:
                polling = process.call("vfs/poll-interval").get("supported")
                self.polling[identity] = polling if type(polling) is bool else None
            except OperationError:
                self.polling[identity] = None
                # An unsupported polling query also clears rc_verified.
                # Check the authenticated endpoint with a backend-independent call.
                with suppress(OperationError):
                    process.call("core/version")
            return self._observed_mount(
                identity, process, writes, core.values.get("lastError")
            )
        except _VfsStatsError as exc:
            return self._inspect_partial_uploads(
                identity, process, exc.issue, rclone_message=exc.rclone_message
            )
        except OperationError as exc:
            if exc.issue == Issue.CANCELLED:
                raise
            return self._mount_health_failure(identity, process, exc)

    def _mount_health_failure(
        self, identity: str, process: MountProcess, error: OperationError
    ) -> MountObservation:
        issue = error.issue
        cache_failure = process.cache_start_failure
        if issue == Issue.MOUNT_IDENTITY and cache_failure is not None:
            return self._update(
                identity,
                MountState.DEGRADED,
                issue,
                stage=MountStage.CACHE,
                failure=cache_failure,
                rclone_message=process.cache_start_message,
            )
        return self._update(
            identity,
            MountState.DEGRADED,
            issue,
            rclone_message=error.rclone_message
            if isinstance(error, RcloneResponseError)
            else "",
        )

    def _observed_mount(
        self,
        identity: str,
        process: MountProcess,
        writes: WriteStatus,
        last_error: object,
    ) -> MountObservation:
        # RC health alone does not establish an available filesystem.
        if not process.filesystem_ready():
            return self._update(
                identity,
                MountState.DEGRADED,
                Issue.MOUNT_START,
                writes,
                filesystem_ready=False,
                stage=MountStage.READINESS,
            )
        if not process.startup_complete:
            process.mark_ready()
        message = (
            last_error
            if writes.has_current_failure and isinstance(last_error, str)
            else ""
        )
        failure = classify_rclone_failure(message) if message else None
        return self._update(
            identity,
            MountState.MOUNTED,
            writes=writes,
            filesystem_ready=True,
            stage=MountStage.UPLOAD if writes.has_current_failure else None,
            failure=failure,
            rclone_message=message,
        )

    def _inspect_partial_uploads(
        self, identity: str, process: MountProcess, issue: Issue, *, rclone_message: str
    ) -> MountObservation:
        try:
            core = process.call("core/stats")
        except OperationError as exc:
            if exc.issue == Issue.CANCELLED:
                raise
            return self._update(
                identity,
                MountState.DEGRADED,
                exc.issue,
                filesystem_ready=False,
                rclone_message=exc.rclone_message
                if isinstance(exc, RcloneResponseError)
                else rclone_message,
            )
        return self._update(
            identity,
            MountState.DEGRADED,
            issue,
            WriteStatus(
                progress=process.uploads.observe_active(core),
                core_upload_active=active_uploads(core) is True,
            ),
            filesystem_ready=False,
            rclone_message=rclone_message,
        )

    def _write_counters(
        self, process: MountProcess
    ) -> tuple[WriteStatus, Path | None, dict[str, Any], CoreStatsSample]:
        cached = process.profile.vfs.cache_mode not in {None, CacheMode.OFF}
        try:
            stats = process.call("vfs/stats")
        except OperationError as exc:
            if exc.issue == Issue.CANCELLED:
                raise
            raise _VfsStatsError(
                exc.issue,
                exc.rclone_message if isinstance(exc, RcloneResponseError) else "",
            ) from exc
        metadata = None
        if cached:
            paths = cache_paths(stats, process.cache)
            self.store.verify_cache_paths(process.profile.profile_id, paths)
            metadata = Path(paths[1])
        writes, core = process.write_status(stats)
        return writes, metadata, stats, core

    def inspect_all(self) -> tuple[MountObservation, ...]:
        return tuple(self.inspect(p.profile_id) for p in self.profiles())

    def revalidate_executable(self) -> None:
        """Re-probe the selected path before launches; never replace a live context."""
        from btclone.application.mount_maintenance import revalidate_executable

        revalidate_executable(self)

    def refresh(self, identity: str) -> MountObservation:
        process = self.processes.get(identity)
        if process is None:
            raise OperationError(Issue.MOUNT_BUSY)
        result = process.call("vfs/refresh", {"recursive": "false"}).get("result")
        if (
            not isinstance(result, dict)
            or not result
            or any(value != "OK" for value in cast(dict[str, Any], result).values())
        ):
            raise OperationError(Issue.RC)
        return self.inspect(identity)

    def stop_for_session(
        self, cancel: threading.Event, *, writers_closed: bool
    ) -> Issue:
        """Gracefully stop each owned mount and disarm pending automatic recovery."""
        issue = Issue.NONE
        for identity in dict.fromkeys((*self.processes, *self.supervisor.authorized)):
            try:
                result = self.stop(
                    identity,
                    writers_closed=writers_closed,
                    cancel=cancel,
                    session_ending=True,
                )
            except OperationError as exc:
                if exc.issue == Issue.CANCELLED:
                    return exc.issue
                issue = issue if issue != Issue.NONE else exc.issue
            else:
                if issue == Issue.NONE and (
                    result.issue != Issue.MOUNT_RECOVERY or result.pid is not None
                ):
                    issue = result.issue
        if issue == Issue.NONE and (self.active() or self.supervisor.pending()):
            return Issue.MOUNT_BUSY
        return issue

    def stop(
        self,
        identity: str,
        *,
        writers_closed: bool = False,
        force: bool = False,
        cancel: threading.Event | None = None,
        session_ending: bool = False,
    ) -> MountObservation:
        process = self.processes.get(identity)
        if force and process is not None:
            try:
                self.supervisor.pause(identity, stopped=True)
            finally:
                # A failed policy write must not prevent an authorized emergency
                # stop. Pause already revoked this session's replay authority.
                process.dispose(force=True)
                result = self._finish(
                    identity,
                    clean=False,
                    state=MountState.STOPPED,
                    issue=Issue.MOUNT_RECOVERY,
                )
            return result
        if cancel is not None and cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        try:
            self.supervisor.pause(identity, stopped=True)
        except OperationError as exc:
            if process is None or not (writers_closed or session_ending):
                raise
            return self._update(identity, MountState.BLOCKED, exc.issue)
        if process is None:
            return self.inspect(identity)
        if not writers_closed and not session_ending:
            raise OperationError(Issue.MOUNT_WRITES)
        return self._graceful_stop(
            identity,
            process,
            cancel,
            writers_closed=writers_closed,
            session_ending=session_ending,
        )

    def _graceful_stop(
        self,
        identity: str,
        process: MountProcess,
        cancel: threading.Event | None,
        *,
        writers_closed: bool,
        session_ending: bool,
    ) -> MountObservation:
        if not process.alive():
            return self.inspect(identity)
        error_generation = process.snapshot_stop_errors()
        writes, uploading, verified_paths = self._unmount_status(process)
        if cancel is not None and cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if uploading:
            return self._update(
                identity, MountState.BLOCKED, Issue.MOUNT_UPLOAD_ACTIVE, writes
            )
        vfs = process.profile.vfs
        cached = vfs.cache_mode not in {None, CacheMode.OFF}
        check_after_exit = cached and not vfs.read_only
        clean = (
            process.drain_issue == Issue.NONE
            and (writers_closed or vfs.read_only or session_ending)
            and (not cached or verified_paths is not None)
            and (writes.queued, uploading) == (0, False)
            and writes.failed is not None
        )
        if check_after_exit and session_ending:
            clean = clean and not writes.has_current_failure
        elif check_after_exit:
            # A status probe may already have seen a cache handle still
            # waiting for WinFsp to close it. Preserve that recovery context.
            previous = self.observations.get(identity)
            clean = clean and (
                previous is None or previous.writes.cache_open is not True
            )
        self.observations[identity] = replace(
            self.observations.get(identity, MountObservation(identity)),
            state=MountState.STOPPING,
            target=process.target,
            suppressed_bytes=process.suppressed,
            writes=writes,
        )
        try:
            process.call("core/quit")
        except OperationError as exc:
            return self._update(
                identity, MountState.BLOCKED, exc.issue, writes, stage=MountStage.STOP
            )
        deadline = time.monotonic() + 10
        while process.alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        if process.alive():
            return self._update(
                identity,
                MountState.BLOCKED,
                Issue.TIMEOUT,
                writes,
                stage=MountStage.STOP,
            )
        # Never equate process exit with upload completion. We retain every cache.
        if not process.force_requested and ready(process.target, process.volume):
            return self._update(identity, MountState.BLOCKED, Issue.MOUNT_BUSY, writes)
        clean = clean and process.process is not None and process.process.poll() == 0
        cache_check = (
            _StoppedCacheCheck(verified_paths, deadline, error_generation)
            if clean and check_after_exit and verified_paths is not None
            else None
        )
        return self._finish(
            identity,
            clean=clean,
            state=MountState.STOPPED,
            issue=Issue.NONE if clean else Issue.MOUNT_RECOVERY,
            graceful=True,
            session_ending=session_ending,
            cache_check=cache_check,
        )

    def _unmount_status(
        self, process: MountProcess
    ) -> tuple[WriteStatus, bool | None, tuple[str, str] | None]:
        """Measure uploads and return the verified cache namespace, if available."""
        cached = process.profile.vfs.cache_mode not in {None, CacheMode.OFF}
        stats: dict[str, Any] = {}
        core = CoreStatsSample()
        verified_paths: tuple[str, str] | None = None
        if cached:
            try:
                stats = process.call("vfs/stats")
                paths = cache_paths(stats, process.cache)
                self.store.verify_cache_paths(process.profile.profile_id, paths)
                if vfs_cache_errors(stats) == 0:
                    verified_paths = paths
            except OperationError:
                # Namespace or stats failure still allows stopping and keeps the run.
                pass
        with suppress(OperationError):
            core = process.read_core_stats()
        writes, _ = process.write_status(stats, core=core)
        direct_uploads = active_uploads(core.values)
        if (
            cached
            and (writes.queued, writes.uploading) == (0, 0)
            and not direct_uploads
        ):
            # WinFsp can deliver a close after the first sample. A newly queued
            # write has no active transfer in core/stats until its upload starts.
            stats = {}
            with suppress(OperationError):
                stats = process.call("vfs/stats")
            try:
                if vfs_cache_errors(stats) != 0 or (
                    cache_paths(stats, process.cache) != verified_paths
                ):
                    verified_paths = None
            except OperationError:
                verified_paths = None
            writes, _ = process.write_status(stats, core=core)
        if writes.uploading or direct_uploads:
            return writes, True, verified_paths
        return (
            writes,
            False if writes.uploading == 0 and direct_uploads is False else None,
            verified_paths,
        )

    def _finish(
        self,
        identity: str,
        *,
        clean: bool,
        state: MountState,
        issue: Issue = Issue.NONE,
        graceful: bool = False,
        session_ending: bool = False,
        stage: MountStage | None = None,
        cache_check: _StoppedCacheCheck | None = None,
    ) -> MountObservation:
        process = self.processes[identity]
        process.dispose()
        if cache_check is not None and not process.force_requested:
            # WinFsp can queue a write after the last live snapshot. Inspect the
            # actual cache only once rclone and the filesystem have stopped.
            clean = (
                process.drain_issue == Issue.NONE
                and process.startup_diagnostics.error_generation
                == cache_check.error_generation
                and stopped_cache_is_clean(
                    cache_check.paths, deadline=cache_check.deadline
                )
            )
            if not clean:
                issue = Issue.MOUNT_RECOVERY
        if process.force_requested:
            # The emergency worker only terminates the owned Job. The serial
            # worker still owns reservations, durable recovery and observations.
            clean, graceful = clean and process.process is None, False
            state = MountState.STOPPED
            issue = Issue.NONE if clean else Issue.MOUNT_RECOVERY
            try:
                self.supervisor.pause(identity, stopped=True)
            except OperationError as exc:
                issue = exc.issue
        previous = self.observations.get(identity, MountObservation(identity))
        del self.processes[identity]
        with self.reservations.pop(identity):
            if clean:
                self.store.stopped(identity)
        startup_failure = stage == MountStage.START and not process.force_requested
        if startup_failure and process.startup_diagnostics.cache_error is True:
            stage = MountStage.CACHE
        result = replace(
            previous,
            state=state,
            pid=None,
            ready=False,
            rc=False,
            issue=issue,
            writes=replace(previous.writes, progress=None)
            if clean or graceful
            else WriteStatus(),
            checked_at=datetime.now(UTC).isoformat(),
            retained=not clean,
            stage=stage if not process.force_requested else None,
            rclone_failure=process.startup_diagnostics.failure
            if startup_failure
            else RcloneFailure(),
            rclone_message=process.startup_diagnostics.message
            if stage in {MountStage.START, MountStage.CACHE, MountStage.EXIT}
            and not process.force_requested
            else "",
            exit_code=process.process.poll() if process.process is not None else None,
            rc_grace_until=None,
            suppressed_bytes=process.suppressed,
        )
        self.observations[identity] = result
        if (clean or graceful) and not self.processes:
            # Rclone may have saved tokens. A session stop can finish before a
            # new rclone process can read the configuration, especially while
            # Windows is ending the session.
            if session_ending:
                self._session_reload_pending = True
            else:
                self._reload_stopped_configuration()
        return result
