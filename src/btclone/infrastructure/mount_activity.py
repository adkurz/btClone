"""Worker-side, bounded Activity delivery for actionable mount observations."""

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from logging import Logger

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountState
from btclone.infrastructure.activity import Activity, record


@dataclass(frozen=True)
class MountActivityResult:
    """Persisted events plus a safe, nonmodal logging status for GUI delivery."""

    events: tuple[Activity, ...]
    issue: Issue = Issue.NONE


class MountActivity:
    """Coalesce repeated faults per profile, retaining a bounded write retry queue.

    Only the serialized worker observes/logs; the GUI receives immutable events.
    Names, targets, child output, counters and credentials never enter the log.
    A failed persistence attempt must not discard the measured mount result.
    """

    def __init__(self, logger: Logger) -> None:
        self.logger = logger
        self._issues: dict[str, Issue] = {}
        self._pending: deque[tuple[str, Issue]] = deque()
        self._overflow = False

    @property
    def pending(self) -> bool:
        """Keep log retries running even after the last owned process exits."""
        return bool(self._pending) or self._overflow

    def observe(self, observations: Sequence[MountObservation]) -> MountActivityResult:
        """Record new faults/recovery and retry queued writes without modifying mounts."""
        identities = {item.profile_id for item in observations}
        self._issues = {
            key: issue for key, issue in self._issues.items() if key in identities
        }
        issue = Issue.NONE
        self._overflow = False
        for item in observations:
            current = item.issue
            if current == Issue.NONE:
                if item.state in {MountState.DEGRADED, MountState.FAILED}:
                    current = Issue.MOUNT_START
                elif item.writes.failed:
                    current = Issue.MOUNT_WRITES
            previous = self._issues.get(item.profile_id, Issue.NONE)
            if current == previous:
                continue
            if current == Issue.NONE and not (
                item.state == MountState.MOUNTED
                and item.ready
                and item.writes.failed == 0
            ):
                # Stopping or unknown counters do not prove a fault recovered.
                continue
            # A successful measured counter read can restore status even when
            # an optional polling-capability query is unsupported (rc=False).
            if len(self._pending) >= 200:
                # Never silently evict a failed write to make room. Keep the
                # prior state so the latest transition can be retried later.
                issue = Issue.ACTIVITY_STORAGE
                self._overflow = True
                continue
            code = "mount_attention" if current != Issue.NONE else "mount_restored"
            self._pending.append((code, current))
            self._issues[item.profile_id] = current
        events: list[Activity] = []
        while self._pending:
            code, current = self._pending[0]
            try:
                events.append(record(self.logger, code, current))
            except OSError:
                issue = Issue.ACTIVITY_STORAGE
                break
            self._pending.popleft()
        return MountActivityResult(tuple(events), issue)
