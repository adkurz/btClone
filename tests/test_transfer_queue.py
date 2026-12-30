"""Durable manual transfer admission, failure policy, ownership and restart."""

from dataclasses import replace
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_transfer_failures import service_for
from test_transfers import profile, run

from btclone.application.transfer_queue import TransferQueue
from btclone.application.transfers import TransferService
from btclone.domain.models import (
    Issue,
    OperationError,
    QueuePreferences,
    TransferLimits,
)
from btclone.domain.transfer_paths import TransferAccess
from btclone.domain.transfer_queue import MAX_ENTRIES, QueueResults, QueueState
from btclone.domain.transfers import TransferKind, TransferState
from btclone.infrastructure.settings import SqliteSettings
from btclone.infrastructure.transfer_process import TransferProcess
from btclone.infrastructure.transfer_store import TransferStore


@pytest.fixture
def queue(workspace):
    p = profile()
    binding = SimpleNamespace(
        config_id=p.config_id,
        path=r"C:\test.conf",
        source="explicit",
        cwd="C:\\",
        location_context=(),
    )
    store = TransferStore(workspace)
    service = SimpleNamespace(
        store=store,
        profile=lambda _: p,
        active=lambda: False,
        history=store.history,
        review=None,
        completed=None,
        cancel=Event(),
        start_queued=Mock(),
    )
    q = service.queue = TransferQueue(service)
    return q, p, binding


def test_order_holds_and_manual_resume_after_restart(queue):
    q, p, b = queue
    a, beta, c = [q.add(p, b).entries[-1] for _ in range(3)]
    assert q.change("first", c).entries == (c, a, beta)
    assert q.change("up", beta).entries == (c, beta, a)
    assert q.change("down", beta).entries == (c, a, beta)
    assert q.change("last", c).entries == (a, beta, c)
    held = q.change("hold", a).entries[0]
    assert q.snapshot.next_entry == beta
    q.change("pause", enabled=True)
    assert q.dispatch() is None
    q.change("pause", enabled=False)
    restored = TransferQueue(q.service)
    assert restored.snapshot.paused
    assert restored.snapshot.entries == (held, beta, c)
    restored.change("pause", enabled=False)
    assert restored.change("release", held).next_entry == a
    assert restored.change("remove", a).next_entry == beta
    assert restored.change("clear").entries == ()
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        q.change("clear")


def test_running_claim_survives_clear_and_crash(queue, workspace):
    q, p, b = queue
    settings = SqliteSettings(workspace)
    settings.save(
        replace(settings.load(), queue_preferences=QueuePreferences(auto_resume=True))
    )
    a = q.add(p, b).entries[0]
    beta = q.add(p, b).entries[1]
    q = TransferQueue(q.service, settings.load().queue_preferences)
    q.dispatch()
    assert q.snapshot.running.entry_id == a.entry_id
    assert q.dispatch() is None
    q.service.start_queued.assert_called_once_with(q.snapshot.running, predecessors=())
    q.finish(run(state=TransferState.SUCCEEDED))
    for action, entry in (("remove", a), ("hold", q.snapshot.running), ("up", beta)):
        with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
            q.change(action, entry)
    assert q.change("clear").entries == (q.snapshot.running,)
    restored = TransferQueue(q.service, settings.load().queue_preferences)
    (stopped,) = restored.snapshot.entries
    assert restored.snapshot.paused and stopped.state == QueueState.INTERRUPTED
    restored.change("pause", enabled=False)
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        restored.change("release", stopped)
    assert restored.dispatch() is None
    restored.change("remove", stopped)


@pytest.mark.parametrize("pause", [True, False])
@pytest.mark.parametrize("at_start", [True, False])
def test_failure_policy_and_recovery_of_durable_result(queue, pause, at_start):
    q, p, b = queue
    policy = QueuePreferences(pause_on_error=pause, auto_resume=True)
    q.configure(q.limits, policy)
    a, beta = q.add(p, b).entries[0], q.add(p, b).entries[1]

    def fail(active, *, predecessors):
        assert not predecessors
        q.service.store.record(
            run(profile=p, run_id=a.entry_id, state=TransferState.FAILED, preview=False)
        )
        if at_start:
            raise OperationError(Issue.TRANSFER_FAILED)

    q.service.start_queued.side_effect = fail
    if at_start:
        with pytest.raises(OperationError, match=Issue.TRANSFER_FAILED):
            q.dispatch()
    else:
        q.dispatch()
        q = TransferQueue(q.service, policy)
    assert q.snapshot.entries == (beta,)
    assert q.snapshot.paused is pause
    assert q.snapshot.results == QueueResults(failed=int(at_start))
    assert q.store.load().results == QueueResults()


