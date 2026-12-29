"""Failure evidence survives preparation, readback, retention and restart."""

import io
import json
import threading
import time
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import DEFAULT, MagicMock
from uuid import uuid4

import pytest
from history_helpers import seed_history
from test_scheduling import NOW
from test_scheduling import schedule as schedule
from test_transfers import log_error, profile, run

from btclone.application.scheduling import Scheduler
from btclone.application.transfer_queue import repeatable
from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.models import Issue, OperationError
from btclone.domain.scheduling import OccurrenceState, ScheduleState, Trigger
from btclone.domain.transfer_paths import TransferAccess
from btclone.domain.transfers import TransferFailureStage, TransferKind, TransferState
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import TransferStore
from btclone.ui.scheduling import SchedulingController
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
        "btclone.application.transfers.prepare", MagicMock(side_effect=error)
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
    assert failed.failure_stage == TransferFailureStage.PREPARE
    assert not service.active() and service.review is None
    assert "private-canary" not in repr(service.history())


@pytest.mark.parametrize(
    "action,resync",
    [("start", "newer"), ("preview", "path1"), ("execute", "default"), ("start", "")],
)
def test_bisync_preparation_failure_preserves_repeat_policy_after_restart(
    workspace, monkeypatch, schedule, action, resync
):
    service = service_for(workspace, monkeypatch)
    p = replace(schedule.profile, kind=TransferKind.BISYNC)
    service.store.save(p)
    monkeypatch.setattr(
        "btclone.application.transfers.prepare",
        MagicMock(side_effect=OperationError(Issue.CONFIG_ACCESS)),
    )
    if action == "execute":
        review = run(profile=p, state=TransferState.REVIEW, bisync_resync=resync)
        service.review = review, object(), time.monotonic()
        service.preview_catalog = SimpleNamespace(
            complete=True, closed=False, run_id=review.run_id
        )
    with pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
        if action == "execute":
            service.execute(review.run_id, confirmed=True)
        elif action == "preview":
            service.preview(p.profile_id, bisync_resync=resync)
        else:
            service.start(p.profile_id, bisync_resync=resync)

    reopened = service_for(workspace, monkeypatch)
    (failed,) = reopened.history()
    assert failed.failure_stage == TransferFailureStage.PREPARE
    assert failed.preview == (action == "preview")
    assert failed.bisync_resync == resync
    binding = SimpleNamespace(
        config_id=p.config_id,
        source=schedule.source,
        path=schedule.path,
        cwd=schedule.cwd,
        location_context=schedule.location_context,
    )
    if resync:
        assert not repeatable(failed)
        with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
            reopened.queue.repeat(failed, binding)
        assert not reopened.queue.store.load().entries
    else:
        assert reopened.queue.repeat(failed, binding).next_entry.profile == p


@pytest.mark.parametrize("preview", [False, True])
def test_readback_failure_cannot_consume_completed_error(
    workspace, monkeypatch, preview
):
    service = service_for(workspace, monkeypatch)
    failed = log_error(
        run(preview=preview, state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED),
        "Failed to copy: 503 Service Unavailable",
    )
    process = TransferProcess(SimpleNamespace(), failed)
    message = "Failed to copy: 503 Service Unavailable\nsession-canary"
    another = "The provider returned a second message: 503 Service Unavailable"
    for original in (message, another):
        process._read_log(json.dumps({"level": "error", "msg": original}).encode())
    process.inspect = lambda: failed
    service.pool.add(process, TransferAccess())
    service.configurations.reload.side_effect = OperationError(Issue.CONFIG_ACCESS)
    with pytest.raises(OperationError, match=Issue.CONFIG_ACCESS):
        service.poll()
    assert service.error_output(failed.run_id) == ((message, another), False)
    assert b"session-canary" not in service.store.path.read_bytes()
    reopened = service_for(workspace, monkeypatch)
    assert reopened.history() == (failed,)
    assert reopened.error_output(failed.run_id) == ((), False)
    assert not service.active() and service.review is None
    assert TransferStore(workspace).history() == (failed,)
    assert service.poll() == failed
    assert service.poll() is None
    service.configurations.reload.assert_called_once_with()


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


