"""Real failed SYNC plus an interrupted terminal SQLite write never auto-retries."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from test_scheduling import NOW
from test_scheduling_integration import configured
from test_transfers_integration import wait

from btclone.application.scheduling import Scheduler
from btclone.application.transfers import TransferService
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, ScheduleState
from btclone.domain.transfers import TransferKind, TransferState


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_failed_sync_storage_fault_and_restart_preserve_files_and_pause(
    configs, monkeypatch, source, mode
):
    scheduler, service, schedule, src, dst, config = configured(
        configs, monkeypatch, source, mode
    )
    profile = replace(schedule.profile, kind=TransferKind.SYNC, max_delete=0)
    service.save(profile)
    scheduler.save(replace(schedule, profile=profile), NOW)
    original = Path(schedule.path).read_bytes()
    scheduler.tick(NOW + timedelta(hours=2))
    preview = wait(service)
    assert preview.state == TransferState.REVIEW
    (dst / "retain.txt").write_bytes(b"extra destination file must survive")
    scheduler.advance(preview)
    failed = wait(service)
    assert failed.state == TransferState.FAILED and failed.issue != Issue.NONE
    assert not service.active()
    pending = scheduler.store.history()[0]
    assert pending.state == OccurrenceState.RUNNING
    with scheduler.store.connect() as db:
        db.execute(
            "CREATE TRIGGER refuse_pause BEFORE UPDATE ON schedules "
            "BEGIN SELECT RAISE(ABORT, 'injected pause failure'); END"
        )
    with pytest.raises(OperationError, match="state_storage"):
        scheduler.advance(failed)
    assert scheduler.suspended and scheduler.current is not None
    assert scheduler.store.history() == (pending,)
    assert service.history()[0] == failed
    snapshot = {p.name: p.read_bytes() for p in dst.iterdir()}
    assert snapshot["retain.txt"] == b"extra destination file must survive"
    assert scheduler.tick(NOW + timedelta(days=1)) is None
    # Repair only the injected storage fault, then use the ordinary restart path.
    with scheduler.store.connect() as db:
        db.execute("DROP TRIGGER refuse_pause")
    restarted = Scheduler(TransferService(config))
    saved = restarted.store.schedules()[0]
    assert saved.state == ScheduleState.PAUSED and saved.issue == Issue.OUTCOME_UNKNOWN
    assert restarted.store.history()[0].state == OccurrenceState.INTERRUPTED
    assert restarted.tick(NOW + timedelta(days=2)) is None
    assert {p.name: p.read_bytes() for p in dst.iterdir()} == snapshot
    assert (src / "new.txt").read_bytes() == b"scheduled exact payload"
    assert Path(schedule.path).read_bytes() == original