def test_preparation_failure_needs_explicit_release(queue):
    q, p, b = queue
    a, beta = q.add(p, b).entries[0], q.add(p, b).entries[1]
    q.service.start_queued.side_effect = OperationError(Issue.CONFIG_CONFLICT)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        q.dispatch()
    blocked = q.snapshot.entries[0]
    assert blocked.issue == Issue.CONFIG_CONFLICT and q.snapshot.next_entry == beta
    assert q.snapshot.results == QueueResults(failed=1)
    assert q.change("release", blocked).next_entry == a
    assert q.snapshot.results == QueueResults(failed=1)
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        q.snapshot.update(blocked, None)
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        q.add(p, SimpleNamespace(config_id="different"))
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        q.add(replace(p, name="stale"), b)
    b.path += ".changed"
    with pytest.raises(OperationError, match=Issue.CONFIG_CONFLICT):
        a.require_source(b)
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        TransferService.start_queued(q.service, a)


@pytest.mark.parametrize("at_start", [True, False])
def test_staged_failure_keeps_queue_identity_on_history_retry(queue, at_start):
    q, p, b = queue
    entry = q.add(p, b).next_entry
    failed = run(
        profile=p,
        run_id=entry.entry_id if at_start else str(uuid4()),
        state=TransferState.FAILED,
        preview=False,
    )

    def stage(active, *, predecessors):
        if at_start:
            q.service.store.record(replace(failed, state=TransferState.RUNNING))
        q.service.completed = failed
        raise OperationError(Issue.STATE_STORAGE)

    q.service.start_queued.side_effect = stage
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        q.dispatch()
    assert q.snapshot.paused
    assert q.snapshot.last_completed_id == failed.run_id
    q.service.store.record(failed)
    q.finish(failed)
    assert q.snapshot.results == QueueResults(failed=1)


@pytest.mark.parametrize("preflight", [True, False])
def test_storage_outage_after_claim_frees_slot_without_relaunch(
    workspace, monkeypatch, preflight
):
    service = service_for(workspace, monkeypatch)
    q, p = service.queue, profile()
    binding = SimpleNamespace(
        config_id=p.config_id,
        path="C:/test.conf",
        source="explicit",
        cwd="C:/",
        location_context=(),
    )
    service.store.save(p)
    first, second = q.add_profiles((p, p), binding).entries
    with service.store.connect() as db:
        db.executescript("""
            CREATE TRIGGER fail_history BEFORE INSERT ON history
            BEGIN SELECT RAISE(ABORT, 'storage unavailable'); END;
            CREATE TRIGGER fail_cleanup BEFORE UPDATE ON manual_queue
            WHEN OLD.state = 'running'
            BEGIN SELECT RAISE(ABORT, 'storage unavailable'); END;
        """)

    def prepare(*args):
        if preflight:
            raise OperationError(Issue.CONFIG_CONFLICT)
        return SimpleNamespace(
            context=SimpleNamespace(binding=binding, rclone_version=""),
            access=None,
            source="source",
            destination="destination",
        )

    child = Mock()
    monkeypatch.setattr("btclone.application.transfers.prepare", prepare)
    monkeypatch.setattr("btclone.application.transfers.TransferProcess", child)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        q.dispatch()
    assert not service.active() and q.store.load().running.entry_id == first.entry_id
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        service.poll()
    assert q.snapshot.results == QueueResults()
    with service.store.connect() as db:
        db.execute("DROP TRIGGER fail_history")
        db.execute("DROP TRIGGER fail_cleanup")
    pending = service.poll()
    if preflight:
        assert pending.issue == Issue.CONFIG_CONFLICT
        assert q.snapshot.last_completed_id == pending.run_id
        q.finish(pending)
    else:
        assert pending is None
    assert service.poll() is None
    blocked, waiting = q.store.load().entries
    assert blocked.entry_id == first.entry_id and blocked.state == QueueState.BLOCKED
    assert waiting == second and q.has_slot() and q.store.load().paused
    assert q.dispatch() is None and q.snapshot.results == QueueResults(failed=1)
    assert q.change("pause", enabled=False).next_entry == second
    assert not q.change("clear").entries
    child.assert_not_called()


@pytest.mark.parametrize("terminal", [True, False])
def test_resume_rechecks_history_after_failed_claim_lookup(
    queue, monkeypatch, terminal
):
    q, p, binding = queue
    q.add(p, binding)
    first, second = q.add(p, binding).entries
    store = q.service.store

    def fail(active, *, predecessors):
        store.record(
            run(
                profile=p,
                run_id=active.entry_id,
                state=TransferState.FAILED if terminal else TransferState.RUNNING,
                preview=False,
            )
        )
        raise OperationError(Issue.TRANSFER_FAILED)

    q.service.start_queued.side_effect = fail
    with monkeypatch.context() as patch:
        patch.setattr(
            store, "history_run", Mock(side_effect=OperationError(Issue.STATE_STORAGE))
        )
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            q.dispatch()
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            q.change("pause", enabled=False)
        assert q.snapshot.running.entry_id == first.entry_id
    assert q.change("pause", enabled=False).next_entry == second
    assert not q.store.load().active_entries
    if terminal:
        assert q.snapshot.entries == (second,)
        assert q.snapshot.results == QueueResults(failed=1)
    else:
        interrupted, waiting = q.snapshot.entries
        assert interrupted.entry_id == first.entry_id
        assert interrupted.state == QueueState.INTERRUPTED and waiting == second
        with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
            q.change("release", interrupted)
    q.service.start_queued.assert_called_once()