@pytest.mark.parametrize("start_next_transfer", [False, True])
def test_history_query_failure_preserves_completed_result_for_redelivery(
    start_next_transfer,
):
    finished = log_error(run(state=TransferState.FAILED), "Failed to copy: 423 Locked")
    service = MagicMock(completed=None)
    service.poll.return_value = finished
    service.history.side_effect = OperationError(Issue.STATE_STORAGE)
    scheduler = None
    if start_next_transfer:
        scheduler = MagicMock()
        scheduler.advance.return_value = finished
        scheduler.tick.return_value = run(state=TransferState.RUNNING, preview=False)
    ui = SimpleNamespace(
        service=service,
        owner=MagicMock(),
        history=MagicMock(before="cursor"),
        queue=SimpleNamespace(storage_error=False),
        render=MagicMock(),
        failed=MagicMock(),
    )
    ui.scheduling = SchedulingController(ui, scheduler)
    TransferController.reload(ui)
    work = ui.owner.submit.call_args.args[0]
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        work()
    assert service.completed == finished
    service.history.assert_called_once_with("cursor")


def test_success_event_survives_a_partial_schedule_write(
    workspace, monkeypatch, schedule
):
    service = service_for(workspace, monkeypatch)
    predecessor = replace(schedule.profile, profile_id=str(uuid4()), name="predecessor")
    second = replace(schedule.profile, profile_id=str(uuid4()), name="second")
    for item in (predecessor, schedule.profile, second):
        service.store.save(item)
    service.configurations.verified_active = lambda: SimpleNamespace(
        config_id=schedule.profile.config_id,
        path=schedule.path,
        cwd=schedule.cwd,
        source=schedule.source,
        location_context=schedule.location_context,
    )
    scheduler = Scheduler(service)
    for item in (schedule.profile, second):
        scheduler.save(
            replace(
                schedule,
                profile=item,
                trigger=Trigger.SUCCESS,
                after_profile=predecessor.profile_id,
            ),
            NOW,
        )
    finished = run(profile=predecessor, state=TransferState.SUCCEEDED, preview=False)
    process = TransferProcess(SimpleNamespace(), finished)
    process.inspect = lambda: finished
    service.pool.add(process, TransferAccess())
    ui = SimpleNamespace(
        service=service,
        owner=MagicMock(),
        history=MagicMock(before=""),
        queue=SimpleNamespace(storage_error=False),
        render=MagicMock(),
        failed=MagicMock(),
    )
    ui.scheduling = SchedulingController(ui, scheduler)
    TransferController.reload(ui)
    work = ui.owner.submit.call_args.args[0]
    save = scheduler.store.save
    with monkeypatch.context() as fault:
        fault.setattr(
            scheduler.store,
            "save",
            MagicMock(
                side_effect=[
                    DEFAULT,
                    OperationError(Issue.STATE_STORAGE),
                ],
                wraps=save,
            ),
        )
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            work()

    assert service.completed == finished
    assert service.history() == (finished,)
    assert sum(s.event_run == finished.run_id for s in scheduler.store.schedules()) == 1
    assert scheduler.store.history() == ()
    with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
        service.preview(predecessor.profile_id)

    start = MagicMock(
        side_effect=lambda item, *, reset_cancel: run(
            profile=item, preview=False, state=TransferState.RUNNING
        )
    )
    monkeypatch.setattr(service, "start", start)
    result = work()
    assert result.completed == finished and result.run is not None
    scheduler.advance(replace(result.run, state=TransferState.SUCCEEDED))
    next_run = scheduler.tick(event=finished)
    assert next_run is not None
    scheduler.advance(replace(next_run, state=TransferState.SUCCEEDED))
    assert scheduler.tick(event=finished) is None
    assert start.call_count == 2
    assert {o.schedule_id for o in scheduler.store.history()} == {
        schedule.schedule_id,
        second.profile_id,
    }


