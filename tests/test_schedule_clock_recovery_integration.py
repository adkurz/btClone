"""Real transfers resume past a consumed UTC deadline without replay or OS edits."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_schedule_clock_recovery import prune_occurrence
from test_scheduling import NOW
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.scheduling import OccurrenceState, ScheduleState, Trigger, utc
from btclone.domain.transfers import TransferKind, TransferState
from btclone.infrastructure.windows_clock import WindowsClock


def complete(scheduler):
    completed = wait(scheduler.transfers)
    assert completed.state == TransferState.SUCCEEDED and not completed.preview
    assert scheduler.advance(completed) == completed
    return completed


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("trigger", [Trigger.INTERVAL, Trigger.DAILY])
@pytest.mark.parametrize("pruned", [False, True], ids=["retained", "pruned"])
def test_real_clock_rollback_reenable_and_restart_resume_without_replay(
    configs, monkeypatch, source, mode, trigger, pruned
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    if pruned:
        profile = replace(schedule.profile, kind=TransferKind.SYNC)
        service.save(profile)
        schedule = replace(schedule, profile=profile)
    clock = WindowsClock()
    scheduler.save(
        replace(
            schedule,
            trigger=trigger,
            interval_s=60,
            local_time=clock.local(NOW).strftime("%H:%M"),
        ),
        NOW,
    )
    first_due = utc(scheduler.store.schedules()[0].next_at)
    config_bytes = Path(schedule.path).read_bytes()
    binding = config.verified_active()
    assert scheduler.tick(first_due)
    first = complete(scheduler)
    original_payload = (src / "new.txt").read_bytes()
    assert (dst / "new.txt").read_bytes() == original_payload
    (first_occurrence,) = scheduler.store.history()
    destination_only = dst / "added-after-first-run.txt"
    if pruned:
        prune_occurrence(scheduler.store, first_occurrence)
        destination_only.write_bytes(b"a duplicate sync would delete this file")
    history = scheduler.store.history()
    transfers = service.history()

    # Only the supplied scheduler time moves backwards; Windows stays untouched.
    scheduler.save(scheduler.store.schedules()[0], NOW)
    before = scheduler.store.schedules()[0]
    assert utc(before.next_at) == first_due
    restarted = Scheduler(TransferService(config))
    restarted_history = restarted.transfers.history()
    assert restarted_history == transfers == (first,)

    assert restarted.tick(first_due) is None

    after = restarted.store.schedules()[0]
    assert after == replace(before, next_at=before.following(first_due, clock))
    assert restarted.current is None and not restarted.transfers.active()
    assert restarted.store.history() == history
    assert restarted.transfers.history() == restarted_history
    assert (dst / "new.txt").read_bytes() == original_payload
    if pruned:
        assert (
            destination_only.read_bytes() == b"a duplicate sync would delete this file"
        )

    # The advanced cursor must survive another application restart.
    resumed = Scheduler(TransferService(config))
    assert resumed.store.schedules() == (after,)
    (src / "new.txt").write_bytes(b"changed payload after a skipped consumed time")
    (src / "later.txt").write_bytes(b"only the next genuine occurrence copies this")
    next_due = utc(after.next_at)
    assert next_due > first_due
    assert resumed.tick(next_due)
    second = complete(resumed)
    assert second.run_id != first.run_id
    assert (dst / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert (dst / "later.txt").read_bytes() == (src / "later.txt").read_bytes()
    assert resumed.store.schedules()[0].state == ScheduleState.ENABLED
    occurrences = resumed.store.history()
    assert occurrences[0].run_id == second.run_id
    assert all(item.state == OccurrenceState.SUCCEEDED for item in occurrences)
    assert len({item.key for item in occurrences}) == len(occurrences)
    if pruned:
        assert not destination_only.exists()
        assert first_occurrence not in occurrences
        assert occurrences[1:] == history[:-1]
    else:
        assert occurrences[1:] == (first_occurrence,)
    assert resumed.transfers.history() == (second, first)
    assert resumed.tick(next_due) is None
    assert Path(schedule.path).read_bytes() == config_bytes
    assert config.verified_active() == binding
