"""Serialized real transfers: mandatory fresh review, explicit starts and retry."""

import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from btclone.application.configurations import ConfigBindingService
from btclone.application.remotes import RemoteService
from btclone.application.transfer_safety import PreparedTransfer, prepare, revalidate
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import PreviewPage, PreviewQuery
from btclone.domain.transfers import (
    TransferDefaults,
    TransferKind,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.infrastructure.bisync_defaults import read_bisync_defaults
from btclone.infrastructure.bisync_preview_files import cleanup_previews
from btclone.infrastructure.bisync_runtime import BisyncPreview
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.transfer_defaults import parse_defaults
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
    """One transfer at a time; concurrent mounts require per-start consent.

    Explicit review tokens live only in this session. Restarts preserve history
    without resuming destructive work or following a changed default source.
    """

    def __init__(self, configurations: ConfigBindingService) -> None:
        configurations.guards.require_idle_transfer_owner()
        self.configurations = configurations
        self.remotes = RemoteService(configurations)
        self.store = TransferStore(configurations.repository.directory)
        self.store.recover()
        PreviewCatalog.cleanup(configurations.repository.directory)
        cleanup_previews(configurations.repository.directory)
        self.preview_catalog: PreviewCatalog | BisyncPreview | None = None
        self.process: TransferProcess | None = None
        self.prepared: PreparedTransfer | None = None
        self.completed: TransferRun | None = None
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
            for p in self.profiles()
        )

    def active(self) -> bool:
        return self.launching or self.process is not None

    def running_mounts(self) -> bool:
        """Query owned mount process evidence on the serialized worker."""
        return self.configurations.running_mounts()

    def profiles(self) -> tuple[TransferProfile, ...]:
        return self.store.profiles()

    def defaults(self, config_id: str) -> TransferDefaults:
        """Query the selected rclone afresh on the worker for every editor opening."""
        binding = self.configurations.verified_active()
        if binding.config_id != config_id:
            raise OperationError(Issue.REMOTE_STALE)
        context = self.configurations.context(binding)
        with self.remotes.controller(binding).running() as rc:
            result = parse_defaults(rc.call("options/info", {"blocks": "main"}))
        result = replace(
            result, bisync=read_bisync_defaults(context, self.configurations.cancel)
        )
        if self.configurations.context(binding) != context:
            raise OperationError(Issue.CHANGED)
        return result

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

    def revoke_review(self, run_id: str) -> None:
        """Worker-only: release this run's authority, keeping its readable catalog.

        A delayed dismissal must never revoke a newer manual or scheduled review.
        Revocation performs no configuration, credential or history operation.
        """
        if self.review is not None and self.review[0].run_id == run_id:
            self.review = None

    def expire_review(self) -> None:
        """Worker-only: expired authority cannot indefinitely block idle schedules."""
        if self.review is not None and time.monotonic() - self.review[2] > 300:
            self.revoke_review(self.review[0].run_id)

    def save(self, profile: TransferProfile) -> None:
        self.idle()
        prepare(self.remotes, profile)
        self.store.save(profile)
        self.review = None

    def delete(self, identity: str) -> None:
        self.idle()
        self.store.delete(identity)
        self.review = None

    def preview(
        self, identity: str, *, reset_cancel: bool = True, bisync_resync: str = ""
    ) -> TransferRun:
        self.idle()
        self.completed = None
        self.discard_preview()
        self.review = None
        if reset_cancel:
            self.cancel.clear()
        self.launching = True
        try:
            profile = self.profile(identity)
            try:
                prepared = prepare(self.remotes, profile, self.cancel)
            except Exception as exc:
                self._record_failure(profile, True, exc)
                raise
            return self._launch(
                profile, prepared, preview=True, bisync_resync=bisync_resync
            )
        finally:
            self.launching = False

    def execute(
        self,
        run_id: str,
        *,
        confirmed: bool = False,
        mounts_confirmed: bool = False,
        additions_only: bool = False,
    ) -> TransferRun:
        self.idle()
        if self.running_mounts() and not mounts_confirmed:
            raise OperationError(Issue.TRANSFER_MOUNTS)
        review, self.review = self.review, None
        if (
            review is None
            or not confirmed
            or review[0].run_id != run_id
            or time.monotonic() - review[2] > 300
        ):
            raise OperationError(Issue.TRANSFER_REVIEW)
        run, previous, _ = review
        run.require_review()
        if additions_only and (run.profile.kind.value != "copy" or run.changed):
            raise OperationError(Issue.TRANSFER_REVIEW)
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
                profile = self.profile(run.profile.profile_id)
                if profile != run.profile:
                    raise OperationError(Issue.TRANSFER_REVIEW)
                if isinstance(self.preview_catalog, BisyncPreview):
                    self.preview_catalog.verify_baseline()
                prepared = revalidate(self.remotes, profile, previous, self.cancel)
            except Exception as exc:
                if isinstance(exc, OperationError) and exc.issue in _REVIEW_CHANGES:
                    # Publish the blocked source on the exception path too, so
                    # bounded UI recovery reads it before the next fresh preview.
                    self.configuration_view = ConfigView(
                        previous.context.binding, ConfigState.CHANGED
                    )
                    self.completed = _validation_result(run, exc)
                    self.store.record(self.completed)
                    raise OperationError(Issue.TRANSFER_REVIEW) from exc
                self._record_failure(run.profile, False, exc)
                raise
            self.discard_preview()
            return self._launch(
                profile,
                prepared,
                preview=False,
                additions_only=additions_only,
                bisync_resync=run.bisync_resync,
            )
        finally:
            self.launching = False

    def _launch(
        self,
        profile: TransferProfile,
        prepared: PreparedTransfer,
        *,
        preview: bool,
        additions_only: bool = False,
        bisync_resync: str = "",
    ) -> TransferRun:
        if self.cancel.is_set() or self.configurations.cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        run = TransferRun(
            str(uuid4()),
            profile,
            TransferState.PREVIEWING if preview else TransferState.RUNNING,
            datetime.now(UTC).isoformat(),
            preview=preview,
            source=prepared.source,
            destination=prepared.destination,
            config_path=prepared.context.binding.path,
            additions_only=additions_only,
            bisync_resync=bisync_resync,
        )
        self.store.record(run)  # Durable intent always precedes a mutating child.
        process = TransferProcess(prepared.context, run, prepared.local_roots)
        if profile.kind == TransferKind.BISYNC:
            process.bisync_roots = prepared.bisync_roots
        self.process = process
        self.prepared = prepared
        try:
            if profile.kind == TransferKind.BISYNC:
                process.start(
                    prepared.source,
                    prepared.destination,
                    prepared.backup,
                    self.cancel,
                    source_backup=prepared.source_backup,
                )
            else:
                process.start(
                    prepared.source, prepared.destination, prepared.backup, self.cancel
                )
        except Exception as exc:
            try:
                self._record_failure(profile, preview, exc, process.run)
            finally:
                if process.process is not None and process.process.poll() is None:
                    process.request_cancel()
                    # Keep ownership if native teardown is still pending.
                else:
                    self.process = None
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
    ) -> None:
        """Retain safe preparation/start failures without storing exception text."""
        issue = error.issue if isinstance(error, OperationError) else Issue.UNEXPECTED
        if run is None and issue == Issue.CANCELLED:
            return  # Cancelled preparation has neither a child nor a failure.
        run = run or TransferRun(
            str(uuid4()),
            profile,
            TransferState.FAILED,
            datetime.now(UTC).isoformat(),
            preview=preview,
        )
        failed = replace(
            run,
            state=TransferState.CANCELLED
            if issue == Issue.CANCELLED
            else TransferState.FAILED,
            issue=issue,
            finished_at=datetime.now(UTC).isoformat(),
        )
        try:
            self.store.record(failed)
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
        """Expired catalogs remain readable; reading never grants start authority."""
        catalog = self.preview_catalog
        if not isinstance(catalog, PreviewCatalog) or catalog.run_id != run_id:
            raise OperationError(Issue.TRANSFER_REVIEW)
        return catalog.page(query, offset)

    def poll(self) -> TransferRun | None:
        # Readback may fail after durable completion and ownership release. The
        # next GUI poll must still receive the original result and diagnostics.
        if self.completed is not None:
            self.store.record(self.completed)
            run, self.completed = self.completed, None
            return run
        process = self.process
        if process is None:
            return None
        if self.cancel.is_set():
            process.request_cancel()
        run = process.inspect()
        if not run.state.active:
            self.preview_catalog = process.catalog
            self.review = None
            if run.state == TransferState.REVIEW:
                try:
                    if self.prepared is None:
                        raise OperationError(Issue.TRANSFER_REVIEW)
                    prepared = revalidate(self.remotes, run.profile, self.prepared)
                except Exception as exc:
                    # A changed transfer requires a fresh preview, not a false
                    # rclone failure. Actual readback/access errors remain failures.
                    run = _validation_result(run, exc)
                else:
                    self.review = run, prepared, time.monotonic()
            self.store.record(run)
            self.process = None
            self.prepared = None
            self.completed = run
            # Publish fresh public metadata after accepting compatible token
            # renewal or revoking an incompatible preview. Never replay a job.
            try:
                self.configuration_view = self.configurations.reload()
                if (
                    run.state == TransferState.REVIEW
                    and self.configuration_view.state == ConfigState.CHANGED
                ):
                    raise OperationError(Issue.CONFIG_CONFLICT)
            except Exception as exc:
                self.review = None
                if run.state == TransferState.REVIEW:
                    run = _validation_result(run, exc)
                    self.completed = run
                    self.store.record(run)
                if (
                    not run.preview
                    or run.state != TransferState.INTERRUPTED
                    or not isinstance(exc, OperationError)
                    or exc.issue not in _REVIEW_CHANGES
                ):
                    raise
                self.configuration_view = ConfigView(
                    process.context.binding, ConfigState.CHANGED
                )
            self.completed = None
        else:
            self.store.record(run)
        return run