def test_scheduler_exception_preserves_a_newer_pending_launch_failure():
    finished = run(state=TransferState.SUCCEEDED, preview=False)
    failed = run(state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED)
    service = MagicMock(completed=None)
    service.poll.return_value = finished
    scheduler = MagicMock()
    scheduler.advance.return_value = finished

    def dispatch_failed(*, event, dispatch, reset_cancel):
        service.completed = failed
        raise OperationError(Issue.STATE_STORAGE)

    scheduler.tick.side_effect = dispatch_failed
    ui = SimpleNamespace(
        service=service,
        owner=MagicMock(),
        history=MagicMock(before=""),
        queue=SimpleNamespace(storage_error=False),
        render=MagicMock(),
        failed=MagicMock(),
    )
    ui.scheduling = SchedulingController(ui, scheduler)
    TransferController.reload(ui)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        ui.owner.submit.call_args.args[0]()
    assert service.completed == failed


@pytest.mark.parametrize("storage_failure", [False, True])
def test_launch_error_survives_cleanup_or_storage_failure(
    workspace, monkeypatch, storage_failure
):
    service = service_for(workspace, monkeypatch)
    original_record = service.store.record
    catalog = MagicMock()
    if not storage_failure:
        catalog.close.side_effect = OperationError(Issue.CLEANUP)

    def process(context, original, roots):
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
        context=SimpleNamespace(
            binding=SimpleNamespace(path="C:/config"), rclone_version="1.76.0"
        ),
        source="source",
        destination="destination",
        backup="",
        access=TransferAccess(),
        local_roots=(),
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
    assert failed.failure_stage == TransferFailureStage.START
    assert failed.rclone_version == "1.76.0"
    catalog.close.assert_called_once_with()


@pytest.mark.parametrize(
    "preview, exit_at_failure", [(False, None), (True, None), (True, 0)]
)
def test_launch_error_survives_owned_child_teardown(
    workspace, monkeypatch, preview, exit_at_failure
):
    service = service_for(workspace, monkeypatch)
    p = profile()
    child = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    child.poll.return_value = exit_at_failure
    tree = MagicMock()
    reader = MagicMock()
    reader.is_alive.return_value = True
    catalog = MagicMock(finalized=False) if preview else None

    def start(process, *_args):
        process.process, process.tree, process.catalog = child, tree, catalog
        process.readers.append(reader)
        raise OperationError(Issue.CHECK_FAILED)

    prepared = SimpleNamespace(
        context=SimpleNamespace(
            binding=SimpleNamespace(path="C:/config"), rclone_version="1.76.0"
        ),
        source="source",
        destination="destination",
        backup="",
        access=TransferAccess(),
        local_roots=(),
    )
    monkeypatch.setattr(TransferProcess, "start", start)
    monkeypatch.setattr("btclone.application.transfers.prepare", lambda *_: prepared)

    launch = service.preview if preview else service.start
    with pytest.raises(OperationError, match=Issue.CHECK_FAILED):
        launch(p)
    tree.close.assert_called_once()
    initial = service.history()[0]
    assert initial.state == TransferState.FAILED
    assert initial.issue == Issue.CHECK_FAILED
    assert initial.failure_stage == TransferFailureStage.START

    if not preview:
        service.cancel.set()
    assert service.poll() is None
    assert service.active() and service.history() == (initial,)
    child.poll.return_value = 0
    assert service.poll() is None
    assert service.active() and not child.stderr.closed
    service.process._read(
        io.BytesIO(b'{"level":"error","msg":"503 Service Unavailable"}\n'), False
    )
    reader.is_alive.return_value = False

    failed = service.poll()
    assert failed is not None and failed.run_id == initial.run_id
    assert failed.state == TransferState.FAILED and failed.issue == initial.issue
    assert failed.failure_stage == initial.failure_stage and failed.exit_code == 0
    assert failed.diagnostics[0].status == 503
    assert not service.active() and service.review is None and child.stderr.closed
    assert TransferStore(workspace).history() == (failed,)
    if catalog is not None:
        assert catalog.finish.call_args.args[0] is False


