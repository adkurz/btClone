"""Profile identity, naming and transactional schedule copying."""

from dataclasses import replace
from uuid import uuid4

import pytest
from test_scheduling import NOW
from test_scheduling import schedule as schedule

from btclone.domain.configuration import (
    ConfigBinding,
    ConfigProtectionMode,
    Observation,
)
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.domain.scheduling import Schedule, ScheduleState, Trigger
from btclone.domain.transfers import Endpoint, TransferProfile
from btclone.infrastructure.schedule_store import ScheduleStore
from btclone.infrastructure.transfer_duplication import save_duplicate
from btclone.infrastructure.transfer_store import TransferStore
from btclone.ui.profile_copies import copy_draft, unused_folder


@pytest.mark.parametrize("limit", [120, 128])
def test_numbered_copies_keep_names_within_profile_limit(limit):
    name = "Ö" * limit
    config = str(uuid4())
    original = (
        MountProfile(str(uuid4()), config, str(uuid4()), name, automount=True)
        if limit == 128
        else TransferProfile.new(config, name, Endpoint(r"C:\a"), Endpoint(r"C:\b"))
    )
    profiles = [original]
    for suffix in ("", " (2)", " (3)"):
        draft = copy_draft(original, profiles, lambda text: text)
        assert draft.profile_id not in {p.profile_id for p in profiles}
        assert draft.name == ("Copy of " + name)[: limit - len(suffix)] + suffix
        assert replace(draft, profile_id=original.profile_id, name=name) == original
        profiles.append(replace(draft, name=draft.name.lower()))


def test_folder_suggestion_avoids_colliding_labels_in_same_parent():
    targets = (r"C:\base\DATA", r"C:\base\Data (2)", r"C:\other\Data (3)")
    assert unused_folder(r"C:\Base", "Data", targets) == "Data (3)"


@pytest.fixture
def stores(workspace, schedule):
    original = schedule.profile
    transfers, schedules = TransferStore(workspace), ScheduleStore(workspace)
    transfers.save(original)
    binding = ConfigBinding(
        original.config_id,
        schedule.source,
        schedule.path,
        schedule.cwd,
        Observation(
            schedule.path,
            schedule.path,
            "",
            "",
            ConfigProtectionMode.PLAINTEXT,
            True,
            False,
        ),
    )
    draft = replace(original, profile_id=str(uuid4()), name="new", checksum=True)
    return transfers, schedules, binding, original, draft


@pytest.mark.parametrize("trigger", list(Trigger))
@pytest.mark.parametrize("state", list(ScheduleState))
def test_copy_only_trigger_settings(stores, schedule, trigger, state):
    transfers, schedules, binding, original, draft = stores
    source = replace(
        schedule,
        state=state,
        trigger=trigger,
        interval_s=3456,
        local_time="12:34",
        after_profile=str(uuid4()),
        next_at=NOW.isoformat(),
        clock_key="zone",
        event_run=str(uuid4()),
        last_event=str(uuid4()),
        deferred_login="session",
        issue=Issue.SCHEDULE_INPUT if state == ScheduleState.PAUSED else Issue.NONE,
    )
    schedules.save(source)
    save_duplicate(*stores)
    assert set(transfers.profiles()) == {original, draft}
    expected = Schedule(
        draft,
        binding.source,
        binding.path,
        binding.cwd,
        binding.location_context,
        trigger=trigger,
        interval_s=3456,
        local_time="12:34",
        after_profile=source.after_profile,
    )
    assert set(schedules.schedules()) == {source, expected}
    assert not schedules.history(draft.profile_id)


def test_no_schedule_created_for_unscheduled_copy(stores):
    save_duplicate(*stores)
    assert len(stores[0].profiles()) == 2
    assert not stores[1].schedules()


def test_unscheduled_copy_cannot_adopt_orphaned_automation(stores, schedule):
    transfers, schedules, _, original, draft = stores
    orphan = replace(schedule, profile=draft)
    schedules.save(orphan)
    with pytest.raises(OperationError) as error:
        save_duplicate(*stores)
    assert error.value.issue == Issue.STATE_STORAGE
    assert transfers.profiles() == (original,)
    assert schedules.schedules() == (orphan,)


def test_failed_schedule_insert_rolls_back_copy(stores, schedule):
    transfers, schedules, _, original, _ = stores
    schedules.save(schedule)
    with schedules.connect() as db:
        db.execute(
            "CREATE TRIGGER fail_copy BEFORE INSERT ON schedules "
            "BEGIN SELECT RAISE(ABORT, 'test failure'); END"
        )
    with pytest.raises(OperationError) as error:
        save_duplicate(*stores)
    assert error.value.issue == Issue.STATE_STORAGE
    assert transfers.profiles() == (original,)
    assert schedules.schedules() == (schedule,)


@pytest.mark.parametrize("full_store", ["profiles", "schedules"])
def test_duplicate_at_capacity_preserves_both_stores(stores, schedule, full_store):
    transfers, schedules, _, original, _ = stores
    schedules.save(schedule)
    for index in range(127):
        profile = replace(original, profile_id=str(uuid4()), name=f"Profile {index}")
        if full_store == "profiles":
            transfers.save(profile)
        else:
            schedules.save(replace(schedule, profile=profile))

    profiles_before = transfers.profiles()
    schedules_before = schedules.schedules()
    with pytest.raises(OperationError) as error:
        save_duplicate(*stores)
    assert error.value.issue == Issue.TRANSFER_BUSY
    assert transfers.profiles() == profiles_before
    assert schedules.schedules() == schedules_before


def test_mismatched_source_schedule_rolls_back_copy(stores, schedule):
    transfers, schedules, _, original, _ = stores
    other = replace(original, profile_id=str(uuid4()))
    schedules.save(replace(schedule, profile=other))
    with schedules.connect() as db:
        db.execute("UPDATE schedules SET id=?", (original.profile_id,))
        before = db.execute("SELECT id, value FROM schedules").fetchall()

    with pytest.raises(OperationError) as error:
        save_duplicate(*stores)
    assert error.value.issue == Issue.STATE_STORAGE
    assert transfers.profiles() == (original,)
    with schedules.connect() as db:
        assert db.execute("SELECT id, value FROM schedules").fetchall() == before


def test_stale_source_rejects_duplicate(stores):
    transfers, schedules, _, original, _ = stores
    changed = replace(original, name="changed")
    transfers.save(changed)
    with pytest.raises(OperationError) as error:
        save_duplicate(*stores)
    assert error.value.issue == Issue.TRANSFER_INPUT
    assert transfers.profiles() == (changed,)
    assert not schedules.schedules()
