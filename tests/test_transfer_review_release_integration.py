"""An automatic run can supersede a completed manual preview."""

from datetime import timedelta

import pytest
from test_scheduling import NOW
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, ScheduleState
from btclone.domain.transfers import TransferState


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_automatic_run_supersedes_completed_manual_preview(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, src, dst, _ = configured(
        configs, monkeypatch, source, mode
    )
    service.preview(schedule.profile.profile_id)
    manual = wait(service)
    assert manual.state == TransferState.REVIEW
    fresh = scheduler.tick(NOW + timedelta(hours=2))
    assert fresh is not None and not fresh.preview and fresh.run_id != manual.run_id
    completed = wait(service)
    scheduler.advance(completed)
    assert completed.state == TransferState.SUCCEEDED
    assert (dst / "new.txt").read_bytes() == (src / "new.txt").read_bytes()
    assert scheduler.store.schedules()[0].state == ScheduleState.ENABLED
    assert scheduler.store.history()[0].state == OccurrenceState.SUCCEEDED
    assert any(r.run_id == manual.run_id and r.preview for r in service.history())
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(manual.run_id, confirmed=True)
