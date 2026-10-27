"""Bounded, nonpersistent observations from an owned mount's authenticated RC."""

import math
from dataclasses import dataclass
from typing import Any, cast

from btclone.domain.models import Issue, OperationError


@dataclass(frozen=True)
class QueueEntry:
    name: str
    size: int
    tries: int
    expiry: float
    uploading: bool


@dataclass(frozen=True)
class VfsDiagnostics:
    checked_at: str
    routes: frozenset[str] | None = None
    queue: tuple[QueueEntry, ...] | None = None
    bytes_used: int | None = None
    files: int | None = None
    out_of_space: bool | None = None
    features: tuple[tuple[str, bool], ...] | None = None
    issue: Issue = Issue.NONE


def count(value: Any) -> int | None:
    return value if type(value) is int and 0 <= value <= 2**63 - 1 else None


def queue_entries(raw: dict[str, Any]) -> tuple[QueueEntry, ...] | None:
    """Absent queue is unknown, including the empty object returned in cache-off."""
    values = raw.get("queue")
    if values is None:
        return None
    if not isinstance(values, list) or len(cast(list[Any], values)) > 4096:
        raise OperationError(Issue.RC)
    entries: list[QueueEntry] = []
    for value in cast(list[Any], values):
        if not isinstance(value, dict):
            raise OperationError(Issue.RC)
        item = cast(dict[str, Any], value)
        name = item.get("name")
        size, tries = count(item.get("size")), count(item.get("tries"))
        expiry, uploading = item.get("expiry"), item.get("uploading")
        if (
            not isinstance(name, str)
            or not name
            or len(name) > 4096
            or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in name)
            or size is None
            or tries is None
            or not isinstance(expiry, (float, int))
            or type(expiry) is bool
            or not math.isfinite(expiry)
            or abs(expiry) > 2**63 - 1
            or type(uploading) is not bool
        ):
            raise OperationError(Issue.RC)
        entries.append(QueueEntry(name, size, tries, float(expiry), uploading))
    return tuple(entries)
