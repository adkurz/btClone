"""Terminal validation must remain observable after a dry-run child exits."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_transfers import run

from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState


@pytest.mark.parametrize(
    "issue",
    [Issue.NONE, Issue.CONFIG_CONFLICT, Issue.REMOTE_STALE, Issue.CREDENTIAL],
)
@pytest.mark.parametrize("changed_context", [False, True])
def test_finished_preview_validation_is_durable_and_reloads_configuration(
    workspace, monkeypatch, issue, changed_context
):
    configuration_view = ConfigView(None, ConfigState.READY)
    config = SimpleNamespace(
        repository=SimpleNamespace(directory=workspace),
        guards=(guards := WorkloadGuards()),
        workloads=guards.active,
        running_mounts=lambda: False,
        remote_referenced=guards.remote_referenced,
        reload=MagicMock(return_value=configuration_view),
    )
    monkeypatch.setattr("btclone.application.transfers.RemoteService", lambda c: None)
    service = TransferService(config)
    finished = run(
        state=TransferState.REVIEW, exit_code=0, finished_at="2026-10-22T18:18:23+00:00"
    )
    context = object()
    prepared = SimpleNamespace(context=object() if changed_context else context)
    service.prepared = prepared
    prepare = MagicMock(return_value=prepared)
    if issue != Issue.NONE:
        prepare.side_effect = OperationError(issue)
    elif changed_context:
        prepare.side_effect = OperationError(Issue.TRANSFER_REVIEW)
    monkeypatch.setattr("btclone.application.transfers.revalidate", prepare)
    service.process = SimpleNamespace(
        inspect=lambda: finished, context=context, catalog=None
    )
    result = service.poll()
    expected = (
        issue
        if issue != Issue.NONE
        else Issue.TRANSFER_REVIEW
        if changed_context
        else Issue.NONE
    )
    changed = expected in {
        Issue.CONFIG_CONFLICT,
        Issue.REMOTE_STALE,
        Issue.TRANSFER_REVIEW,
    }
    assert result.state == (
        TransferState.REVIEW
        if expected == Issue.NONE
        else TransferState.INTERRUPTED
        if changed
        else TransferState.FAILED
    )
    assert result.issue == (Issue.TRANSFER_REVIEW if changed else expected)
    assert result.exit_code == 0 and result.finished_at == finished.finished_at
    assert service.history() == (result,)
    assert not service.active()
    assert service.prepared is None
    assert bool(service.review) == (expected == Issue.NONE)
    assert service.take_configuration_view() is configuration_view
    assert service.take_configuration_view() is None
    config.reload.assert_called_once_with()
    assert service.poll() is None
    if expected != Issue.NONE:
        with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
            service.execute(result.run_id, confirmed=True)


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
