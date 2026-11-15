"""Failure evidence survives preparation, readback, retention and restart."""

import threading
import time
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from history_helpers import seed_history
from test_transfers import log_error, profile, run

from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState
from btclone.infrastructure.transfer_store import TransferStore
from btclone.ui.transfer_controller import TransferController


def service_for(workspace, monkeypatch):
    config = SimpleNamespace(
        cancel=threading.Event(),
        repository=SimpleNamespace(directory=workspace),
        guards=(guards := WorkloadGuards()),
        workloads=guards.active,
        remote_referenced=guards.remote_referenced,
        running_mounts=lambda: False,
        reload=MagicMock(),
    )
    monkeypatch.setattr("btclone.application.transfers.RemoteService", lambda c: None)
    return TransferService(config)


@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.parametrize(
    "issue", [Issue.CONFIG_ACCESS, Issue.CREDENTIAL, Issue.UNEXPECTED]
)
def test_preparation_failures_have_durable_safe_details(
    workspace, monkeypatch, preview, issue
):
    service = service_for(workspace, monkeypatch)
    p = profile()
    service.store.save(p)
    reviewed = run(profile=p, state=TransferState.REVIEW)
    prepared = object()
    service.review = reviewed, prepared, time.monotonic()
    service.preview_catalog = SimpleNamespace(
        complete=True, closed=False, run_id=reviewed.run_id
    )
    error = (
        RuntimeError("private-canary")
        if issue == Issue.UNEXPECTED
        else OperationError(issue)
    )
    monkeypatch.setattr(
        "btclone.application.transfers.prepare", MagicMock(side_effect=error)
    )
    monkeypatch.setattr(
        "btclone.application.transfers.revalidate", MagicMock(side_effect=error)
    )
    monkeypatch.setattr(service, "discard_preview", lambda: None)
    with pytest.raises(type(error)):
        if preview:
            service.preview(p.profile_id)
        else:
            service.execute(reviewed.run_id, confirmed=True)
    failed = TransferStore(workspace).history()[0]
    assert failed.state == TransferState.FAILED and failed.issue == issue
    assert failed.preview == preview and failed.finished_at
    assert not service.active() and service.review is None
    assert "private-canary" not in repr(service.history())


@pytest.mark.parametrize("preview", [False, True])
def test_readback_failure_cannot_consume_completed_error(
    workspace, monkeypatch, preview
):
    service = service_for(workspace, monkeypatch)
    failed = log_error(
        run(preview=preview, state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED),
        "Failed to copy: 503 Service Unavailable",
    )
    service.process = SimpleNamespace(inspect=lambda: failed, catalog=None)
    service.configurations.reload.side_effect = OperationError(Issue.CONFIG_ACCESS)
    with pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
        service.poll()
    assert not service.active() and service.review is None
    assert TransferStore(workspace).history() == (failed,)
    assert service.poll() == failed
    assert service.poll() is None
    service.configurations.reload.assert_called_once_with()


def test_preview_readback_failure_revokes_and_persists_review(workspace, monkeypatch):
    service = service_for(workspace, monkeypatch)
    reviewed = run(state=TransferState.REVIEW, exit_code=0)
    context = object()
    monkeypatch.setattr(
        "btclone.application.transfers.revalidate",
        lambda *args: SimpleNamespace(context=context),
    )
    service.process = SimpleNamespace(
        inspect=lambda: reviewed, catalog=None, context=context
    )
    service.prepared = SimpleNamespace(context=context)
    service.configurations.reload.side_effect = OperationError(Issue.CONFIG_ACCESS)
    with pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
        service.poll()
    assert service.review is None and not service.active()
    failed = service.poll()
    assert failed.state == TransferState.FAILED and failed.issue == Issue.CONFIG_ACCESS
    assert TransferStore(workspace).history() == (failed,)
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(reviewed.run_id, confirmed=True)


@pytest.mark.parametrize("raises", [False, True])
def test_final_readback_config_change_requires_new_preview_without_failure_dialog(
    workspace, monkeypatch, raises
):
    service = service_for(workspace, monkeypatch)
    reviewed = run(state=TransferState.REVIEW, exit_code=0)
    binding = object()
    context = SimpleNamespace(binding=binding)
    service.prepared = SimpleNamespace(context=context)
    monkeypatch.setattr(
        "btclone.application.transfers.revalidate",
        lambda *args: SimpleNamespace(context=context),
    )
    service.process = SimpleNamespace(
        inspect=lambda: reviewed, catalog=None, context=context
    )
    if raises:
        service.configurations.reload.side_effect = OperationError(
            Issue.CONFIG_CONFLICT
        )
    else:
        service.configurations.reload.return_value = ConfigView(
            binding, ConfigState.CHANGED
        )
    result = service.poll()
    assert (
        result.state == TransferState.INTERRUPTED
        and result.issue == Issue.TRANSFER_REVIEW
    )
    assert result.exit_code == 0 and not result.diagnostics
    assert service.review is None and not service.active()
    assert service.history() == (result,)
    assert service.take_configuration_view() == ConfigView(binding, ConfigState.CHANGED)
    assert service.poll() is None


