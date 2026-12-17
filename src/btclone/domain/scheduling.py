"""Persistent trigger rules; UTC occurrence identities prevent DST duplicates."""

import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol

from btclone.domain.configuration import ConfigBinding, ConfigSourceMode
from btclone.domain.models import Issue
from btclone.domain.transfers import TransferProfile, identity, text


class Trigger(StrEnum):
    INTERVAL = "interval"
    DAILY = "daily"
    LOGIN = "login"
    SUCCESS = "success"


class ScheduleState(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    PAUSED = "paused"


class OccurrenceState(StrEnum):
    PREVIEW = "preview"
    RUNNING = "running"
    REVIEW = "review"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


def utc(value: str) -> datetime:
    """Accept canonical UTC only; persisted comparisons must be unambiguous."""
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() != timedelta(0):
        raise ValueError("Expected UTC time")
    return stamp.astimezone(UTC)


class LocalClock(Protocol):
    """One immutable snapshot of the operating system's local clock rules."""

    @property
    def key(self) -> str: ...

    def local(self, value: datetime) -> datetime:
        """Convert an aware UTC instant to a naive local wall time."""
        ...

    def candidates(self, wall: datetime) -> tuple[datetime, ...]:
        """Return sorted UTC instants; gaps have none, repeated times have two."""
        ...


@dataclass(frozen=True)
class Schedule:
    profile: TransferProfile
    source: ConfigSourceMode
    path: str
    cwd: str
    location_context: tuple[tuple[str, str], ...]
    trigger: Trigger = Trigger.INTERVAL
    interval_s: int = 3600
    local_time: str = "09:00"
    clock_key: str = ""
    after_profile: str = ""
    state: ScheduleState = ScheduleState.DISABLED
    next_at: str = ""
    issue: Issue = Issue.NONE
    event_run: str = ""
    last_event: str = ""
    approval_revision: str = ""
    deferred_login: str = ""

    def __post_init__(self) -> None:
        from pathlib import Path

        if (
            type(self.profile) is not TransferProfile
            or type(self.trigger) is not Trigger
            or type(self.source) is not ConfigSourceMode
            or type(self.state) is not ScheduleState
            or type(self.issue) is not Issue
            or type(self.interval_s) is not int
            or not 60 <= self.interval_s <= 31536000
            or not Path(self.path).is_absolute()
            or not Path(self.cwd).is_absolute()
        ):
            raise ValueError("Invalid schedule")
        text(self.path)
        text(self.cwd)
        allowed = {
            "USERPROFILE",
            "HOME",
            "HOMEDRIVE",
            "HOMEPATH",
            "APPDATA",
            "LOCALAPPDATA",
            "XDG_CONFIG_HOME",
            "RCLONE_CONFIG",
        }
        if (
            type(self.location_context) is not tuple
            or len(self.location_context) > len(allowed)
            or len({key for key, _ in self.location_context})
            != len(self.location_context)
            or any(key not in allowed for key, _ in self.location_context)
        ):
            raise ValueError("Invalid location context")
        for key, value in self.location_context:
            text(key, 32)
            text(value, 32768, empty=True)
        text(self.clock_key, 128, empty=True)
        if type(self.deferred_login) is not str:
            raise ValueError("Invalid login identity")
        text("login:" + self.deferred_login, 160)
        if type(self.approval_revision) is not str or (
            self.approval_revision
            and re.fullmatch(r"[0-9a-f]{64}", self.approval_revision) is None
        ):
            raise ValueError("Invalid schedule approval revision")
        parts = self.local_time.split(":")
        if (
            len(parts) != 2
            or any(len(p) != 2 or not p.isascii() or not p.isdigit() for p in parts)
            or not 0 <= int(parts[0]) <= 23
            or not 0 <= int(parts[1]) <= 59
        ):
            raise ValueError("Invalid time")
        if self.after_profile:
            identity(self.after_profile)
        if self.trigger == Trigger.SUCCESS and (
            not self.after_profile or self.after_profile == self.profile.profile_id
        ):
            raise ValueError("Invalid predecessor")
        if self.next_at:
            utc(self.next_at)
        for event in (self.event_run, self.last_event):
            if event:
                identity(event)

    @property
    def schedule_id(self) -> str:
        return self.profile.profile_id

    def matches_binding(self, binding: ConfigBinding) -> bool:
        """Save and dispatch require the exact source approved for this profile."""
        return (
            self.profile.config_id == binding.config_id
            and self.path == binding.path
            and self.cwd == binding.cwd
            and self.source == binding.source
            and self.location_context == binding.location_context
        )

    def activation_draft(self, binding: ConfigBinding) -> Schedule | None:
        """Offer a changed selection of the same file for explicit approval only."""
        if (
            self.profile.config_id != binding.config_id
            or self.path.casefold() != binding.path.casefold()
            or self.matches_binding(binding)
        ):
            return None
        return replace(
            self,
            source=binding.source,
            path=binding.path,
            cwd=binding.cwd,
            location_context=binding.location_context,
            state=ScheduleState.DISABLED,
            next_at="",
            event_run="",
        )

    def following(self, now: datetime, clock: LocalClock | None = None) -> str:
        """Skip missed intervals, spring gaps and the second fall-back occurrence.

        Daily schedules use the earliest UTC candidate. A nonexistent wall time
        is skipped for that day; a repeated wall time runs once. No catch-up loop
        launches children.
        """
        if now.tzinfo is None:
            raise ValueError("Expected aware time")
        now = now.astimezone(UTC)
        if self.trigger == Trigger.INTERVAL:
            return (now + timedelta(seconds=self.interval_s)).isoformat()
        if self.trigger != Trigger.DAILY:
            return ""
        if clock is None:
            raise ValueError("Daily schedules require local clock rules")
        hour, minute = map(int, self.local_time.split(":"))
        day = clock.local(now).date()
        for offset in range(3):
            wall = datetime.combine(day + timedelta(days=offset), datetime.min.time())
            wall = wall.replace(hour=hour, minute=minute)
            candidates = clock.candidates(wall)
            if candidates and candidates[0] > now:
                return candidates[0].isoformat()
        raise ValueError("No valid daily occurrence")


@dataclass(frozen=True)
class Occurrence:
    schedule_id: str
    key: str
    started_at: str
    state: OccurrenceState
    run_id: str = ""
    issue: Issue = Issue.NONE

    def __post_init__(self) -> None:
        identity(self.schedule_id)
        text(self.key, 160)
        utc(self.started_at)
        if self.run_id:
            identity(self.run_id)
        if type(self.state) is not OccurrenceState or type(self.issue) is not Issue:
            raise ValueError("Invalid occurrence")
