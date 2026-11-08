"""Bounded nonsecret activity writes cannot hold the application worker hostage."""

import threading
import time
from collections import deque
from datetime import UTC, datetime
from logging import Logger
from pathlib import Path

from btclone.domain.models import Issue
from btclone.infrastructure.activity import CODES, Activity, history, write_event


class OperationActivity:
    """Retain 200 events and write at most 20 per batch on one daemon writer.

    Only nonsecret Activity values cross to the writer. Filesystem/logging calls
    never hold the state lock. A stalled OS write cannot block result delivery,
    subsequent application work or shutdown. Uncertain writes remain retryable;
    overflow retains older evidence and a session-long storage warning.
    """

    def __init__(self, logger: Logger) -> None:
        self.logger = logger
        self._pending: deque[Activity] = deque()
        self._due = 0.0
        self._overflow = False
        self._writing = False
        self._issue = Issue.NONE
        self._lock = threading.Lock()
        self._writer: threading.Thread | None = None

    @property
    def retry_ready(self) -> bool:
        with self._lock:
            return (
                bool(self._pending)
                and not self._writing
                and time.monotonic() >= self._due
            )

    @property
    def issue(self) -> Issue:
        """Nonblocking snapshot; an in-progress write alone is not a failure."""
        with self._lock:
            return self._issue

    def append(self, code: str, issue: Issue) -> Activity:
        """Return an operation event even when only its GUI history can retain it."""
        event = Activity(datetime.now(UTC), code, issue)
        self._enqueue(event)
        return event

    def try_append(self, code: str, issue: Issue) -> Activity | None:
        """Admit a transition or let its observer retry without advancing state."""
        event = Activity(datetime.now(UTC), code, issue)
        return event if self._enqueue(event) else None

    def _enqueue(self, event: Activity) -> bool:
        if event.code not in CODES:
            raise ValueError("Unknown activity code")
        with self._lock:
            if len(self._pending) < 200:
                self._pending.append(event)
                return True
            self._overflow = True
            self._issue = Issue.ACTIVITY_STORAGE
            return False

    def _claim(self) -> bool:
        if self._writing or not self._pending or time.monotonic() < self._due:
            return False
        self._writing = True
        return True

    def flush_async(self) -> None:
        """Start at most one logging batch; never wait for a file or handler lock."""
        with self._lock:
            if not self._claim():
                return
            try:
                writer = threading.Thread(
                    target=self._flush_claimed, name="activity-writer", daemon=True
                )
                writer.start()
            except Exception:
                self._writing = False
                self._due = time.monotonic() + 5
                self._issue = Issue.ACTIVITY_STORAGE
            else:
                self._writer = writer

    def flush(self) -> Issue:
        """Synchronously flush a batch for isolated storage callers and tests."""
        with self._lock:
            claimed = self._claim()
        if claimed:
            self._flush_claimed()
        return self.issue

    def _flush_claimed(self) -> None:
        try:
            for _ in range(20):
                with self._lock:
                    if not self._pending:
                        break
                    event = self._pending[0]
                write_event(self.logger, event)
                with self._lock:
                    self._pending.popleft()
        except Exception:
            # No exception strings or replay of the original application action.
            with self._lock:
                self._due = time.monotonic() + 5
        finally:
            with self._lock:
                self._issue = (
                    Issue.ACTIVITY_STORAGE
                    if self._pending or self._overflow
                    else Issue.NONE
                )
                self._writing = False

    def close(self, timeout: float = 0.2) -> None:
        """Give ordinary writes a bounded grace period; never wait on stuck I/O."""
        self.flush_async()
        with self._lock:
            writer = self._writer
        if writer is not None:
            writer.join(timeout=timeout)

    def history(self, directory: Path) -> tuple[Activity, ...]:
        """Merge a snapshot of pending writes, without acquiring a handler lock."""
        with self._lock:
            pending = tuple(self._pending)
        return tuple(
            sorted(set((*history(directory), *pending)), key=lambda e: e.timestamp)[
                -200:
            ]
        )
