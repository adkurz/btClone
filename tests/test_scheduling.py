"""Trigger policy, durable deduplication, restart and fail-closed input tests."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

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
from btclone.infrastructure.config_files import restricted
from btclone.infrastructure.schedule_store import (
    ScheduleStore,
    encode,
    occurrence_from,
    schedule_from,
)

NOW = datetime(2026, 10, 27, 10, tzinfo=UTC)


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
        {"automatic_run": 1},
        {"path": "relative"},
        {"cwd": "relative"},
        {"path": "C:\\bad\nfile"},
        {"location_context": (("HOME", "x"),) * 10},
        {"local_time": "9:00"},
        {"local_time": "24:00"},
        {"local_time": "09:60"},
        {"local_time": "０９:００"},
        {"timezone": "x" * 129},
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
    raw = json.loads(encode(replace(schedule, automatic_run=True)))
    del raw["automatic_run"]
    raw["automatic_copy"] = legacy
    migrated = schedule_from(json.dumps(raw))
    assert migrated == replace(schedule, automatic_run=False)
    assert "automatic_copy" not in json.loads(encode(migrated))
    assert schedule_from(encode(replace(migrated, automatic_run=True))).automatic_run


def test_invalid_legacy_consent_is_rejected(schedule):
    raw = json.loads(encode(schedule))
    raw["automatic_copy"] = 1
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
    s = replace(
        schedule, trigger=Trigger.DAILY, local_time="02:30", timezone="Europe/Berlin"
    )
    assert (
        s.following(datetime(2026, 3, 28, 23, tzinfo=UTC))
        == "2026-03-30T00:30:00+00:00"
    )
    assert (
        s.following(datetime(2026, 10, 24, 22, tzinfo=UTC))
        == "2026-10-25T00:30:00+00:00"
    )
    assert (
        s.following(datetime(2026, 10, 25, 0, 31, tzinfo=UTC))
        == "2026-10-26T01:30:00+00:00"
    )
    assert (
        s.following(datetime(2026, 10, 25, 1, 15, tzinfo=UTC))
        == "2026-10-26T01:30:00+00:00"
    )


def test_following_skips_missed_intervals_and_event_has_no_deadline(schedule):
    assert utc(schedule.following(NOW)) == NOW + timedelta(hours=1)
    assert replace(schedule, trigger=Trigger.LOGIN).following(NOW) == ""
    daily = replace(schedule, trigger=Trigger.DAILY, timezone="UTC")
    assert daily.following(NOW) == "2026-10-28T09:00:00+00:00"
    assert daily.following(NOW.replace(hour=8)) == "2026-10-27T09:00:00+00:00"


def test_private_store_atomic_claim_collision_and_restart(workspace, schedule):
    store = ScheduleStore(workspace)
    store.save(schedule)
    assert restricted(store.path)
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


@pytest.mark.parametrize(
    "fault",
    ["version", "identity", "schema", "wrong-row", "wrong-history", "missing-schedule"],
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
        if fault in {"version", "identity"}:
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
