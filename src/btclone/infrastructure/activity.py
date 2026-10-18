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
    if code not in {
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
    }:
        raise ValueError("Unknown activity code")
    event = Activity(datetime.now(UTC), code, issue)
    logger.info(
        json.dumps(
            {"time": event.timestamp.isoformat(), "code": code, "issue": issue.value}
        )
    )
    return event


def history(directory: Path) -> tuple[Activity, ...]:
    """Read bounded records, validating fields instead of presenting arbitrary log text."""
    from collections import deque

    events: deque[Activity] = deque(maxlen=200)
    path = directory / "activity.jsonl"
    if not path.exists():
        return ()
    with path.open("rb") as stream:
        data = stream.read(256 * 1024)
    for line in data.splitlines()[-200:]:
        try:
            item = json.loads(line)
            if item["code"] not in {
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
            }:
                continue
            events.append(
                Activity(
                    datetime.fromisoformat(item["time"]),
                    item["code"],
                    Issue(item["issue"]),
                )
            )
        except ValueError, KeyError, TypeError:
            continue
    return tuple(events)
