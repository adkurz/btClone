"""A bounded durable activity stream accepts safe codes only, never raw output."""

import json
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from logging import INFO, Logger, LogRecord
from logging.handlers import RotatingFileHandler
from pathlib import Path

from btclone.domain.models import Issue
from btclone.infrastructure.paths import verify_leaf


class DurableHandler(RotatingFileHandler):
    """Logging errors must reach the worker instead of disappearing into stderr."""

    def __init__(
        self, filename: Path, *, maxBytes: int, backupCount: int, encoding: str
    ) -> None:
        self._write_gate = threading.RLock()
        super().__init__(
            filename, maxBytes=maxBytes, backupCount=backupCount, encoding=encoding
        )

    def handle(self, record: LogRecord) -> bool:
        """Fail busy peer writers safely instead of blocking the application worker.

        Do not hold Handler.lock across OS I/O: logging.shutdown acquires that
        lock at interpreter exit. The separate reentrant gate serializes emit,
        rotation and flushing, while allowing shutdown to skip a stalled writer.
        """
        filtered = self.filter(record)
        if not filtered:
            return False
        if isinstance(filtered, LogRecord):
            record = filtered
        if not self._write_gate.acquire(blocking=False):
            raise OSError("Activity writer is busy")
        try:
            self.emit(record)
        finally:
            self._write_gate.release()
        return True

    def flush(self) -> None:
        """Skip a peer's in-flight write; the owning writer flushes on completion."""
        if self._write_gate.acquire(blocking=False):
            try:
                if self.stream is not None:
                    self.stream.flush()
            finally:
                self._write_gate.release()

    def close(self) -> None:
        """Never wait for a stalled daemon writer, including logging.shutdown."""
        if self._write_gate.acquire(blocking=False):
            try:
                super().close()
            finally:
                self._write_gate.release()

    def handleError(self, record: object) -> None:
        raise OSError("Activity persistence failed")


@dataclass(frozen=True)
class Activity:
    timestamp: datetime
    code: str
    issue: Issue = Issue.NONE


CODES = frozenset(
    {
        "startup",
        "discovery",
        "selection",
        "preferences",
        "error",
        "catalog",
        "installation_review",
        "installation",
        "configuration",
        "mount",
        "mount_attention",
        "mount_restored",
        "login",
        "desktop",
        "transfer",
    }
)


def activity_logger(directory: Path) -> Logger:
    for name in ("activity.jsonl", "activity.jsonl.1", "activity.jsonl.2"):
        verify_leaf(directory / name)
    logger = Logger("btclone", INFO)
    handler = DurableHandler(
        directory / "activity.jsonl",
        maxBytes=256 * 1024,
        backupCount=2,
        encoding="utf-8",
    )
    logger.addHandler(handler)
    return logger


def record(logger: Logger, code: str, issue: Issue = Issue.NONE) -> Activity:
    event = Activity(datetime.now(UTC), code, issue)
    write_event(logger, event)
    return event


def write_event(logger: Logger, event: Activity) -> None:
    """Persist a safe event without changing its original observation time."""
    if event.code not in CODES:
        raise ValueError("Unknown activity code")
    logger.info(
        json.dumps(
            {
                "time": event.timestamp.isoformat(),
                "code": event.code,
                "issue": event.issue.value,
            }
        )
    )


def history(directory: Path) -> tuple[Activity, ...]:
    """Read bounded records, validating fields instead of presenting arbitrary log text."""
    from collections import deque

    events: deque[Activity] = deque(maxlen=200)
    for suffix in (".2", ".1", ""):
        path = directory / ("activity.jsonl" + suffix)
        verify_leaf(path)
        if not path.exists():
            continue
        with path.open("rb") as stream:
            data = stream.read(256 * 1024)
        for line in data.splitlines()[-200:]:
            try:
                item = json.loads(line)
                if item["code"] not in CODES:
                    continue
                timestamp = datetime.fromisoformat(item["time"])
                if timestamp.tzinfo is None:
                    continue
                events.append(Activity(timestamp, item["code"], Issue(item["issue"])))
            except ValueError, KeyError, TypeError:
                continue
    return tuple(events)
