"""Serialized real transfers: mandatory fresh review, explicit starts and retry."""

import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from btclone.application.configurations import ConfigBindingService
from btclone.application.remotes import RemoteService
from btclone.application.transfer_safety import PreparedTransfer, prepare
from btclone.domain.configuration import ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import PreviewPage, PreviewQuery
from btclone.domain.transfers import (
    TransferDefaults,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.infrastructure.preview_catalog import PreviewCatalog
from btclone.infrastructure.transfer_defaults import parse_defaults
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import TransferStore


class TransferService:
    """One transfer at a time; concurrent mounts require per-start consent.

    Explicit review tokens live only in this session. Restarts preserve history
    without resuming destructive work or following a changed default source.
    """

    def __init__(self, configurations: ConfigBindingService) -> None:
        self.configurations = configurations
        self.remotes = RemoteService(configurations)
        self.store = TransferStore(configurations.repository.directory)
        self.store.recover()
        PreviewCatalog.cleanup(configurations.repository.directory)
        self.preview_catalog: PreviewCatalog | None = None
        self.process: TransferProcess | None = None
        self.launching = False
        self.review: tuple[TransferRun, PreparedTransfer, float] | None = None
        self.cancel = threading.Event()
        self.configuration_view: ConfigView | None = None
        previous_workloads = configurations.workloads
        previous_referenced = configurations.remote_referenced
        configurations.workloads = lambda: self.active() or previous_workloads()
        configurations.remote_referenced = lambda config, remote: (
            previous_referenced(config, remote)
            or any(
                p.config_id == config
                and remote
                in {e.remote_id for e in (p.source, p.destination, p.backup) if e}
                for p in self.profiles()
            )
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
        if self.configurations.context(binding) != context:
            raise OperationError(Issue.CHANGED)
        return result

    def history(self) -> tuple[TransferRun, ...]:
        return self.store.history()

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
        if self.active():
            raise OperationError(Issue.TRANSFER_BUSY)

    def save(self, profile: TransferProfile) -> None:
        self.idle()
        prepare(self.remotes, profile)
        self.store.save(profile)
        self.review = None

    def delete(self, identity: str) -> None:
        self.idle()
        self.store.delete(identity)
        self.review = None

    def preview(self, identity: str, *, reset_cancel: bool = True) -> TransferRun:
        self.idle()
        self.discard_preview()
        self.review = None
        if reset_cancel:
            self.cancel.clear()
        self.launching = True
        try:
            profile = self.profile(identity)
            prepared = prepare(self.remotes, profile, self.cancel)
            return self._launch(profile, prepared, preview=True)
        finally:
            self.launching = False

    def execute(
        self, run_id: str, *, confirmed: bool = False, mounts_confirmed: bool = False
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
        if (
            self.preview_catalog is None
            or not self.preview_catalog.complete
            or self.preview_catalog.closed
            or self.preview_catalog.run_id != run_id
        ):
            raise OperationError(Issue.TRANSFER_REVIEW)
        self.launching = True
        try:
            profile = self.profile(run.profile.profile_id)
            prepared = prepare(self.remotes, profile, self.cancel)
            if profile != run.profile or prepared != previous:
                raise OperationError(Issue.TRANSFER_REVIEW)
            self.discard_preview()
            return self._launch(profile, prepared, preview=False)
        finally:
            self.launching = False

    def _launch(
        self, profile: TransferProfile, prepared: PreparedTransfer, *, preview: bool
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
        )
        self.store.record(run)  # Durable intent always precedes a mutating child.
        process = TransferProcess(prepared.context, run, prepared.local_roots)
        self.process = process
        try:
            process.start(
                prepared.source, prepared.destination, prepared.backup, self.cancel
            )
        except Exception:
            if process.process is not None and process.process.poll() is None:
                process.request_cancel()
                # Keep ownership if native teardown is still pending.
            else:
                self.process = None
                if process.catalog:
                    process.catalog.close()
            self.store.record(
                replace(
                    run,
                    state=TransferState.FAILED,
                    issue=Issue.TRANSFER_FAILED,
                    finished_at=datetime.now(UTC).isoformat(),
                )
            )
            raise
        return run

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
        if catalog is None or catalog.run_id != run_id:
            raise OperationError(Issue.TRANSFER_REVIEW)
        return catalog.page(query, offset)

    def poll(self) -> TransferRun | None:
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
                    prepared = prepare(self.remotes, run.profile)
                    if prepared.context != process.context:
                        raise OperationError(Issue.TRANSFER_REVIEW)
                except OperationError as exc:
                    # A successful dry-run is not execution authority when its
                    # final validation fails (including OAuth config writes).
                    # Return a durable terminal result so the UI cannot retain
                    # PREVIEWING after releasing this child's ownership.
                    run = replace(run, state=TransferState.FAILED, issue=exc.issue)
                else:
                    self.review = run, prepared, time.monotonic()
            self.store.record(run)
            self.process = None
            # Dry-runs can renew tokens too. Publish same-source readback before
            # the GUI offers another action; never authorize the old preview.
            self.configuration_view = self.configurations.reload()
        else:
            self.store.record(run)
        return run
