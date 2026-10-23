"""Worker-owned log retries never replay or reclassify an application operation."""

import time
from collections import deque
from datetime import UTC, datetime
from logging import Logger
from pathlib import Path

from btclone.domain.models import Issue
from btclone.infrastructure.activity import CODES, Activity, history, write_event


class OperationActivity:
    """Keep at most 200 safe events; retry at most 20 writes per worker turn.

    A failed write waits five seconds before retry. Overflow preserves the queued
    entries and a session-long warning rather than silently evicting evidence.
    GUI reads only retry readiness; all queue changes and file I/O use the worker.
    """

    def __init__(self, logger: Logger) -> None:
        self.logger = logger
        self._pending: deque[Activity] = deque()
        self._due = 0.0
        self._overflow = False

    @property
    def retry_ready(self) -> bool:
        return bool(self._pending) and time.monotonic() >= self._due

    def append(self, code: str, issue: Issue) -> Activity:
        """Return the real outcome for immediate in-memory review, even on full disk."""
        if code not in CODES:
            raise ValueError("Unknown activity code")
        event = Activity(datetime.now(UTC), code, issue)
        if len(self._pending) < 200:
            self._pending.append(event)
        else:
            self._overflow = True
        return event

    def flush(self) -> Issue:
        """Retry logging only; retain an uncertain write instead of replaying work."""
        if self.retry_ready:
            for _ in range(20):
                if not self._pending:
                    break
                try:
                    write_event(self.logger, self._pending[0])
                except Exception:
                    # Even a handler fault outside handleError must not replace
                    # a completed operation. Report only the safe storage code.
                    self._due = time.monotonic() + 5
                    break
                self._pending.popleft()
        return Issue.ACTIVITY_STORAGE if self._pending or self._overflow else Issue.NONE

    def history(self, directory: Path) -> tuple[Activity, ...]:
        """A deliberate reload must not discard events still awaiting persistence."""
        return tuple(
            sorted(
                set((*history(directory), *self._pending)), key=lambda e: e.timestamp
            )[-200:]
        )