@pytest.mark.parametrize("prune_on_restart", [False, True])
def test_history_prunes_old_results_regardless_of_outcome(workspace, prune_on_restart):
    store = TransferStore(workspace)
    p = profile()
    failed = log_error(
        run(profile=p, state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED),
        "Failed to copy: 423 Locked",
    )
    old = (
        failed,
        replace(failed, run_id=run().run_id, preview=False),
        run(profile=p, state=TransferState.INTERRUPTED, issue=Issue.OUTCOME_UNKNOWN),
        run(profile=p, state=TransferState.CANCELLED),
        replace(
            failed, run_id=run().run_id, state=TransferState.SUCCEEDED, issue=Issue.NONE
        ),
    )
    recent = (
        replace(failed, run_id=run().run_id),
        *(run(profile=p, state=TransferState.SUCCEEDED) for _ in range(199)),
    )
    seed_history(store, (*old, *recent[:-1]))
    if prune_on_restart:
        seed_history(store, recent[-1:])
        store = TransferStore(workspace)
        store.recover()
    else:
        store.record(recent[-1])
    assert store.history() == tuple(reversed(recent))
    assert not store.history(recent[0].run_id)


def test_polling_failure_retries_delivery_but_only_opens_one_error_dialog():
    owner = MagicMock(background=True)
    ui = SimpleNamespace(
        owner=owner,
        _=lambda text: text,
        recovery=MagicMock(),
        preparing=False,
        loaded=True,
        preview_dialog=None,
        poll_issue=Issue.NONE,
        view=MagicMock(),
        enable=MagicMock(),
    )
    TransferController.failed(ui, Issue.CONFIG_ACCESS)
    TransferController.failed(ui, Issue.CONFIG_ACCESS)
    assert not ui.loaded and not ui.preparing and not ui.review_id
    owner.error.assert_called_once_with(Issue.CONFIG_ACCESS)


@pytest.mark.parametrize("start_next_preview", [False, True])
def test_history_query_failure_preserves_completed_result_for_redelivery(
    start_next_preview,
):
    finished = log_error(run(state=TransferState.FAILED), "Failed to copy: 423 Locked")
    service = MagicMock()
    service.poll.return_value = finished
    service.history.side_effect = OperationError(Issue.STATE_STORAGE)
    scheduler = None
    if start_next_preview:
        scheduler = MagicMock()
        scheduler.advance.return_value = finished
        scheduler.tick.return_value = run(state=TransferState.PREVIEWING)
    ui = SimpleNamespace(
        service=service,
        owner=MagicMock(),
        history=MagicMock(before="cursor"),
        scheduling=SimpleNamespace(service=scheduler, dispatch=nullcontext),
        render=MagicMock(),
        failed=MagicMock(),
    )
    TransferController.reload(ui)
    work = ui.owner.submit.call_args.args[0]
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        work()
    assert service.completed == finished
    service.history.assert_called_once_with("cursor")


@pytest.mark.parametrize("storage_failure", [False, True])
def test_launch_error_survives_cleanup_or_storage_failure(
    workspace, monkeypatch, storage_failure
):
    service = service_for(workspace, monkeypatch)
    original_record = service.store.record
    catalog = MagicMock()
    if not storage_failure:
        catalog.close.side_effect = OperationError(Issue.CLEANUP)

    def process(context, original, roots, *, protected_config_dirs):
        worker = SimpleNamespace(process=None, catalog=catalog, run=original)

        def start(*args):
            worker.run = log_error(
                worker.run, "Failed to copy: 503 Service Unavailable"
            )
            if storage_failure:
                service.store.record = MagicMock(
                    side_effect=OperationError(Issue.STATE_STORAGE)
                )
            raise OperationError(Issue.CHECK_FAILED)

        worker.start = start
        return worker

    monkeypatch.setattr("btclone.application.transfers.TransferProcess", process)
    prepared = SimpleNamespace(
        context=SimpleNamespace(binding=SimpleNamespace(path="C:/config")),
        source="source",
        destination="destination",
        backup="",
        local_roots=(),
        protected_config_dirs=(),
    )
    with pytest.raises(
        OperationError, match=Issue.STATE_STORAGE if storage_failure else Issue.CLEANUP
    ):
        service._launch(profile(), prepared, preview=True)
    assert not service.active()
    if storage_failure:
        failed = service.completed
        service.store.record = original_record
        assert failed is not None
        assert service.poll() == failed
        assert service.completed is None
    failed = TransferStore(workspace).history()[0]
    assert failed.issue == Issue.CHECK_FAILED and failed.diagnostics[0].status == 503
    catalog.close.assert_called_once_with()


def test_execution_config_change_publishes_blocked_source_for_safe_readback(
    workspace, monkeypatch
):
    service = service_for(workspace, monkeypatch)
    p = profile()
    service.store.save(p)
    reviewed = run(profile=p, state=TransferState.REVIEW, exit_code=0)
    binding = object()
    previous = SimpleNamespace(context=SimpleNamespace(binding=binding))
    service.review = reviewed, previous, time.monotonic()
    service.preview_catalog = SimpleNamespace(
        complete=True, closed=False, run_id=reviewed.run_id
    )
    monkeypatch.setattr(
        "btclone.application.transfers.revalidate",
        MagicMock(side_effect=OperationError(Issue.CONFIG_CONFLICT)),
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(reviewed.run_id, confirmed=True)
    assert service.take_configuration_view() == ConfigView(binding, ConfigState.CHANGED)
    assert service.take_configuration_view() is None
    assert not service.active() and service.review is None
    assert len(service.history()) == 1
    assert service.history()[0].state == TransferState.INTERRUPTED
