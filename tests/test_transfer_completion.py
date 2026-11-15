"""Terminal validation must remain observable after a dry-run child exits."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.transfers import TransferState


@pytest.mark.parametrize("preview", [False, True])
def test_active_job_does_not_reload_or_release_ownership(
    workspace, monkeypatch, preview
):
    config = SimpleNamespace(
        repository=SimpleNamespace(directory=workspace),
        guards=(guards := WorkloadGuards()),
        workloads=guards.active,
        remote_referenced=guards.remote_referenced,
        reload=MagicMock(),
    )
    monkeypatch.setattr("btclone.application.transfers.RemoteService", lambda c: None)
    service = TransferService(config)
    active = run(
        preview=preview,
        state=TransferState.PREVIEWING if preview else TransferState.RUNNING,
    )
    process = SimpleNamespace(inspect=lambda: active)
    service.process = process
    assert service.poll() == active
    assert service.process is process and service.active()
    assert service.history() == (active,)
    assert service.review is None
    config.reload.assert_not_called()
