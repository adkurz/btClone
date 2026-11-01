"""Restart history distinguishes read-only previews from interrupted writes."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState
from btclone.infrastructure.transfer_store import TransferStore


@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.parametrize(
    "state",
    [
        TransferState.PREVIEWING,
        TransferState.RUNNING,
        TransferState.REVIEW,
        TransferState.INTERRUPTED,
    ],
)
def test_restart_retains_history_and_requires_new_preview(workspace, preview, state):
    store = TransferStore(workspace)
    original = run(
        preview=preview,
        state=state,
        issue=Issue.OUTCOME_UNKNOWN,
        finished_at="2026-10-22T18:18:23+00:00",
    )
    store.record(original)
    store.recover()
    recovered = store.history()[0]
    assert recovered.state == TransferState.INTERRUPTED
    assert recovered.issue == (
        Issue.TRANSFER_REVIEW if preview else Issue.OUTCOME_UNKNOWN
    )
    if preview:
        assert recovered.finished_at == original.finished_at
    assert (
        replace(
            recovered,
            state=original.state,
            issue=original.issue,
            finished_at=original.finished_at,
        )
        == original
    )
    store.recover()
    assert store.history()[0] == recovered


@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("failure", [False, True])
def test_explicit_configuration_recheck_revokes_review_without_running_a_job(
    workspace, monkeypatch, active, failure
):
    config = SimpleNamespace(
        repository=SimpleNamespace(directory=workspace),
        guards=(guards := WorkloadGuards()),
        workloads=guards.active,
        remote_referenced=guards.remote_referenced,
        reload=MagicMock(return_value=object()),
    )
    monkeypatch.setattr("btclone.application.transfers.RemoteService", lambda c: None)
    service = TransferService(config)
    old_review = object()
    service.review = old_review
    service.configuration_view = object()
    service.launching = active
    if failure:
        config.reload.side_effect = OperationError(Issue.CONFIG_ACCESS)
    if active or failure:
        with pytest.raises(
            OperationError, match=Issue.TRANSFER_BUSY if active else Issue.CONFIG_ACCESS
        ):
            service.recheck_configuration()
    else:
        assert service.recheck_configuration() is config.reload.return_value
        assert service.take_configuration_view() is config.reload.return_value
    assert service.review is old_review if active else service.review is None
    assert service.process is None
    if active:
        config.reload.assert_not_called()
    else:
        config.reload.assert_called_once_with()
        if failure:
            assert service.take_configuration_view() is None
