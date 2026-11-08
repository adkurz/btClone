"""Coalesce measured mount transitions into the shared asynchronous Activity queue."""

from collections.abc import Sequence
from dataclasses import dataclass

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountState
from btclone.infrastructure.activity import Activity
from btclone.infrastructure.operation_activity import OperationActivity


@dataclass(frozen=True)
class MountActivityResult:
    """Newly queued events for immediate GUI delivery, independent of disk I/O."""

    events: tuple[Activity, ...]


class MountActivity:
    """Only the serialized worker observes transitions; the shared writer logs them.

    Names, targets, child output, counters and credentials never enter the queue.
    Advance a profile's last reported state only after queue admission, so a full
    queue preserves earlier evidence and retries the latest measured transition.
    """

    def __init__(self, activity: OperationActivity) -> None:
        self.activity = activity
        self._issues: dict[str, Issue] = {}
        self._overflow = False

    @property
    def pending(self) -> bool:
        """Retry unqueued transitions even after the last owned process exits."""
        return self._overflow

    def observe(self, observations: Sequence[MountObservation]) -> MountActivityResult:
        """Queue new faults/recovery without waiting for persistence or changing mounts."""
        identities = {item.profile_id for item in observations}
        self._issues = {
            key: issue for key, issue in self._issues.items() if key in identities
        }
        self._overflow = False
        events: list[Activity] = []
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
            # An optional unsupported polling query (rc=False) does not negate
            # successfully measured readiness and write counters.
            code = "mount_attention" if current != Issue.NONE else "mount_restored"
            event = self.activity.try_append(code, current)
            if event is None:
                self._overflow = True
                continue
            self._issues[item.profile_id] = current
            events.append(event)
        return MountActivityResult(tuple(events))
