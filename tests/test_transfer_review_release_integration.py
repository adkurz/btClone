"""Real expired manual previews cannot indefinitely suppress automatic jobs."""

from datetime import timedelta

import pytest
from test_scheduling import NOW
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.scheduling import OccurrenceState, ScheduleState
from btclone.domain.transfers import TransferState


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_expired_manual_authority_allows_fresh_scheduled_transfer(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, src, dst, _ = configured(
        configs, monkeypatch, source, mode
    )
    service.preview(schedule.profile.profile_id)
    manual = wait(service)
    assert manual.state == TransferState.REVIEW
    assert scheduler.tick(NOW + timedelta(hours=2)) is None
    assert not scheduler.store.history()
    # Age only session authority; never alter the OS or process supervision clock.
    reviewed, prepared, stamp = service.review
    service.review = reviewed, prepared, stamp - 301
    fresh = scheduler.tick(NOW + timedelta(hours=2))
    assert fresh is not None and fresh.preview and fresh.run_id != manual.run_id
    assert not list(dst.iterdir())
    preview = wait(service)
    assert preview.state == TransferState.REVIEW
    assert not scheduler.advance(preview).preview
    completed = wait(service)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED
    assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
    assert any(r.run_id == manual.run_id and r.preview for r in service.history())
