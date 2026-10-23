"""A bounded durable activity stream accepts safe codes only, never raw output."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from logging import INFO, Logger
from logging.handlers import RotatingFileHandler
from pathlib import Path

from btclone.domain.models import Issue
from btclone.infrastructure.paths import verify_leaf


class DurableHandler(RotatingFileHandler):
    """Logging errors must reach the worker instead of disappearing into stderr."""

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
