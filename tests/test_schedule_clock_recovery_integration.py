"""Real transfers resume past a consumed UTC deadline without replay or OS edits."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_scheduling import NOW
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.scheduling import OccurrenceState, ScheduleState, Trigger, utc
from btclone.domain.transfers import TransferState
from btclone.infrastructure.windows_clock import WindowsClock


def complete(scheduler):
    preview = wait(scheduler.transfers)
    assert preview.state == TransferState.REVIEW
    started = scheduler.advance(preview)
    assert started is not None and not started.preview
    completed = wait(scheduler.transfers)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    return completed


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
@pytest.mark.parametrize("trigger", [Trigger.INTERVAL, Trigger.DAILY])
def test_real_clock_rollback_reenable_and_restart_resume_without_replay(
    configs, monkeypatch, source, mode, trigger
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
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
    history = scheduler.store.history()
    transfers = service.history()

    # Only the supplied scheduler time moves backwards; Windows stays untouched.
    scheduler.save(scheduler.store.schedules()[0], NOW)
    before = scheduler.store.schedules()[0]
    assert utc(before.next_at) == first_due
    restarted = Scheduler(TransferService(config))
    # Existing startup recovery expires old preview authority; actual results
    # and run identities remain. Observe that recovery before the skip itself.
    restarted_history = restarted.transfers.history()
    assert tuple(item.run_id for item in restarted_history) == tuple(
        item.run_id for item in transfers
    )
    assert first in restarted_history

    assert restarted.tick(first_due) is None

    after = restarted.store.schedules()[0]
    assert after == replace(before, next_at=before.following(first_due, clock))
    assert restarted.current is None and not restarted.transfers.active()
    assert restarted.store.history() == history
    assert restarted.transfers.history() == restarted_history
    assert (dst / "new.txt").read_bytes() == original_payload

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
    assert len(occurrences) == 2
    assert all(item.state == OccurrenceState.SUCCEEDED for item in occurrences)
    assert len({item.key for item in occurrences}) == 2
    assert history[0] in occurrences
    assert len(resumed.transfers.history()) == 4
    assert resumed.tick(next_due) is None
    assert Path(schedule.path).read_bytes() == config_bytes
    assert config.verified_active() == binding
