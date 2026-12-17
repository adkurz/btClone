"""Trigger policy, durable deduplication, restart and fail-closed input tests."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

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
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.schedule_store import (
    ScheduleStore,
    encode,
    occurrence_from,
    schedule_from,
)

NOW = datetime(2026, 10, 27, 10, tzinfo=UTC)


class ZoneClock:
    """Deterministic test-only replacement for the Windows clock snapshot."""

    def __init__(self, key="Europe/Berlin"):
        self.key = key
        self.zone = ZoneInfo(key)

    def local(self, value):
        return value.astimezone(self.zone).replace(tzinfo=None)

    def candidates(self, wall):
        possible = {
            wall.replace(tzinfo=self.zone, fold=f).astimezone(UTC) for f in (0, 1)
        }
        return tuple(sorted(t for t in possible if self.local(t) == wall))


@pytest.fixture
def schedule():
    profile = TransferProfile.new(
        str(uuid4()), "daily", Endpoint(r"C:\source"), Endpoint(r"C:\destination")
    )
    return Schedule(
        profile,
        ConfigSourceMode.EXPLICIT_PATH,
        r"C:\config\rclone.conf",
        "C:\\",
        (),
        state=ScheduleState.ENABLED,
    )


def occurrence(schedule, key="time:one"):
    return Occurrence(
        schedule.schedule_id, key, NOW.isoformat(), OccurrenceState.PREVIEW
    )


def test_utc_rejects_naive_and_non_utc():
    assert utc(NOW.isoformat()) == NOW
    for bad in ("2026-10-27T10:00:00", "2026-10-27T10:00:00+01:00", "invalid"):
        with pytest.raises(ValueError):
            utc(bad)


@pytest.mark.parametrize(
    "values",
    [
        {"interval_s": True},
        {"interval_s": 59},
        {"interval_s": 31536001},
        {"trigger": "interval"},
        {"state": "enabled"},
        {"source": "explicit_path"},
        {"issue": "none"},
        {"path": "relative"},
        {"cwd": "relative"},
        {"path": "C:\\bad\nfile"},
        {"location_context": (("HOME", "x"),) * 10},
        {"local_time": "9:00"},
        {"local_time": "24:00"},
        {"local_time": "09:60"},
        {"local_time": "０９:００"},
        {"clock_key": "x" * 129},
        {"deferred_login": "invalid\nkey"},
        {"deferred_login": False},
        {"approval_revision": "x" * 64},
        {"approval_revision": "a" * 63},
        {"approval_revision": 1},
        {"after_profile": "invalid"},
        {"trigger": Trigger.SUCCESS},
        {"next_at": "invalid"},
    ],
)
def test_invalid_schedule(schedule, values):
    with pytest.raises(ValueError):
        replace(schedule, **values)


def test_self_event_rejected(schedule):
    with pytest.raises(ValueError):
        replace(schedule, trigger=Trigger.SUCCESS, after_profile=schedule.schedule_id)


@pytest.mark.parametrize("legacy", [False, True])
def test_legacy_additions_consent_does_not_authorize_full_transfers(schedule, legacy):
    raw = json.loads(encode(schedule))
    del raw["automatic_run"]
    raw["automatic_copy"] = legacy
    migrated = schedule_from(json.dumps(raw))
    assert migrated == replace(
        schedule, state=ScheduleState.PAUSED, issue=Issue.SCHEDULE_PREVIEW_ONLY
    )
    assert "automatic_copy" not in json.loads(encode(migrated))
    assert schedule_from(encode(migrated)) == migrated


@pytest.mark.parametrize("state", [ScheduleState.DISABLED, ScheduleState.PAUSED])
def test_inactive_legacy_schedules_keep_their_state_and_reason(schedule, state):
    original = replace(schedule, state=state, issue=Issue.OUTCOME_UNKNOWN)
    raw = json.loads(encode(original))
    raw["automatic_run"] = False
    assert schedule_from(json.dumps(raw)) == original


@pytest.mark.parametrize("field", ["automatic_copy", "automatic_run"])
def test_invalid_legacy_consent_is_rejected(schedule, field):
    raw = json.loads(encode(schedule))
    raw[field] = 1
    with pytest.raises(OperationError, match="state_storage"):
        schedule_from(json.dumps(raw))


@pytest.mark.parametrize(
    "values",
    [
        {"key": ""},
        {"schedule_id": "invalid"},
        {"run_id": "invalid"},
        {"state": "running"},
        {"issue": "none"},
        {"started_at": "invalid"},
    ],
)
def test_invalid_occurrence(schedule, values):
    with pytest.raises(ValueError):
        replace(occurrence(schedule), **values)


def test_dst_gap_skipped_and_fold_occurs_once(schedule):
    s = replace(schedule, trigger=Trigger.DAILY, local_time="02:30")
    clock = ZoneClock()
    assert (
        s.following(datetime(2026, 3, 28, 23, tzinfo=UTC), clock)
        == "2026-03-30T00:30:00+00:00"
    )
    assert (
        s.following(datetime(2026, 10, 24, 22, tzinfo=UTC), clock)
        == "2026-10-25T00:30:00+00:00"
    )
    assert (
        s.following(datetime(2026, 10, 25, 0, 31, tzinfo=UTC), clock)
        == "2026-10-26T01:30:00+00:00"
    )
    assert (
        s.following(datetime(2026, 10, 25, 1, 15, tzinfo=UTC), clock)
        == "2026-10-26T01:30:00+00:00"
    )


def test_following_skips_missed_intervals_and_event_has_no_deadline(schedule):
    assert utc(schedule.following(NOW)) == NOW + timedelta(hours=1)
    assert replace(schedule, trigger=Trigger.LOGIN).following(NOW) == ""
    daily = replace(schedule, trigger=Trigger.DAILY)
    clock = ZoneClock("UTC")
    assert daily.following(NOW, clock) == "2026-10-28T09:00:00+00:00"
    assert daily.following(NOW.replace(hour=8), clock) == "2026-10-27T09:00:00+00:00"
    with pytest.raises(ValueError, match="local clock"):
        daily.following(NOW)
    with pytest.raises(ValueError, match="aware"):
        daily.following(NOW.replace(tzinfo=None), clock)


@pytest.mark.parametrize("zone", ["UTC", "Europe/Berlin", "Pacific/Auckland"])
@pytest.mark.parametrize("trigger", list(Trigger))
def test_legacy_timezone_migration_preserves_rules_and_authority(
    schedule, zone, trigger
):
    original = replace(
        schedule,
        trigger=trigger,
        next_at=NOW.isoformat(),
        after_profile=str(uuid4()),
    )
    raw = json.loads(encode(original))
    del raw["clock_key"]
    raw["timezone"] = zone
    migrated = schedule_from(json.dumps(raw))
    assert migrated == replace(
        original, next_at="" if trigger == Trigger.DAILY else original.next_at
    )
    assert "timezone" not in json.loads(encode(migrated))
    assert schedule_from(encode(migrated)) == migrated


def test_store_atomic_claim_collision_and_restart(workspace, schedule):
    store = ScheduleStore(workspace)
    store.save(schedule)
    assert store.schedules() == (schedule,)
    o = occurrence(schedule)
    after = replace(schedule, next_at=schedule.following(NOW))
    assert store.claim(schedule, after, o)
    assert not store.claim(schedule, after, o)
    assert not store.claim(after, after, o)
    with pytest.raises(OperationError):
        store.save(replace(after, state=ScheduleState.DISABLED))
    assert store.history() == (o,)
    second = replace(
        schedule, profile=replace(schedule.profile, profile_id=str(uuid4()))
    )
    store.save(second)
    assert not store.claim(second, second, occurrence(second))
    store = ScheduleStore(workspace)
    store.recover()
    stopped = store.history()[0]
    assert (
        stopped.state == OccurrenceState.INTERRUPTED
        and stopped.issue == Issue.OUTCOME_UNKNOWN
    )
    saved = next(s for s in store.schedules() if s.schedule_id == schedule.schedule_id)
    assert saved.state == ScheduleState.PAUSED and saved.next_at == after.next_at
    assert not store.claim(saved, after, o)
    store.save(replace(saved, state=ScheduleState.ENABLED))
    assert not store.claim(replace(saved, state=ScheduleState.ENABLED), after, o)
    store.recover()
    assert len(store.history()) == 1


def test_history_filters_by_schedule_before_limiting_rows(workspace, schedule):
    store = ScheduleStore(workspace)
    other_id = str(uuid4())

    def entries(schedule_id, count):
        return tuple(
            Occurrence(
                schedule_id, f"time:{i}", NOW.isoformat(), OccurrenceState.SUCCEEDED
            )
            for i in range(count)
        )

    selected = entries(schedule.schedule_id, 201)
    newer = entries(other_id, 200)
    with store.connect() as db:
        db.executemany(
            "INSERT INTO occurrences (schedule,key,value,active) VALUES (?,?,?,0)",
            ((o.schedule_id, o.key, encode(o)) for o in (*selected, *newer)),
        )

    assert store.history() == newer[::-1]
    assert store.history(schedule.schedule_id) == tuple(reversed(selected[-200:]))
    assert store.history(str(uuid4())) == ()


def test_terminal_history_and_duplicate_login_persist(workspace, schedule):
    store = ScheduleStore(workspace)
    store.save(schedule)
    o = occurrence(schedule, "login:unique-logon")
    assert store.claim(schedule, schedule, o)
    store.record(replace(o, state=OccurrenceState.SUCCEEDED))
    store.recover()
    assert store.schedules() == (schedule,)
    assert not store.claim(schedule, schedule, o)
    with pytest.raises(OperationError):
        store.record(replace(o, key="absent"))


def test_remove_active_trigger_is_refused_and_idle_history_is_preserved(
    workspace, schedule
):
    store = ScheduleStore(workspace)
    store.save(schedule)
    o = occurrence(schedule)
    assert store.claim(schedule, schedule, o)
    with pytest.raises(OperationError, match="transfer_busy"):
        store.remove(schedule.schedule_id)
    assert store.schedules() == (schedule,)
    store.record(replace(o, state=OccurrenceState.SUCCEEDED))
    history = store.history()
    store.remove(schedule.schedule_id)
    assert not store.schedules() and store.history() == history


@pytest.mark.parametrize("kind", ["schedule", "occurrence"])
@pytest.mark.parametrize(
    "value",
    ["x", "[]", "{}", "null", '"x"', "x" * 262145],
    ids=["text", "list", "object", "null", "string", "oversized"],
)
def test_hostile_json_rejected(kind, value):
    with pytest.raises(OperationError):
        (schedule_from if kind == "schedule" else occurrence_from)(value)


def test_unknown_zone_and_malformed_profile_rejected(schedule):
    raw = json.loads(encode(schedule))
    raw["timezone"] = "Unknown/Zone"
    with pytest.raises(OperationError):
        schedule_from(json.dumps(raw))
    with pytest.raises(OperationError):
        encode(
            replace(
                schedule,
                profile=replace(schedule.profile, includes=("a" * 1024,) * 100),
                location_context=tuple(
                    (key, "a" * 32768)
                    for key in (
                        "HOME",
                        "APPDATA",
                        "LOCALAPPDATA",
                        "USERPROFILE",
                        "XDG_CONFIG_HOME",
                    )
                ),
            )
        )


@pytest.mark.parametrize("bad", [None, 1, "x" * 129, "Unknown/Zone"])
def test_malformed_legacy_timezone_rejected(schedule, bad):
    raw = json.loads(encode(schedule))
    raw["timezone"] = bad
    with pytest.raises(OperationError, match="state_storage"):
        schedule_from(json.dumps(raw))


def test_legacy_daily_invalid_deadline_is_not_silently_repaired(schedule):
    raw = json.loads(encode(replace(schedule, trigger=Trigger.DAILY)))
    raw.update(timezone="UTC", next_at="invalid")
    with pytest.raises(OperationError, match="state_storage"):
        schedule_from(json.dumps(raw))


@pytest.mark.parametrize(
    "fault",
    [
        "version",
        "identity",
        "unowned-tables",
        "schema",
        "wrong-row",
        "wrong-history",
        "missing-schedule",
    ],
)
def test_corruption_never_replaced(workspace, schedule, fault):
    store = ScheduleStore(workspace)
    store.save(schedule)
    o = occurrence(schedule)
    store.claim(schedule, schedule, o)
    with closing(sqlite3.connect(store.path)) as db, db:
        if fault == "version":
            db.execute("PRAGMA user_version=999")
        elif fault == "identity":
            db.execute("PRAGMA application_id=1")
        elif fault == "unowned-tables":
            db.execute("PRAGMA user_version=0")
            db.execute("PRAGMA application_id=0")
        elif fault == "schema":
            db.execute("DROP TABLE occurrences")
        elif fault == "wrong-row":
            db.execute("UPDATE schedules SET id='wrong'")
        elif fault == "wrong-history":
            db.execute("UPDATE occurrences SET key='wrong'")
        else:
            db.execute("DELETE FROM schedules")
    original = store.path.read_bytes()
    with pytest.raises(OperationError):
        if fault in {"version", "identity", "unowned-tables"}:
            ScheduleStore(workspace)
        elif fault == "wrong-row":
            store.schedules()
        elif fault == "wrong-history":
            store.history()
        elif fault == "missing-schedule":
            store.recover()
        else:
            store.history()
    assert store.path.read_bytes() == original
