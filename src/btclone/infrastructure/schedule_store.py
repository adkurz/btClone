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
from btclone.infrastructure.transfer_store import profile_from


def encode(value: Schedule | Occurrence) -> str:
    result = json.dumps(asdict(value), ensure_ascii=False, allow_nan=False)
    if len(result.encode("utf-8")) > 262144:
        raise OperationError(Issue.STATE_STORAGE)
    return result


def schedule_from(value: str) -> Schedule:
    try:
        if len(value) > 262144:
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
        # The former additions-only opt-in never grants the broader authority
        # to overwrite, move or delete. Keep the trigger/profile for re-enabling.
        if "automatic_copy" in raw:
            legacy = raw.pop("automatic_copy")
            if type(legacy) is not bool:
                raise ValueError("Invalid legacy automation flag")
            raw["automatic_run"] = False
        raw["profile"] = profile_from(raw["profile"])
        raw["source"] = ConfigSourceMode(raw["source"])
        raw["trigger"] = Trigger(raw["trigger"])
        raw["state"] = ScheduleState(raw["state"])
        raw["issue"] = Issue(raw["issue"])
        raw["location_context"] = tuple(tuple(p) for p in raw["location_context"])
        return Schedule(**raw)
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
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
    if issue == Issue.SCHEDULE_PROFILE_CHANGED:
        return replace(result, automatic_run=False, next_at="", event_run="")
    return result


class ScheduleStore:
    """At most 128 schedules and 500 successful/review history entries.

    Unresolved failures are retained. The current cursor plus unique occurrence
    keys prevent replay; one global partial index excludes overlapping claims.
    Never open this store from the GUI thread.
    """

    def __init__(self, directory: Path) -> None:
        prepare_directory(directory)
        self.path = directory / "schedules.sqlite3"
        verify_leaf(self.path)
        if not self.path.exists():
            create_state_file(self.path)
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            app = db.execute("PRAGMA application_id").fetchone()[0]
            tables = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if (version, app, tables) == (0, 0, []):
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "CREATE TABLE schedules (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                db.execute(
                    "CREATE TABLE occurrences (schedule TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)), PRIMARY KEY(schedule,key))"
                )
                db.execute(
                    "CREATE UNIQUE INDEX single_active ON occurrences(active) WHERE active=1"
                )
                db.execute("PRAGMA application_id=1112818515")
                db.execute("PRAGMA user_version=1")
            elif (version, app) != (1, 1112818515):
                raise OperationError(Issue.STATE_STORAGE)
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise OperationError(Issue.STATE_STORAGE)

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        db = None
        try:
            verify_leaf(self.path)
            db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=2)
            db.execute("PRAGMA trusted_schema=OFF")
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
        """Remove only idle trigger metadata; all occurrence history is retained."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_idle(db, schedule_id)
            db.execute("DELETE FROM schedules WHERE id=?", (schedule_id,))

    def claim(self, before: Schedule, after: Schedule, occurrence: Occurrence) -> bool:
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
            if db.execute("SELECT 1 FROM occurrences WHERE active=1").fetchone():
                return False
            duplicate = db.execute(
                "SELECT value FROM occurrences WHERE schedule=? AND key=?",
                (before.schedule_id, occurrence.key),
            ).fetchone()
            if duplicate is not None:
                if (
                    before.trigger not in {Trigger.INTERVAL, Trigger.DAILY}
                    or not before.next_at
                    or occurrence.key != "time:" + before.next_at
                ):
                    return False
                previous = occurrence_from(duplicate[0])
                if (
                    (previous.schedule_id, previous.key)
                    != (before.schedule_id, occurrence.key)
                    or previous.state
                    in {OccurrenceState.PREVIEW, OccurrenceState.RUNNING}
                    or not after.next_at
                    or not utc(after.next_at)
                    > utc(occurrence.started_at)
                    >= utc(before.next_at)
                ):
                    raise OperationError(Issue.STATE_STORAGE)
                # A clock correction/Save can regenerate an already-used UTC
                # identity. Keep its history and authority; move only the cursor.
                after = replace(before, next_at=after.next_at)
            else:
                db.execute(
                    "INSERT INTO occurrences VALUES (?,?,?,1)",
                    (before.schedule_id, occurrence.key, encode(occurrence)),
                )
            changed = db.execute(
                "UPDATE schedules SET value=? WHERE id=?",
                (encode(after), before.schedule_id),
            )
            if changed.rowcount != 1:
                raise OperationError(Issue.STATE_STORAGE)
        return duplicate is None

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

    def history(self) -> tuple[Occurrence, ...]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT schedule,key,value FROM occurrences ORDER BY rowid DESC LIMIT 200"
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
                "SELECT value FROM occurrences WHERE active=1 LIMIT 2"
            ).fetchall()
            if len(rows) > 1:
                raise OperationError(Issue.STATE_STORAGE)
            for row in rows:
                o = occurrence_from(row[0])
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
                if schedule.event_run:
                    db.execute(
                        "UPDATE schedules SET value=? WHERE id=?",
                        (encode(replace(schedule, event_run="")), identifier),
                    )
