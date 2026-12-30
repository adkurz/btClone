"""Worker-only transfer queue. TransferService remains the sole process owner."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from uuid import uuid4

from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import (
    Issue,
    OperationError,
    QueuePreferences,
    TransferLimits,
)
from btclone.domain.transfer_queue import (
    MAX_ENTRIES,
    QueueEntry,
    QueueSnapshot,
    QueueState,
    source_key,
)
from btclone.domain.transfers import TransferProfile, TransferRun, TransferState
from btclone.infrastructure.transfer_queue_store import TransferQueueStore

if TYPE_CHECKING:
    from btclone.application.transfers import TransferService


@dataclass(frozen=True)
class _FailedClaim:
    entry: QueueEntry
    position: int
    issue: Issue
    # A later poll may be delivering an unrelated parallel child's result.
    pending: TransferRun | None


class TransferQueue:
    def __init__(
        self,
        service: TransferService,
        preferences: QueuePreferences | None = None,
    ) -> None:
        self.service = service
        # Recovery can finish a failed job before the UI is constructed.
        self.preferences = preferences or QueuePreferences()
        self.store = TransferQueueStore(service.store)
        self.snapshot = self.store.load()
        self.limits = self.requested = TransferLimits()
        self._failed_claim: _FailedClaim | None = None
        for current in self.snapshot.active_entries:
            # Even a crash after the claim but before recording a run must
            # never turn a possibly destructive job back into a waiting job.
            completed = service.store.history_run(current.entry_id)
            if completed and completed.state in {
                TransferState.SUCCEEDED,
                TransferState.FAILED,
                TransferState.CANCELLED,
            }:
                self.finish(completed, recovery=True)
            else:
                stopped = replace(current, state=QueueState.INTERRUPTED)
                self._save(
                    replace(
                        self.snapshot.update(
                            current, stopped, len(self.snapshot.active_entries) - 1
                        ),
                        paused=True,
                    )
                )
        if (
            self.snapshot.entries
            and not self.preferences.auto_resume
            and not self.snapshot.paused
        ):
            # Only an explicit pause (or an uncertain launch) stops schedules.
            self.snapshot = replace(self.snapshot, paused=True, restored=True)

    def configure(
        self, limits: TransferLimits, preferences: QueuePreferences | None = None
    ) -> None:
        """Apply policy immediately and drain old allocations before changing limits."""
        if preferences is not None:
            self.preferences = preferences
        self.requested = limits
        if not self.service.active():
            self.limits = limits
            self.snapshot = replace(self.snapshot, capacity=limits.slots)

    def has_slot(self) -> bool:
        if self._failed_claim:
            return False
        if not self.service.active():
            if self.requested != self.limits:
                self.configure(self.requested)
            return len(self.snapshot.active_entries) < self.limits.slots
        return (
            self.limits.slots > 1
            and self.limits == self.requested
            and len(self.snapshot.active_entries) < self.limits.slots
            and self.service.can_join()
        )

    def candidate(self) -> QueueEntry | None:
        """Choose the first non-conflicting job without claiming a trigger."""
        if not self.has_slot():
            return None
        candidates = self.snapshot.eligible
        if not candidates or not self.service.active():
            return next(iter(candidates), None)
        entry, blockers = self.service.choose_job(candidates, self.snapshot.blockers)
        if entry and blockers:
            # Reconsider the entire order before spending a manual or scheduled
            # claim. Either the reader or an earlier writer may have moved.
            entry, blockers = self.service.choose_job(candidates, ())
        self.snapshot = replace(self.snapshot, blockers=blockers)
        return entry

    def predecessors(self, entry: QueueEntry) -> tuple[TransferProfile, ...]:
        """Capture earlier eligible jobs before a claim moves the selected row."""
        eligible = self.snapshot.eligible
        return tuple(e.profile for e in eligible[: eligible.index(entry)])

    def _save(self, updated: QueueSnapshot) -> QueueSnapshot:
        if updated.restored and not updated.manual:
            updated = replace(updated, paused=False, restored=False)
        self.snapshot = self.store.save(self.snapshot, updated)
        return self.snapshot

    def add(
        self, profile: TransferProfile, binding: ConfigBinding, *, draft: bool = False
    ) -> QueueSnapshot:
        """A temporary draft has no launch authority until its dry-run is reviewed."""
        if binding.config_id != profile.config_id:
            raise OperationError(Issue.CONFIG_CONFLICT)
        if not draft and self.service.profile(profile.profile_id) != profile:
            raise OperationError(Issue.QUEUE_CHANGED)
        entry = QueueEntry(
            str(uuid4()),
            profile,
            source_key(binding),
            draft,
            QueueState.REVIEW if draft else QueueState.WAITING,
        )
        return self._append(entry)

    def add_profiles(
        self, profiles: tuple[TransferProfile, ...], binding: ConfigBinding
    ) -> QueueSnapshot:
        """Validate one selection, then commit all snapshots in display order."""
        if not profiles or len(self.snapshot.manual) + len(profiles) > MAX_ENTRIES:
            raise OperationError(Issue.QUEUE_FULL)
        saved = {p.profile_id: p for p in self.service.profiles()}
        if any(p.config_id != binding.config_id for p in profiles):
            raise OperationError(Issue.CONFIG_CONFLICT)
        if any(saved.get(p.profile_id) != p for p in profiles):
            raise OperationError(Issue.QUEUE_CHANGED)
        location = source_key(binding)
        entries = tuple(QueueEntry(str(uuid4()), p, location, False) for p in profiles)
        return self._save(
            replace(self.snapshot, entries=self.snapshot.entries + entries)
        )

    def repeat(self, run: TransferRun, binding: ConfigBinding) -> QueueSnapshot:
        """Never inherit preview consent, schedule authority or one-off flags."""
        if not repeatable(run) or self.service.store.history_run(run.run_id) != run:
            raise OperationError(Issue.QUEUE_CHANGED)
        if run.config_path and run.config_path != binding.path:
            raise OperationError(Issue.CONFIG_CONFLICT)
        profile = run.profile
        if run.temporary:
            profile = replace(profile, profile_id=str(uuid4()))
        return self.add(profile, binding, draft=run.temporary)

    def _append(self, entry: QueueEntry) -> QueueSnapshot:
        if len(self.snapshot.manual) >= MAX_ENTRIES:
            raise OperationError(Issue.QUEUE_FULL)
        return self._save(
            replace(self.snapshot, entries=(*self.snapshot.entries, entry))
        )

    def approve(self, run_id: str, draft: QueueEntry | None = None) -> QueueSnapshot:
        """Consume one complete preview without converting a resync into a regular job."""
        service = self.service
        review = service.review
        try:
            catalog = service.preview_catalog
            if (
                not review
                or review[0].run_id != run_id
                or review[0].bisync_resync
                or not catalog
                or catalog.run_id != run_id
                or not catalog.complete
                or catalog.closed
            ):
                raise OperationError(Issue.TRANSFER_REVIEW)
            run, prepared, _ = review
            run.require_review()
            binding = prepared.context.binding
            if not run.temporary:
                if draft is not None:
                    raise OperationError(Issue.QUEUE_CHANGED)
                return self.add(run.profile, binding)
            if draft is None:
                return self._append(
                    QueueEntry(str(uuid4()), run.profile, source_key(binding), True)
                )
            if draft.state != QueueState.REVIEW or draft.profile != run.profile:
                raise OperationError(Issue.QUEUE_CHANGED)
            draft.require_source(binding)
            return self._save(
                self.snapshot.update(draft, replace(draft, state=QueueState.WAITING))
            )
        finally:
            service.revoke_review(run_id)

    def change(
        self, action: str, entry: QueueEntry | None = None, *, enabled: bool = False
    ) -> QueueSnapshot:
        """Apply controls to pending items only, even when a launch raced the menu."""
        self.retry_failed_claim()
        queue = self.snapshot
        if action == "pause":
            return self._save(replace(queue, paused=enabled, restored=False))
        if action == "clear":
            return self._save(
                replace(
                    queue,
                    entries=tuple(
                        e
                        for e in queue.entries
                        if e.trigger or e.state == QueueState.RUNNING
                    ),
                )
            )
        if not entry or entry not in queue.entries or entry.state == QueueState.RUNNING:
            raise OperationError(Issue.QUEUE_CHANGED)
        if entry.trigger and action in {"remove", "hold", "release"}:
            raise OperationError(Issue.QUEUE_CHANGED)
        if action == "remove":
            return self._save(queue.update(entry, None))
        if action == "hold" and entry.state == QueueState.WAITING:
            return self._save(
                queue.update(entry, replace(entry, state=QueueState.HELD))
            )
        if action == "release" and entry.state in {QueueState.HELD, QueueState.BLOCKED}:
            return self._save(
                queue.update(
                    entry, replace(entry, state=QueueState.WAITING, issue=Issue.NONE)
                )
            )
        index = queue.entries.index(entry)
        first, last = len(queue.active_entries), len(queue.entries) - 1
        targets = {"up": index - 1, "down": index + 1, "first": first, "last": last}
        if action not in targets or not first <= targets[action] <= last:
            raise OperationError(Issue.QUEUE_CHANGED)
        return self._save(queue.update(entry, entry, targets[action]))

    def dispatch(self) -> TransferRun | None:
        """Claim before any launch. Caller holds the same exit gate as the scheduler."""
        entry = self.candidate()
        return self.launch(entry) if entry else None

    def launch(self, entry: QueueEntry) -> TransferRun | None:
        """Consume the worker's selection under the same dispatch reservation."""
        service = self.service
        if (
            self._failed_claim
            or entry not in self.snapshot.eligible
            or entry.trigger is not None
            or service.review
            or service.completed
            or service.cancel.is_set()
        ):
            return None
        predecessors = self.predecessors(entry)
        position = self.snapshot.entries.index(entry)
        active = replace(entry, state=QueueState.RUNNING)
        self._save(
            self.snapshot.update(entry, active, len(self.snapshot.active_entries))
        )
        try:
            return service.start_queued(active, predecessors=predecessors)
        except Exception as exc:
            if not service.active() or not service.owns(active.entry_id):
                issue = (
                    exc.issue if isinstance(exc, OperationError) else Issue.UNEXPECTED
                )
                # Keep the exact claim until both history lookup and queue
                # settlement succeed. No child remains to deliver a completion.
                self._failed_claim = _FailedClaim(
                    active, position, issue, service.completed
                )
                self._settle_failed_claim(self._failed_claim, retry=False)
            raise

    def retry_failed_claim(self) -> None:
        """Retry persistence only, never the transfer that failed to start."""
        if self._failed_claim:
            self._settle_failed_claim(self._failed_claim, retry=True)

    def _settle_failed_claim(self, claim: _FailedClaim, *, retry: bool) -> None:
        active, issue = claim.entry, claim.issue
        run = self.service.store.history_run(active.entry_id)
        if run and not run.state.active:
            self.finish(run, pause=retry)
        else:
            blocked = (
                replace(active, state=QueueState.INTERRUPTED)
                if run
                else replace(active, state=QueueState.BLOCKED, issue=issue)
            )
            # Keep the original order behind any writer skipped at admission.
            self._save(
                replace(
                    self.snapshot.update(active, blocked, claim.position),
                    paused=retry
                    or self.preferences.pause_on_error
                    or run is not None
                    or issue == Issue.STATE_STORAGE,
                )
            )
            pending = claim.pending
            if run is None or (pending and pending.run_id == active.entry_id):
                self.record_launch_failure(issue, pending)
        self._failed_claim = None

    def record_launch_failure(self, issue: Issue, pending: TransferRun | None) -> None:
        """Count a resolved attempt with no running row left for poll to retire."""
        state = (
            TransferState.CANCELLED
            if issue == Issue.CANCELLED
            else TransferState.FAILED
        )
        # A failed history write can leave a terminal result for poll to retry.
        # It belongs to this attempt even if preflight generated a separate ID.
        if issue != Issue.STATE_STORAGE:
            pending = None
        self.snapshot = replace(
            self.snapshot,
            results=self.snapshot.results.record(pending.state if pending else state),
            last_completed_id=pending.run_id
            if pending
            else self.snapshot.last_completed_id,
        )

    def finish(
        self, run: TransferRun, *, recovery: bool = False, pause: bool = False
    ) -> None:
        """Retire only a matching terminal result, including scheduled runs."""
        active = next(
            (e for e in self.snapshot.active_entries if e.entry_id == run.run_id), None
        )
        if active and not run.state.active:
            pause_for_failure = pause or (
                self.preferences.pause_on_error and run.state == TransferState.FAILED
            )
            updated = self.snapshot.update(active, None)
            if not recovery:
                updated = replace(
                    updated,
                    results=updated.results.record(run.state),
                    last_completed_id=run.run_id,
                )
            if active.trigger and not pause_for_failure:
                self.snapshot = updated
            else:
                self._save(
                    replace(
                        updated,
                        paused=self.snapshot.paused or pause_for_failure,
                        restored=False,
                    )
                )


def repeatable(run: TransferRun) -> bool:
    """Legacy additions-only jobs and Bisync initializations require a new decision."""
    return not (
        run.preview
        or run.state.active
        or run.state == TransferState.REVIEW
        or run.bisync_resync
        or run.additions_only
    )