def test_failed_claim_retry_preserves_other_child_completion(workspace, monkeypatch):
    service = service_for(workspace, monkeypatch)
    q, p = service.queue, profile()
    q.configure(TransferLimits(2))
    binding = SimpleNamespace(
        config_id=p.config_id,
        path="C:/test.conf",
        source="explicit",
        cwd="C:/",
        location_context=(),
    )
    service.store.save(p)
    entry = q.add(p, binding).next_entry
    done = run(preview=False, state=TransferState.SUCCEEDED)
    child = TransferProcess(
        SimpleNamespace(), replace(done, state=TransferState.RUNNING)
    )
    child.inspect = Mock(return_value=done)
    service.pool.add(child, TransferAccess())
    failure = OperationError(Issue.STATE_STORAGE)
    monkeypatch.setattr(service, "start_queued", Mock(side_effect=failure))
    with monkeypatch.context() as patch:
        patch.setattr(service.store, "history_run", Mock(side_effect=failure))
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            q.launch(entry)
        assert not q.has_slot()
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            service.poll()
        assert not service.active() and service.completed == done
    assert service.poll() == done
    assert service.poll() is None
    assert q.snapshot.results == QueueResults(failed=1)
    assert not q.snapshot.last_completed_id and q.snapshot.paused
    assert q.snapshot.entries[0].state == QueueState.BLOCKED
    child.inspect.assert_called_once()


def test_draft_requires_exact_complete_review(queue):
    q, p, b = queue
    (draft,) = q.add(p, b, draft=True).entries
    assert not q.snapshot.next_entry
    review = run(profile=p, temporary=True, state=TransferState.REVIEW)
    service = q.service
    service.revoke_review = Mock()
    service.preview_catalog = SimpleNamespace(
        run_id=review.run_id, complete=True, closed=False
    )
    service.review = review, SimpleNamespace(context=SimpleNamespace(binding=b)), 0
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        q.approve(str(uuid4()))
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        q.approve(review.run_id, replace(draft, profile=profile()))
    service.preview_catalog.complete = False
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        q.approve(review.run_id, draft)
    service.preview_catalog.complete = True
    assert q.approve(review.run_id, draft).next_entry.temporary
    assert q.approve(review.run_id).entries[1].temporary
    service.revoke_review.assert_called_with(review.run_id)


def test_saved_preview_queue_rechecks_profile_and_rejects_resync(queue):
    q, p, binding = queue
    service = q.service
    service.revoke_review = lambda identity: TransferService.revoke_review(
        service, identity
    )
    prepared = SimpleNamespace(context=SimpleNamespace(binding=binding))
    preview = run(profile=p, state=TransferState.REVIEW)
    catalog = service.preview_catalog = SimpleNamespace(
        run_id=preview.run_id, complete=True, closed=False
    )
    (draft,) = q.add(p, binding, draft=True).entries
    service.review = preview, prepared, 0
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        q.approve(preview.run_id, draft)
    assert service.review is None
    service.review = replace(preview, profile=replace(p, name="changed")), prepared, 0
    with pytest.raises(OperationError, match=Issue.QUEUE_CHANGED):
        q.approve(preview.run_id)
    assert service.review is None
    bisync = replace(p, kind=TransferKind.BISYNC)
    service.profile = lambda _: bisync
    preview = replace(preview, profile=bisync)
    service.review = replace(preview, bisync_resync="default"), prepared, 0
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        q.approve(preview.run_id)
    assert service.review is None and q.snapshot.entries == (draft,)
    service.review = preview, prepared, 0
    job = q.approve(preview.run_id).next_entry
    assert job.profile == bisync and not job.temporary
    assert job.entry_id != catalog.run_id and service.review is None
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        q.approve(preview.run_id)
    assert q.snapshot.entries == (draft, job)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE manual_queue SET position=2",
        "UPDATE manual_queue SET source_key='bogus'",
        "UPDATE manual_queue SET temporary=2",
        "UPDATE manual_queue SET state='review'",
        "UPDATE manual_queue SET state='running'",
        "UPDATE queue_settings SET revision=-1",
        "DELETE FROM queue_settings",
    ],
)
def test_invalid_persistent_state_never_grants_execution(queue, sql):
    q, p, b = queue
    q.add(p, b)
    q.add(p, b)
    with q.service.store.connect() as db:
        db.execute(sql)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        TransferQueue(q.service)
    q.service.start_queued.assert_not_called()


def test_bounded_and_transactional(queue):
    q, p, b = queue
    for _ in range(MAX_ENTRIES):
        q.add(p, b)
    with pytest.raises(OperationError, match=Issue.QUEUE_FULL):
        q.add(p, b)
    original = q.snapshot
    with q.service.store.connect() as db:
        db.execute("DELETE FROM manual_queue WHERE position=0")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        q.dispatch()
    assert q.snapshot == original
    q.service.start_queued.assert_not_called()
