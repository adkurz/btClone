"""Terminal validation must remain observable after a dry-run child exits."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.transfer_paths import TransferAccess
from btclone.domain.transfers import TransferState
from btclone.infrastructure.transfer_process import TransferProcess


@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.parametrize("request_target", [None, "other", "active"])
def test_active_job_does_not_reload_or_release_ownership(
    workspace, monkeypatch, preview, request_target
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
    process = TransferProcess(SimpleNamespace(), active)
    process.inspect = lambda: active
    process.request_cancel = MagicMock()
    service.pool.add(process, TransferAccess())
    if request_target is not None:
        service.cancel_run_id = (
            active.run_id if request_target == "active" else str(uuid4())
        )
    assert service.poll() == active
    assert process.request_cancel.call_count == int(request_target == "active")
    assert service.process is process and service.active()
    assert service.history() == (active,)
    assert service.review is None
    config.reload.assert_not_called()
