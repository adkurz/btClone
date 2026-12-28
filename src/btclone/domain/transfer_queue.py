"""Immutable transfer queue snapshots shared by the worker and native view."""

import hashlib
import json
from dataclasses import dataclass, replace
from enum import StrEnum

from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import Schedule, Trigger
from btclone.domain.transfers import TransferKind, TransferProfile, identity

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
class QueueSnapshot:
    entries: tuple[QueueEntry, ...] = ()
    paused: bool = False
    pause_on_error: bool = False
    auto_resume: bool = False
    revision: int = 0
    restored: bool = False

    @property
    def manual(self) -> tuple[QueueEntry, ...]:
        """Only explicit user jobs belong in the durable manual queue."""
        return tuple(e for e in self.entries if e.trigger is None)

    @property
    def running(self) -> QueueEntry | None:
        return next((e for e in self.entries if e.state == QueueState.RUNNING), None)

    @property
    def next_entry(self) -> QueueEntry | None:
        if (self.paused and not self.restored) or self.running:
            return None
        return next(
            (
                e
                for e in self.entries
                if e.state == QueueState.WAITING
                and (not self.restored or e.trigger is not None)
            ),
            None,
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
        return replace(self, entries=tuple(entries))