@pytest.mark.parametrize("history_failure", [False, True])
def test_scheduled_start_failure_releases_claim_after_teardown(
    workspace, monkeypatch, schedule, history_failure
):
    service = service_for(workspace, monkeypatch)
    second = replace(
        schedule, profile=replace(schedule.profile, profile_id=str(uuid4()))
    )
    for item in (schedule, second):
        service.store.save(item.profile)
    binding = SimpleNamespace(
        config_id=schedule.profile.config_id,
        path=schedule.path,
        cwd=schedule.cwd,
        source=schedule.source,
        location_context=schedule.location_context,
    )
    service.configurations.verified_active = lambda: binding
    prepared = SimpleNamespace(
        context=SimpleNamespace(binding=binding, rclone_version="1.76.0"),
        source=schedule.profile.source.path,
        destination=schedule.profile.destination.path,
        backup="",
        access=TransferAccess(),
        local_roots=(),
    )
    monkeypatch.setattr("btclone.application.transfers.prepare", lambda *_: prepared)
    scheduler = Scheduler(service)
    due = NOW + timedelta(hours=1)
    scheduler.save(schedule, NOW)
    scheduler.save(second, due)
    child = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    child.poll.return_value = None
    reader = MagicMock()
    reader.is_alive.return_value = True
    with monkeypatch.context() as fault:

        def fail_start(process, *_args):
            process.process, process.tree = child, MagicMock()
            process.readers.append(reader)
            if history_failure:
                fault.setattr(
                    service.store,
                    "record",
                    MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
                )
            raise OperationError(Issue.CHECK_FAILED)

        fault.setattr(TransferProcess, "start", fail_start)
        launch_issue = Issue.STATE_STORAGE if history_failure else Issue.CHECK_FAILED
        with pytest.raises(OperationError, match=launch_issue):
            scheduler.tick(due)

    pending = scheduler.store.history()[0]
    assert (
        scheduler.current == pending and pending.run_id == service.history()[0].run_id
    )
    assert scheduler.suspended == history_failure
    assert service.poll() is None and service.active()
    assert scheduler.tick(due + timedelta(hours=1)) is None
    child.poll.return_value = 0
    assert service.poll() is None and service.active()
    reader.is_alive.return_value = False

    failed = service.poll()
    assert (
        failed is not None and failed.run_id == pending.run_id and not service.active()
    )
    assert failed.failure_stage == TransferFailureStage.START
    assert failed.state == TransferState.FAILED and failed.issue == Issue.CHECK_FAILED
    assert scheduler.advance(failed) == failed
    assert scheduler.current is None
    assert scheduler.store.history() == (
        replace(pending, state=OccurrenceState.FAILED, issue=Issue.CHECK_FAILED),
    )
    saved = {item.schedule_id: item for item in scheduler.store.schedules()}
    assert saved[schedule.schedule_id].state == ScheduleState.PAUSED
    assert saved[schedule.schedule_id].issue == launch_issue
    assert saved[second.schedule_id].state == ScheduleState.ENABLED
    scheduler.save(replace(schedule, state=ScheduleState.DISABLED), due)
    monkeypatch.setattr(TransferProcess, "start", MagicMock())
    next_run = scheduler.tick(due + timedelta(hours=1))
    if history_failure:
        assert scheduler.suspended and next_run is None
    else:
        assert next_run is not None and next_run.profile == second.profile
