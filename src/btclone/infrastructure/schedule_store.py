"""Independent nonsecret database; durable claims precede all scheduled children."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from btclone.domain.configuration import ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import (
    Occurrence,
    OccurrenceState,
    Schedule,
    ScheduleState,
    Trigger,
    utc,
)
from btclone.domain.transfers import TransferProfile
from btclone.infrastructure.paths import (
    create_state_file,
    prepare_directory,
    verify_leaf,
)
from btclone.infrastructure.schedule_migration import prepare_schema
from btclone.infrastructure.transfer_store import (
    PROFILE_EXTRA_BYTES,
    fits_payload,
    profile_from,
)


def encode(value: Schedule | Occurrence) -> str:
    payload = asdict(value)
    if isinstance(value, Schedule):
        # Keep the existing on-disk consent marker for older schedule readers.
        payload["automatic_run"] = value.state == ScheduleState.ENABLED
        if not value.deferred_login:
            del payload["deferred_login"]
    result = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    if isinstance(value, Schedule):
        if not fits_payload(result, value.profile, 262144):
            raise OperationError(Issue.STATE_STORAGE)
    elif len(result.encode("utf-8")) > 262144:
        raise OperationError(Issue.STATE_STORAGE)
    return result


def schedule_from(value: str) -> Schedule:
    try:
        if len(value) > 262144 + PROFILE_EXTRA_BYTES:
            raise ValueError("Oversized schedule")
        raw: dict[str, Any] = json.loads(value)
        # Keep the entered HH:MM, discard the old zone/deadline. The next idle
        # dispatch calculates a future occurrence under current Windows rules.
        if "timezone" in raw:
            zone = raw.pop("timezone")
            if type(zone) is not str or len(zone) > 128:
                raise ValueError("Invalid legacy timezone")
            ZoneInfo(zone)
            raw["clock_key"] = ""
            if raw["trigger"] == Trigger.DAILY:
                if raw["next_at"]:
                    utc(raw["next_at"])
                raw["next_at"] = ""
        # Missing consent, previews and the older additions-only mode must
        # never grant permission to overwrite, move or delete files.
        authorized = raw.pop("automatic_run", False)
        if type(authorized) is not bool:
            raise ValueError("Invalid automation flag")
        if "automatic_copy" in raw:
            if type(raw.pop("automatic_copy")) is not bool:
                raise ValueError("Invalid legacy automation flag")
            authorized = False
        raw["profile"] = profile_from(raw["profile"])
        if not fits_payload(value, raw["profile"], 262144):
            raise ValueError("Oversized schedule")
        raw["source"] = ConfigSourceMode(raw["source"])
        raw["trigger"] = Trigger(raw["trigger"])
        raw["state"] = ScheduleState(raw["state"])
        raw["issue"] = Issue(raw["issue"])
        raw["location_context"] = tuple(tuple(p) for p in raw["location_context"])
        schedule = Schedule(**raw)
        if schedule.state == ScheduleState.ENABLED and not authorized:
            return _paused(schedule, Issue.SCHEDULE_PREVIEW_ONLY)
        return schedule
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
        ZoneInfoNotFoundError,
    ) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def occurrence_from(value: str) -> Occurrence:
    try:
        if len(value) > 4096:
            raise ValueError("Oversized occurrence")
        raw: dict[str, Any] = json.loads(value)
        raw["state"] = OccurrenceState(raw["state"])
        raw["issue"] = Issue(raw["issue"])
        return Occurrence(**raw)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc


def _paused(schedule: Schedule, issue: Issue) -> Schedule:
    result = replace(schedule, state=ScheduleState.PAUSED, issue=issue)
    if issue in {Issue.SCHEDULE_PROFILE_CHANGED, Issue.SCHEDULE_PREVIEW_ONLY}:
        return replace(result, next_at="", event_run="")
    return result


def _advance_consumed_time(
    before: Schedule,
    after: Schedule,
    occurrence: Occurrence,
    history: tuple[str] | None,
) -> Schedule:
    """Move only the cursor for a previously claimed, now due UTC key."""
    if history is not None:
        previous = occurrence_from(history[0])
        if (previous.schedule_id, previous.key) != (
            occurrence.schedule_id,
            occurrence.key,
        ) or previous.state in {OccurrenceState.PREVIEW, OccurrenceState.RUNNING}:
            raise OperationError(Issue.STATE_STORAGE)
    if not after.next_at or not utc(after.next_at) > utc(occurrence.started_at) >= utc(
        before.next_at
    ):
        raise OperationError(Issue.STATE_STORAGE)
    return replace(before, next_at=after.next_at)


class ScheduleStore:
    """At most 128 schedules and 500 successful/review history entries.

    Time claims survive history pruning. Unresolved failures are retained.
    One global partial index excludes overlapping occurrences.
    Never open this store from the GUI thread.
    """

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "schedules.sqlite3"
        verify_leaf(self.path)
        if not self.path.exists():
            create_state_file(self.path)
        with self.connect() as db:
            prepare_schema(db, self.path)

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        db = None
        try:
            verify_leaf(self.path)
            db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=2)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db
        except (sqlite3.Error, OSError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        finally:
            if db is not None:
                db.close()

    def schedules(self) -> tuple[Schedule, ...]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id,value FROM schedules ORDER BY id LIMIT 129"
            ).fetchall()
        result = tuple(schedule_from(r[1]) for r in rows)
        if len(rows) > 128 or any(
            s.schedule_id != r[0] for s, r in zip(result, rows, strict=True)
        ):
            raise OperationError(Issue.STATE_STORAGE)
        return result

    def claimed_logins(self, login_key: str) -> set[str]:
        """Omit previously consumed logon triggers from the waiting list."""
        if not login_key:
            return set()
        with self.connect() as db:
            return {
                row[0]
                for row in db.execute(
                    "SELECT id FROM schedules WHERE EXISTS (SELECT 1 FROM occurrences WHERE schedule=schedules.id AND key=?) LIMIT 128",
                    ("login:" + login_key,),
                )
            }

    def save(self, schedule: Schedule) -> None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_idle(db, schedule.schedule_id)
            if (
                db.execute(
                    "SELECT count(*) FROM schedules WHERE id!=?",
                    (schedule.schedule_id,),
                ).fetchone()[0]
                >= 128
            ):
                raise OperationError(Issue.TRANSFER_BUSY)
            db.execute(
                "INSERT INTO schedules VALUES (?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value",
                (schedule.schedule_id, encode(schedule)),
            )

    def pending_event(self, schedule: Schedule, run_id: str) -> None:
        """Coalesce a new success while this event schedule is itself running."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM schedules WHERE id=?", (schedule.schedule_id,)
            ).fetchone()
            if (
                not row
                or schedule_from(row[0]) != schedule
                or schedule.trigger != Trigger.SUCCESS
                or not db.execute(
                    "SELECT 1 FROM occurrences WHERE schedule=? AND active=1",
                    (schedule.schedule_id,),
                ).fetchone()
            ):
                raise OperationError(Issue.STATE_STORAGE)
            db.execute(
                "UPDATE schedules SET value=? WHERE id=?",
                (encode(replace(schedule, event_run=run_id)), schedule.schedule_id),
            )

    def pause_changed_profile(self, profile: TransferProfile) -> None:
        """Revoke an enabled schedule's authority for a different profile."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM schedules WHERE id=?", (profile.profile_id,)
            ).fetchone()
            if row is None:
                return
            schedule = schedule_from(row[0])
            if schedule.schedule_id != profile.profile_id:
                raise OperationError(Issue.STATE_STORAGE)
            if schedule.state != ScheduleState.ENABLED or schedule.profile == profile:
                return
            self._require_idle(db, profile.profile_id)
            changed = db.execute(
                "UPDATE schedules SET value=? WHERE id=?",
                (
                    encode(_paused(schedule, Issue.SCHEDULE_PROFILE_CHANGED)),
                    profile.profile_id,
                ),
            )
            if changed.rowcount != 1:
                raise OperationError(Issue.STATE_STORAGE)

    @staticmethod
    def _require_idle(db: sqlite3.Connection, schedule_id: str) -> None:
        if db.execute(
            "SELECT 1 FROM occurrences WHERE schedule=? AND active=1", (schedule_id,)
        ).fetchone():
            raise OperationError(Issue.TRANSFER_BUSY)

    def remove(self, schedule_id: str) -> None:
        """Remove an idle schedule and its time claims, retaining occurrence history."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_idle(db, schedule_id)
            db.execute("DELETE FROM schedules WHERE id=?", (schedule_id,))

    def claim(
        self,
        before: Schedule,
        after: Schedule,
        occurrence: Occurrence,
        *,
        capacity: int = 1,
    ) -> bool:
        """Reserve a fresh launch, or advance a consumed time without replay.

        False can advance only an idle, unchanged time schedule's deadline.
        Busy/stale claims and duplicate login/event keys leave it untouched.
        """
        if (
            before.schedule_id != after.schedule_id
            or before.schedule_id != occurrence.schedule_id
            or occurrence.state
            not in {OccurrenceState.PREVIEW, OccurrenceState.RUNNING}
        ):
            raise OperationError(Issue.STATE_STORAGE)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM schedules WHERE id=?", (before.schedule_id,)
            ).fetchone()
            if (
                row is None
                or schedule_from(row[0]) != before
                or before.state != ScheduleState.ENABLED
            ):
                return False
            owners = db.execute(
                "SELECT schedule FROM occurrences WHERE active=1 LIMIT 9"
            ).fetchall()
            if (
                not 1 <= capacity <= 8
                or len(owners) >= capacity
                or (before.schedule_id,) in owners
            ):
                return False
            identity = (before.schedule_id, occurrence.key)
            history = db.execute(
                "SELECT value FROM occurrences WHERE schedule=? AND key=?", identity
            ).fetchone()
            time_key = occurrence.key.startswith("time:")
            consumed = history is not None or (
                time_key
                and db.execute(
                    "SELECT 1 FROM time_claims WHERE schedule=? AND key=?", identity
                ).fetchone()
                is not None
            )
            if consumed:
                if (
                    before.trigger not in {Trigger.INTERVAL, Trigger.DAILY}
                    or not before.next_at
                    or occurrence.key != "time:" + before.next_at
                ):
                    return False
                after = _advance_consumed_time(before, after, occurrence, history)
            else:
                if (
                    time_key
                    and db.execute(
                        "INSERT INTO time_claims (schedule,key) VALUES (?,?)", identity
                    ).rowcount
                    != 1
                ):
                    raise OperationError(Issue.STATE_STORAGE)
                inserted = db.execute(
                    "INSERT INTO occurrences VALUES (?,?,?,1)",
                    (*identity, encode(occurrence)),
                )
                if inserted.rowcount != 1:
                    raise OperationError(Issue.STATE_STORAGE)
            changed = db.execute(
                "UPDATE schedules SET value=? WHERE id=?",
                (encode(after), before.schedule_id),
            )
            if changed.rowcount != 1:
                raise OperationError(Issue.STATE_STORAGE)
        return not consumed

    def record(
        self, occurrence: Occurrence, *, pause_issue: Issue | None = None
    ) -> None:
        """Commit terminal history and required pause before releasing its claim.

        Non-success results always pause. A suspended supervisor may also pause
        a success. A failed transaction retains the active intent for startup
        recovery; never publish a terminal row before its pause is durable.
        Read the current schedule here so refreshed remote approval survives.
        """
        active = occurrence.state in {OccurrenceState.PREVIEW, OccurrenceState.RUNNING}
        if pause_issue is not None and (
            type(pause_issue) is not Issue or pause_issue == Issue.NONE or active
        ):
            raise OperationError(Issue.STATE_STORAGE)
        if not active and occurrence.state != OccurrenceState.SUCCEEDED:
            pause_issue = pause_issue or (
                occurrence.issue
                if occurrence.issue != Issue.NONE
                else Issue.TRANSFER_REVIEW
            )
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute(
                "UPDATE occurrences SET value=?,active=? WHERE schedule=? AND key=?",
                (
                    encode(occurrence),
                    int(active),
                    occurrence.schedule_id,
                    occurrence.key,
                ),
            )
            if changed.rowcount != 1:
                raise OperationError(Issue.STATE_STORAGE)
            if pause_issue is not None:
                row = db.execute(
                    "SELECT value FROM schedules WHERE id=?", (occurrence.schedule_id,)
                ).fetchone()
                if row is None:
                    raise OperationError(Issue.STATE_STORAGE)
                schedule = schedule_from(row[0])
                if schedule.schedule_id != occurrence.schedule_id:
                    raise OperationError(Issue.STATE_STORAGE)
                paused = db.execute(
                    "UPDATE schedules SET value=? WHERE id=?",
                    (
                        encode(_paused(schedule, pause_issue)),
                        occurrence.schedule_id,
                    ),
                )
                if paused.rowcount != 1:
                    raise OperationError(Issue.STATE_STORAGE)
            db.execute(
                "DELETE FROM occurrences WHERE active=0 AND json_extract(value,'$.state') IN ('succeeded','review') AND rowid NOT IN (SELECT rowid FROM occurrences ORDER BY rowid DESC LIMIT 500) AND key NOT LIKE 'login:%'"
            )

    def history(self, schedule_id: str | None = None) -> tuple[Occurrence, ...]:
        """Return the newest 200 retained occurrences for one schedule or overall."""
        with self.connect() as db:
            if schedule_id is None:
                rows = db.execute(
                    "SELECT schedule,key,value FROM occurrences ORDER BY rowid DESC LIMIT 200"
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT schedule,key,value FROM occurrences "
                    "WHERE schedule=? ORDER BY rowid DESC LIMIT 200",
                    (schedule_id,),
                ).fetchall()
        result = tuple(occurrence_from(r[2]) for r in rows)
        if any(
            (o.schedule_id, o.key) != (r[0], r[1])
            for o, r in zip(result, rows, strict=True)
        ):
            raise OperationError(Issue.STATE_STORAGE)
        return result

    def recover(self) -> None:
        """Startup-only: interrupted intent pauses its schedule, never repeats it."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT value,schedule,key FROM occurrences WHERE active=1 LIMIT 9"
            ).fetchall()
            if len(rows) > 8:
                raise OperationError(Issue.STATE_STORAGE)
            for row in rows:
                o = occurrence_from(row[0])
                if (o.schedule_id, o.key) != row[1:]:
                    raise OperationError(Issue.STATE_STORAGE)
                stopped = replace(
                    o, state=OccurrenceState.INTERRUPTED, issue=Issue.OUTCOME_UNKNOWN
                )
                db.execute(
                    "UPDATE occurrences SET value=?,active=0 WHERE schedule=? AND key=?",
                    (encode(stopped), o.schedule_id, o.key),
                )
                saved = db.execute(
                    "SELECT value FROM schedules WHERE id=?", (o.schedule_id,)
                ).fetchone()
                if saved is None:
                    raise OperationError(Issue.STATE_STORAGE)
                s = replace(
                    schedule_from(saved[0]),
                    state=ScheduleState.PAUSED,
                    issue=Issue.OUTCOME_UNKNOWN,
                )
                db.execute(
                    "UPDATE schedules SET value=? WHERE id=?",
                    (encode(s), o.schedule_id),
                )
            # A queued event is skipped after restart, never replayed from history.
            for identifier, value in db.execute(
                "SELECT id,value FROM schedules LIMIT 129"
            ).fetchall():
                schedule = schedule_from(value)
                if schedule.event_run or (
                    schedule.issue == Issue.SCHEDULE_PREVIEW_ONLY
                    and json.loads(value)["state"] == ScheduleState.ENABLED
                ):
                    db.execute(
                        "UPDATE schedules SET value=? WHERE id=?",
                        (encode(replace(schedule, event_run="")), identifier),
                    )
