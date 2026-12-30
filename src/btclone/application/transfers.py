"""Supervised transfers with direct runs and optional rclone dry-runs."""

import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from btclone.application.configurations import ConfigBindingService
from btclone.application.remotes import RemoteService
from btclone.application.transfer_pool import TransferPool
from btclone.application.transfer_queue import TransferQueue
from btclone.application.transfer_safety import (
    PreparedTransfer,
    prepare,
    validate_profile_remotes,
)
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError, QueuePreferences
from btclone.domain.transfer_preview import PreviewPage, PreviewQuery
from btclone.domain.transfer_queue import QueueEntry
from btclone.domain.transfers import (
    TransferDefaults,
    TransferFailureStage,
    TransferKind,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.infrastructure.bisync_defaults import (
    read_bisync_defaults,
    read_resync_default,
)
from btclone.infrastructure.bisync_preview_files import cleanup_previews
from btclone.infrastructure.bisync_runtime import BisyncPreview
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.transfer_defaults import parse_defaults
from btclone.infrastructure.transfer_duplication import save_duplicate
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import TransferStore

_REVIEW_CHANGES = {
    Issue.CONFIG_CONFLICT,
    Issue.TRANSFER_REVIEW,
    Issue.REMOTE_STALE,
    Issue.CHANGED,
}


def _validation_result(run: TransferRun, error: Exception) -> TransferRun:
    """Preserve a successful dry-run without presenting staleness as rclone failure."""
    issue = error.issue if isinstance(error, OperationError) else Issue.UNEXPECTED
    changed = issue in _REVIEW_CHANGES
    return replace(
        run,
        state=TransferState.INTERRUPTED if changed else TransferState.FAILED,
        issue=Issue.TRANSFER_REVIEW if changed else issue,
    )


class TransferService:
    """Own bounded independent children and keep the preview and run history accessible."""

    def __init__(
        self,
        configurations: ConfigBindingService,
        *,
        queue_preferences: QueuePreferences | None = None,
    ) -> None:
        configurations.guards.require_idle_transfer_owner()
        self.configurations = configurations
        self.remotes = RemoteService(configurations)
        self.store = TransferStore(configurations.repository.directory)
        self.schedule_store: ScheduleStore | None = None
        self.store.recover()
        self.queue = TransferQueue(self, queue_preferences)
        PreviewCatalog.cleanup(configurations.repository.directory)
        cleanup_previews(configurations.repository.directory)
        self.preview_catalog: PreviewCatalog | BisyncPreview | None = None
        self.pool = TransferPool()
        self._failed_start: str | None = None
        self.prepared: PreparedTransfer | None = None
        self.completed: TransferRun | None = None
        self._error_output: dict[str, tuple[tuple[str, ...], bool]] = {}
        self.launching = False
        self.review: tuple[TransferRun, PreparedTransfer, float] | None = None
        self.cancel = threading.Event()
        self.configuration_view: ConfigView | None = None
        configurations.guards.transfers = self

    def remote_referenced(self, config: str, remote: str) -> bool:
        """Protect all saved endpoints, including both optional Bisync backups."""
        return any(
            p.config_id == config
            and remote
            in {
                e.remote_id
                for e in (p.source, p.destination, p.backup, p.source_backup)
                if e
            }
            for p in (
                *self.profiles(),
                *(e.profile for e in self.queue.snapshot.entries),
            )
        )

    @property
    def process(self) -> TransferProcess | None:
        """Most recent child, including the exclusive preview workflow."""
        return next(reversed(self.pool.children.values()), None)

    @property
    def cancel_run_id(self) -> str | None:
        return self.pool.last_request

    @cancel_run_id.setter
    def cancel_run_id(self, key: str) -> None:
        self.pool.request(key)

    def active(self) -> bool:
        return self.launching or bool(self.pool.children)

    def owns(self, key: str) -> bool:
        return key in self.pool.children

    def can_join(self) -> bool:
        return (
            not self.launching
            and not self.review
            and not self.completed
            and len(self.pool.children) < self.queue.limits.slots
            and not any(
                r.preview or r.failure_stage or r.bisync_resync
                for r in self.pool.runs()
            )
        )

    def choose_job(
        self, entries: tuple[QueueEntry, ...], previous: tuple[tuple[str, str], ...]
    ) -> tuple[QueueEntry | None, tuple[tuple[str, str], ...]]:
        return self.pool.choose(self.remotes, self.cancel, entries, previous)

    def can_run_now(self, profile: TransferProfile) -> bool:
        """Check one menu candidate on the worker. Launch repeats live preflight."""
        if not self.queue.has_slot():
            return False
        if not self.active():
            return True
        try:
            prepared = prepare(self.remotes, profile, self.cancel)
        except OperationError as exc:
            if exc.issue in (Issue.STATE_STORAGE, Issue.CANCELLED):
                raise
            # Unknown storage relationships require exclusive execution.
            return False
        return not self.pool.blocker(profile, prepared.access)

    def failed_start_run_id(self) -> str | None:
        """Identify a failed launch whose child is still under worker supervision."""
        key = self._failed_start
        return key if key and self.owns(key) else None

    def running_mounts(self) -> bool:
        """Query owned mount process evidence on the serialized worker."""
        return self.configurations.running_mounts()

    def profiles(self) -> tuple[TransferProfile, ...]:
        return self.store.profiles()

    def defaults(
        self, config_id: str, *, include_bisync: bool = True
    ) -> TransferDefaults:
        """Query the selected rclone afresh on the worker for every editor opening."""
        binding = self.configurations.verified_active()
        if binding.config_id != config_id:
            raise OperationError(Issue.REMOTE_STALE)
        context = self.configurations.context(binding)
        with self.remotes.controller(binding).running() as rc:
            result = parse_defaults(rc.call("options/info", {"blocks": "main"}))
        if include_bisync:
            result = replace(
                result, bisync=read_bisync_defaults(context, self.configurations.cancel)
            )
        if self.configurations.context(binding) != context:
            raise OperationError(Issue.CHANGED)
        return result

    def resync_default(self, config_id: str) -> str | None:
        """Read the selected rclone's one-shot resync preference on the worker."""
        binding = self.configurations.verified_active()
        if binding.config_id != config_id:
            raise OperationError(Issue.REMOTE_STALE)
        context = self.configurations.context(binding)
        return read_resync_default(context, self.configurations.cancel)

    def _record(self, run: TransferRun) -> None:
        """Prune session output when the corresponding history rows expire."""
        deleted = self.store.record(run)
        if self._error_output and deleted:
            for run_id in deleted:
                self._error_output.pop(run_id, None)

    def error_output(self, run_id: str) -> tuple[tuple[str, ...], bool]:
        """Read an immutable in-session snapshot without touching SQLite."""
        return self._error_output.get(run_id, ((), False))

    def history(self, before: str = "") -> tuple[TransferRun, ...]:
        return self.store.history(before)

    def latest(self) -> tuple[TransferRun, ...]:
        """Return the last retained run of each saved profile on the worker."""
        return self.store.latest()

    def recheck_configuration(self) -> ConfigView:
        """Read-only recovery; preserve source identity and revoke review."""
        if self.active():
            raise OperationError(Issue.TRANSFER_BUSY)
        self.review = None
        self.configuration_view = None
        self.configuration_view = self.configurations.reload()
        return self.configuration_view

    def take_configuration_view(self) -> ConfigView | None:
        view, self.configuration_view = self.configuration_view, None
        return view

    def profile(self, identity: str) -> TransferProfile:
        found = next((p for p in self.profiles() if p.profile_id == identity), None)
        if found is None:
            raise OperationError(Issue.TRANSFER_INPUT)
        return found

    def idle(self) -> None:
        if self.configurations.guards.transfers is not self or self.active():
            raise OperationError(Issue.TRANSFER_BUSY)

    def _require_launch_ready(self) -> None:
        self.idle()
        # A new run's failure could overwrite an undelivered completion.
        if self.completed is not None:
            raise OperationError(Issue.TRANSFER_BUSY)

    def revoke_review(self, run_id: str) -> None:
        """Worker-only: release this run's authority, keeping its readable catalog.

        A delayed dismissal must never revoke a newer manual or scheduled review.
        Revocation performs no configuration, credential or history operation.
        """
        if self.review is not None and self.review[0].run_id == run_id:
            self.review = None

    def save(self, profile: TransferProfile) -> None:
        self.idle()
        saved = next(
            (p for p in self.profiles() if p.profile_id == profile.profile_id), None
        )
        if (
            saved is not None
            and saved.name != profile.name
            and saved.same_transfer_as(profile)
        ):
            validate_profile_remotes(self.remotes, profile)
        else:
            prepare(self.remotes, profile)
        if self.schedule_store is not None:
            # Revoke the old launch authority before committing a different
            # profile to its own database. A failed pause must block the edit.
            self.schedule_store.pause_changed_profile(profile)
        self.store.save(profile)
        self.review = None

    def save_duplicate(self, original: TransferProfile, draft: TransferProfile) -> None:
        """Validate the edited copy as a new transfer, even for name-only changes."""
        self.idle()
        if (
            original.profile_id == draft.profile_id
            or original.config_id != draft.config_id
        ):
            raise OperationError(Issue.TRANSFER_INPUT)
        binding = prepare(self.remotes, draft).context.binding
        schedules = self.schedule_store or ScheduleStore(self.store.path.parent)
        save_duplicate(self.store, schedules, binding, original, draft)
        self.review = None

    def delete(self, identity: str) -> None:
        self.idle()
        self.store.delete(identity)
        self.review = None

    def preview(
        self,
        identity: str | TransferProfile,
        *,
        reset_cancel: bool = True,
        bisync_resync: str = "",
        temporary: bool = False,
    ) -> TransferRun:
        if temporary and (
            not isinstance(identity, TransferProfile)
            or identity.kind == TransferKind.BISYNC
            or bisync_resync
        ):
            raise OperationError(Issue.TRANSFER_INPUT)
        return self._start(
            identity,
            preview=True,
            reset_cancel=reset_cancel,
            bisync_resync=bisync_resync,
            temporary=temporary,
        )

    def start(
        self,
        identity: str | TransferProfile,
        *,
        reset_cancel: bool = True,
        bisync_resync: str = "",
        scheduled: bool = False,
        launch_cancel: threading.Event | None = None,
        predecessors: tuple[TransferProfile, ...] = (),
    ) -> TransferRun:
        return self._start(
            identity,
            scheduled=scheduled,
            predecessors=predecessors,
            launch_cancel=launch_cancel,
            preview=False,
            reset_cancel=reset_cancel,
            bisync_resync=bisync_resync,
        )

    def start_queued(
        self, entry: QueueEntry, *, predecessors: tuple[TransferProfile, ...] = ()
    ) -> TransferRun:
        """Only a durably claimed job can use its stored authorization."""
        if entry.trigger is not None or entry not in self.queue.snapshot.active_entries:
            raise OperationError(Issue.QUEUE_CHANGED)
        return self._start(
            entry.profile,
            preview=False,
            reset_cancel=False,
            bisync_resync="",
            temporary=entry.temporary,
            queued=entry,
            predecessors=predecessors,
        )

    def _start(
        self,
        identity: str | TransferProfile,
        *,
        preview: bool,
        reset_cancel: bool,
        bisync_resync: str,
        temporary: bool = False,
        queued: QueueEntry | None = None,
        scheduled: bool = False,
        launch_cancel: threading.Event | None = None,
        predecessors: tuple[TransferProfile, ...] = (),
    ) -> TransferRun:
        joining = self.active()
        if joining:
            self._require_parallel_slot(preview, bisync_resync, queued, scheduled)
        else:
            self._require_launch_ready()
            self.queue.configure(self.queue.requested)
        self._failed_start = None
        self.discard_preview()
        self.review = None
        if reset_cancel and not joining:
            self.cancel.clear()
        cancel = launch_cancel if launch_cancel is not None else self.cancel
        self.launching = True
        try:
            profile = self.profile(identity) if isinstance(identity, str) else identity
            try:
                prepared = prepare(self.remotes, profile, cancel, predecessors)
                if queued:
                    queued.require_source(prepared.context.binding)
            except Exception as exc:
                self._record_failure(
                    profile,
                    preview,
                    exc,
                    temporary=temporary,
                    bisync_resync=bisync_resync,
                )
                raise
            if self.pool.blocker(profile, prepared.access):
                raise OperationError(Issue.TRANSFER_BUSY)
            return self._launch(
                profile,
                prepared,
                preview=preview,
                bisync_resync=bisync_resync,
                temporary=temporary,
                run_id=queued.entry_id if queued else "",
                launch_cancel=cancel,
            )
        finally:
            self.launching = False

    def _require_parallel_slot(
        self, preview: bool, resync: str, queued: QueueEntry | None, scheduled: bool
    ) -> None:
        # A manual queue claim already occupies its slot. Direct starts have
        # no claim and must respect both the current allocation and pending changes.
        if (
            preview
            or resync
            or self.configurations.guards.transfers is not self
            or not self.can_join()
            or self.queue.limits != self.queue.requested
            or (not queued and not scheduled and not self.queue.has_slot())
        ):
            raise OperationError(Issue.TRANSFER_BUSY)

    def execute(
        self,
        run_id: str,
        *,
        confirmed: bool = False,
    ) -> TransferRun:
        self._require_launch_ready()
        review, self.review = self.review, None
        if review is None or not confirmed or review[0].run_id != run_id:
            raise OperationError(Issue.TRANSFER_REVIEW)
        run, previous, _ = review
        run.require_review()
        if (
            self.preview_catalog is None
            or not self.preview_catalog.complete
            or self.preview_catalog.closed
            or self.preview_catalog.run_id != run_id
        ):
            raise OperationError(Issue.TRANSFER_REVIEW)
        self.launching = True
        try:
            try:
                # The reviewed snapshot is the only definition of a temporary job.
                profile = (
                    run.profile
                    if run.temporary
                    else self.profile(run.profile.profile_id)
                )
                if profile != run.profile:
                    raise OperationError(Issue.TRANSFER_REVIEW)
                prepared = prepare(self.remotes, profile, self.cancel)
            except Exception as exc:
                if isinstance(exc, OperationError) and exc.issue in _REVIEW_CHANGES:
                    # Publish the blocked source on the exception path too, so
                    # bounded UI recovery reads it before the next fresh preview.
                    self.configuration_view = ConfigView(
                        previous.context.binding, ConfigState.CHANGED
                    )
                    self.completed = _validation_result(run, exc)
                    self._record(self.completed)
                    raise OperationError(Issue.TRANSFER_REVIEW) from exc
                self._record_failure(
                    run.profile,
                    False,
                    exc,
                    temporary=run.temporary,
                    bisync_resync=run.bisync_resync,
                )
                raise
            self.discard_preview()
            return self._launch(
                profile,
                prepared,
                preview=False,
                bisync_resync=run.bisync_resync,
                temporary=run.temporary,
            )
        finally:
            self.launching = False

    def _launch(
        self,
        profile: TransferProfile,
        prepared: PreparedTransfer,
        *,
        preview: bool,
        bisync_resync: str = "",
        temporary: bool = False,
        run_id: str = "",
        launch_cancel: threading.Event | None = None,
    ) -> TransferRun:
        cancel = launch_cancel if launch_cancel is not None else self.cancel
        if (
            cancel.is_set()
            or self.cancel.is_set()
            or self.configurations.cancel.is_set()
        ):
            raise OperationError(Issue.CANCELLED)
        run = TransferRun(
            run_id or str(uuid4()),
            profile,
            TransferState.PREVIEWING if preview else TransferState.RUNNING,
            datetime.now(UTC).isoformat(),
            preview=preview,
            source=prepared.source,
            destination=prepared.destination,
            config_path=prepared.context.binding.path,
            rclone_version=prepared.context.rclone_version,
            bisync_resync=bisync_resync,
            temporary=temporary,
        )
        self._record(run)  # Durable intent always precedes a mutating child.
        process = TransferProcess(
            prepared.context,
            run,
            prepared.local_roots,
        )
        process.bandwidth = self.queue.limits.effective(profile.bandwidth)
        self.pool.add(process, prepared.access)
        if preview:
            self.prepared = prepared
        try:
            if profile.kind == TransferKind.BISYNC:
                process.start(
                    prepared.source,
                    prepared.destination,
                    prepared.backup,
                    cancel,
                    source_backup=prepared.source_backup,
                )
            else:
                process.start(
                    prepared.source, prepared.destination, prepared.backup, cancel
                )
        except Exception as exc:
            try:
                self._record_failure(profile, preview, exc, process.run)
            finally:
                if process.process is not None and (
                    process.process.poll() is None or process.readers
                ):
                    # Keep supervising until the child has exited and its pipes drain.
                    self._failed_start = run.run_id
                    process.stop_after_failed_start(
                        exc.issue
                        if isinstance(exc, OperationError)
                        else Issue.UNEXPECTED
                    )
                else:
                    self.pool.release(run.run_id)
                    self.prepared = None
                    if process.catalog:
                        process.catalog.close()
            raise
        return run

    def _record_failure(
        self,
        profile: TransferProfile,
        preview: bool,
        error: Exception,
        run: TransferRun | None = None,
        *,
        temporary: bool = False,
        bisync_resync: str = "",
    ) -> None:
        """Retain safe preparation/start failures without storing exception text."""
        issue = error.issue if isinstance(error, OperationError) else Issue.UNEXPECTED
        if run is None and issue == Issue.CANCELLED:
            return  # Cancelled preparation has neither a child nor a failure.
        stage = (
            TransferFailureStage.PREPARE if run is None else TransferFailureStage.START
        )
        run = run or TransferRun(
            str(uuid4()),
            profile,
            TransferState.FAILED,
            datetime.now(UTC).isoformat(),
            preview=preview,
            temporary=temporary,
            bisync_resync=bisync_resync,
        )
        failed = replace(
            run,
            state=TransferState.CANCELLED
            if issue == Issue.CANCELLED
            else TransferState.FAILED,
            issue=issue,
            finished_at=datetime.now(UTC).isoformat(),
            failure_stage=stage,
        )
        try:
            self._record(failed)
        except Exception:
            # Retain the primary error through storage recovery.
            self.completed = failed
            raise

    def discard_preview(self) -> None:
        """Dispose path-bearing session data on the worker; never alter history."""
        if self.preview_catalog is not None:
            self.preview_catalog.close()
            self.preview_catalog = None

    def preview_page(
        self, run_id: str, query: PreviewQuery, offset: int = 0
    ) -> PreviewPage:
        """Read retained preview items without granting start authority."""
        catalog = self.preview_catalog
        if not isinstance(catalog, PreviewCatalog) or catalog.run_id != run_id:
            raise OperationError(Issue.TRANSFER_REVIEW)
        return catalog.page(query, offset)

    def poll(self) -> TransferRun | None:
        # Readback may fail after durable completion and ownership release. The
        # next GUI poll must still receive the original result and diagnostics.
        self.pool.apply_cancellations(self.cancel.is_set())
        if self.completed is not None and not self.owns(self.completed.run_id):
            self._record(self.completed)
            self.queue.retry_failed_claim()
            pending, self.completed = self.completed, None
            return pending
        # A failed history write during launch may have staged the still-owned
        # child's failure. Inspect that child through exit and pipe drain first.
        # Deliver one terminal result per worker turn, so event fan-out and
        # storage retries cannot consume another child's completion.
        latest = None
        for process in tuple(self.pool.children.values()):
            run = self._inspect(process)
            if run and not run.state.active:
                return run
            latest = run or latest
        # A failed queue write must not prevent supervision of other children.
        self.queue.retry_failed_claim()
        return latest

    def _inspect(self, process: TransferProcess) -> TransferRun | None:
        run = process.inspect()
        with process.lock:
            output = process.error_output
            if output.messages or output.incomplete:
                self._error_output[run.run_id] = (
                    tuple(output.messages),
                    output.incomplete,
                )
        if run.state.active and run.failure_stage == TransferFailureStage.START:
            # Keep the durable failure visible while its child is being stopped.
            return None
        if not run.state.active:
            self.preview_catalog = process.catalog
            self.review = None
            if run.state == TransferState.REVIEW:
                if self.prepared is None:
                    raise OperationError(Issue.TRANSFER_REVIEW)
                self.review = run, self.prepared, time.monotonic()
            self._record(run)
            self.pool.release(run.run_id)
            self.prepared = None
            self.completed = run
            self.configuration_view = self.configurations.reload()
            self.queue.retry_failed_claim()
            self.completed = None
        else:
            self._record(run)
        return run
