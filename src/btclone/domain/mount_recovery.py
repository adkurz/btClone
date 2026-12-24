"""Bounded, nonsecret retry policy. A healthy poll never resets the budget."""

import math
from dataclasses import dataclass

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountObservation, MountState

MAX_ATTEMPTS = 5
MAX_DELAY = 300
RC_GRACE_SECONDS = 10


def rc_grace_deadline(
    previous: MountObservation | None, pid: int | None, now: float
) -> float | None:
    """Start once after verified readiness. Only a fresh sample can end the wait."""
    if previous is None or pid is None or previous.pid != pid:
        return None
    if previous.state == MountState.MOUNTED and previous.ready:
        return now + RC_GRACE_SECONDS
    deadline = previous.rc_grace_until
    if previous.rc_grace_active and deadline is not None and now < deadline:
        return deadline
    return None


@dataclass(frozen=True)
class RecoveryPolicy:
    desired: bool = False
    automatic: bool = False
    attempts: int = 0
    due: float = 0
    issue: Issue = Issue.NONE

    def __post_init__(self) -> None:
        if (
            type(self.desired) is not bool
            or type(self.automatic) is not bool
            or type(self.attempts) is not int
            or not 0 <= self.attempts <= MAX_ATTEMPTS
            or type(self.due) not in (int, float)
            or not math.isfinite(self.due)
            or not 0 <= self.due <= 32503680000
            or type(self.issue) is not Issue
        ):
            raise OperationError(Issue.STATE_STORAGE)


def retry_delay(attempt: int, jitter: float) -> float:
    """Five bounded delays, with independently sampled positive jitter."""
    if not 1 <= attempt <= MAX_ATTEMPTS or not 0 <= jitter <= 1:
        raise ValueError("invalid retry policy")
    return float(min(MAX_DELAY, 5 * 2 ** (attempt - 1) * (1 + jitter / 4)))
