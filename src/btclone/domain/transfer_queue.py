"""Immutable transfer queue snapshots shared by the worker and native view."""

import hashlib
import json
from dataclasses import dataclass, replace
from enum import StrEnum

from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import Schedule, Trigger
from btclone.domain.transfers import (
    TransferKind,
    TransferProfile,
    TransferState,
    identity,
)

MAX_ENTRIES = 128


def source_key(binding: ConfigBinding | Schedule) -> str:
    """Bind the approved location, never a password, token or file revision."""
    location = (
        binding.profile.config_id
        if isinstance(binding, Schedule)
        else binding.config_id,
        binding.source,
        binding.path,
        binding.cwd,
        binding.location_context,
    )
    return hashlib.sha256(json.dumps(location).encode()).hexdigest()


class QueueState(StrEnum):
    WAITING = "waiting"
    HELD = "held"
    REVIEW = "review"
    RUNNING = "running"
    BLOCKED = "blocked"
    INTERRUPTED = "interrupted"


@dataclass(frozen=True)
class QueueEntry:
    entry_id: str
    profile: TransferProfile
    source_key: str
    temporary: bool
    state: QueueState = QueueState.WAITING
    issue: Issue = Issue.NONE
    trigger: Trigger | None = None

    def __post_init__(self) -> None:
        identity(self.entry_id)
        if (
            len(self.source_key) != 64
            or any(c not in "0123456789abcdef" for c in self.source_key)
            or (self.temporary and self.profile.kind == TransferKind.BISYNC)
            or (self.state == QueueState.REVIEW and not self.temporary)
            or (self.state == QueueState.BLOCKED) != (self.issue != Issue.NONE)
        ):
            raise ValueError("Invalid manual transfer")

    def require_source(self, binding: ConfigBinding) -> None:
        if self.profile.config_id != binding.config_id or self.source_key != source_key(
            binding
        ):
            raise OperationError(Issue.CONFIG_CONFLICT)


@dataclass(frozen=True)
class QueueResults:
    """Session totals survive missed UI updates without retaining individual jobs."""

    succeeded: int = 0
    failed: int = 0
    cancelled: int = 0

    def record(self, state: TransferState) -> QueueResults:
        return QueueResults(
            self.succeeded + int(state == TransferState.SUCCEEDED),
            self.failed + int(state == TransferState.FAILED),
            self.cancelled + int(state == TransferState.CANCELLED),
        )


@dataclass(frozen=True)
class QueueSnapshot:
    entries: tuple[QueueEntry, ...] = ()
    paused: bool = False
    revision: int = 0
    restored: bool = False
    capacity: int = 1
    # Worker-only decisions carried to the view, never persisted.
    blockers: tuple[tuple[str, str], ...] = ()
    results: QueueResults = QueueResults()
    last_completed_id: str = ""

    @property
    def manual(self) -> tuple[QueueEntry, ...]:
        """Only explicit user jobs belong in the durable manual queue."""
        return tuple(e for e in self.entries if e.trigger is None)

    @property
    def active_entries(self) -> tuple[QueueEntry, ...]:
        return tuple(e for e in self.entries if e.state == QueueState.RUNNING)

    @property
    def running(self) -> QueueEntry | None:
        return next((e for e in self.entries if e.state == QueueState.RUNNING), None)

    @property
    def next_entry(self) -> QueueEntry | None:
        return next(iter(self.eligible), None)

    @property
    def eligible(self) -> tuple[QueueEntry, ...]:
        if (self.paused and not self.restored) or len(
            self.active_entries
        ) >= self.capacity:
            return ()
        return tuple(
            e
            for e in self.entries
            if e.state == QueueState.WAITING
            and (not self.restored or e.trigger is not None)
        )

    def update(
        self,
        entry: QueueEntry,
        replacement: QueueEntry | None,
        position: int | None = None,
    ) -> QueueSnapshot:
        """Apply an identity-bound edit without letting a stale menu affect another row."""
        entries = list(self.entries)
        if entry not in entries:
            raise OperationError(Issue.QUEUE_CHANGED)
        index = entries.index(entry)
        entries.pop(index)
        if replacement is not None:
            entries.insert(index if position is None else position, replacement)
        blockers = tuple(
            (job, owner)
            for job, owner in self.blockers
            if entry.entry_id not in (job, owner)
        )
        if entry.state == QueueState.WAITING and (
            not replacement or replacement.state != QueueState.RUNNING
        ):
            # A reordered or withdrawn writer can unblock downstream readers.
            blockers = ()
        return replace(self, entries=tuple(entries), blockers=blockers)
