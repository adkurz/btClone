"""Profile status is independent of global history pages and their retention."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from history_helpers import seed_history
from test_transfers import profile, run

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_queue import QueueSnapshot
from btclone.domain.transfers import TransferState
from btclone.infrastructure import transfer_migration
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.transfer_store import TransferStore, encode
from btclone.ui.transfer_controller import TransferController, TransferReadback


@pytest.mark.parametrize("before", ["", "older-page"])
def test_controller_loads_profile_results_independently_of_history_page(before):
    failed = run(state=TransferState.FAILED)
    newest = run(profile=replace(failed.profile, profile_id=str(uuid4())))
    service = MagicMock()
    service.queue.snapshot = QueueSnapshot(paused=True)
    service.poll.return_value = None
    service.profiles.return_value = (failed.profile, newest.profile)
    service.history.return_value = (newest,)
    service.latest.return_value = (newest, failed)
    ui = SimpleNamespace(
        service=service,
        owner=MagicMock(),
        history=MagicMock(before=before),
        queue=SimpleNamespace(storage_error=False),
        scheduling=SimpleNamespace(service=None),
        render=MagicMock(),
        failed=MagicMock(),
    )
    TransferController.reload(ui)
    result = ui.owner.submit.call_args.args[0]()
    assert result == TransferReadback(
        profiles=service.profiles.return_value,
        history=(newest,),
        latest=(newest, failed),
        queue=QueueSnapshot(paused=True),
    )
    service.history.assert_called_once_with(before)
    service.latest.assert_called_once_with()


def test_last_success_of_saved_profile_survives_unrelated_runs(workspace):
    store = TransferStore(workspace)
    p = profile()
    other = replace(p, profile_id=str(uuid4()))
    store.save(p)
    store.save(other)
    completed = run(profile=p, state=TransferState.SUCCEEDED, preview=False)
    store.record(completed)
    seed_history(
        store,
        (
            run(profile=other, state=TransferState.SUCCEEDED, preview=False)
            for _ in range(198)
        ),
    )
    for _ in range(3):
        store.record(run(profile=other, state=TransferState.SUCCEEDED, preview=False))
    newest = store.history()
    assert len(newest) == 200 and completed not in newest
    assert store.history(newest[-1].run_id) == (completed,)
    assert TransferStore(workspace).latest() == (newest[0], completed)


@pytest.mark.parametrize(
    "state", [TransferState.FAILED, TransferState.CANCELLED, TransferState.INTERRUPTED]
)
def test_old_profile_results_survive_pages_restart_rename_and_delete(workspace, state):
    store = TransferStore(workspace)
    p = profile()
    other = replace(p, profile_id=str(uuid4()))
    never = replace(p, profile_id=str(uuid4()))
    for item in (p, other, never):
        store.save(item)
    old = run(profile=p, state=state, preview=False, issue=Issue.TRANSFER_FAILED)
    store.record(old)
    seed_history(
        store,
        (
            run(profile=other, state=TransferState.SUCCEEDED, preview=False)
            for _ in range(198)
        ),
    )
    for _ in range(3):
        store.record(run(profile=other, state=TransferState.SUCCEEDED, preview=False))
    store = TransferStore(workspace)
    store.recover()
    assert store.latest() == (store.history()[0], old)
    store.save(replace(p, name="Renamed profile"))
    assert store.latest()[-1] == old  # UUID, not name or current profile snapshot.
    store.delete(p.profile_id)
    assert len(store.latest()) == 1
    assert old in store.history(store.history()[-1].run_id)
    store.record(run(profile=other, state=TransferState.SUCCEEDED, preview=False))
    assert not store.history(store.history()[-1].run_id)


def test_latest_uses_launch_order_and_updates_existing_run_without_reordering(
    workspace,
):
    store = TransferStore(workspace)
    p = profile()
    store.save(p)
    first = run(profile=p, started_at="2026-10-26T12:00:00+00:00")
    second = run(profile=p, started_at="2026-10-25T12:00:00+00:00")
    store.record(first)
    store.record(second)
    store.record(replace(first, state=TransferState.FAILED))
    assert store.latest() == (second,)
    final = replace(second, state=TransferState.SUCCEEDED, preview=False)
    store.record(final)
    assert store.latest() == (final,)


@pytest.mark.parametrize("state", [TransferState.REVIEW, TransferState.RUNNING])
def test_startup_recovers_profile_results_older_than_newest_history_page(
    workspace, state
):
    store = TransferStore(workspace)
    p = profile()
    other = replace(p, profile_id=str(uuid4()))
    store.save(p)
    store.save(other)
    old = run(profile=p, state=state, preview=state == TransferState.REVIEW)
    store.record(old)
    seed_history(
        store,
        (
            run(profile=other, state=TransferState.SUCCEEDED, preview=False)
            for _ in range(198)
        ),
    )
    for _ in range(3):
        store.record(run(profile=other, state=TransferState.SUCCEEDED, preview=False))
    store = TransferStore(workspace)
    store.recover()
    recovered = store.latest()[-1]
    assert recovered.run_id == old.run_id
    assert recovered.state == TransferState.INTERRUPTED and recovered.finished_at
    assert recovered.issue == (
        Issue.TRANSFER_REVIEW if old.preview else Issue.OUTCOME_UNKNOWN
    )


def test_newer_result_replaces_retention_of_old_clean_run(workspace):
    store = TransferStore(workspace)
    p = profile()
    other = replace(p, profile_id=str(uuid4()))
    store.save(p)
    store.save(other)
    old = run(profile=p, state=TransferState.SUCCEEDED, preview=False)
    store.record(old)
    seed_history(
        store,
        (
            run(profile=other, state=TransferState.SUCCEEDED, preview=False)
            for _ in range(198)
        ),
    )
    for _ in range(3):
        store.record(run(profile=other, state=TransferState.SUCCEEDED, preview=False))
    failed = run(profile=p, state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED)
    store.record(failed)
    assert store.latest()[0] == failed
    assert not store.history(store.history()[-1].run_id)


@pytest.mark.parametrize("fault", ["run_id", "payload", "index", "limit"])
def test_latest_rejects_corruption_missing_index_and_excess_profiles(workspace, fault):
    store = TransferStore(workspace)
    p = profile()
    store.save(p)
    original = run(profile=p)
    store.record(original)
    with store.connect() as db:
        if fault == "index":
            db.execute("DROP INDEX history_profile")
        elif fault == "run_id":
            db.execute("UPDATE history SET id='wrong'")
        elif fault == "payload":
            db.execute("UPDATE history SET value=json_set(value,'$.state','wrong')")
        else:
            for _ in range(128):
                item = replace(p, profile_id=str(uuid4()))
                result = run(profile=item)
                db.execute(
                    "INSERT INTO profiles VALUES (?,?)",
                    (item.profile_id, encode(item, 131072)),
                )
                db.execute(
                    "INSERT INTO history VALUES (?,?)",
                    (result.run_id, encode(result, 262144)),
                )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.latest()


def legacy_store(workspace):
    store = TransferStore(workspace)
    p = profile()
    store.save(p)
    original = run(profile=p, state=TransferState.FAILED, issue=Issue.TRANSFER_FAILED)
    store.record(original)
    with store.connect() as db:
        db.execute("DROP INDEX history_profile")
        db.execute("PRAGMA user_version=1")
    return store, p, original


def test_v1_migration_preserves_all_payloads_and_original_backup(workspace):
    store, p, original = legacy_store(workspace)
    store = TransferStore(workspace)
    assert store.profiles() == (p,) and store.latest() == store.history() == (original,)
    (backup,) = workspace.glob("transfers-v1-*.sqlite3.backup")
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("SELECT value FROM profiles").fetchone()[0] == encode(
            p, 131072
        )
        assert db.execute("SELECT value FROM history").fetchone()[0] == encode(
            original, 262144
        )
    with store.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 3
        plan = db.execute(
            "EXPLAIN QUERY PLAN SELECT rowid FROM history INDEXED BY history_profile "
            "WHERE json_extract(value,'$.profile.profile_id')=? ORDER BY rowid DESC LIMIT 1",
            (p.profile_id,),
        ).fetchall()
    assert any("SEARCH" in row[3] and "history_profile" in row[3] for row in plan)
    TransferStore(workspace)
    assert len(tuple(workspace.glob("transfers-v1-*.sqlite3.backup"))) == 1


@pytest.mark.parametrize("fault", ["backup", "deadline", "index"])
def test_migration_failures_keep_v1_and_all_original_records(
    workspace, monkeypatch, fault
):
    store, p, original = legacy_store(workspace)
    if fault == "backup":
        monkeypatch.setattr(
            transfer_migration,
            "create_state_file",
            MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)),
        )
    elif fault == "deadline":
        ticks = iter((0, 11))
        monkeypatch.setattr(transfer_migration.time, "monotonic", lambda: next(ticks))
    else:
        monkeypatch.setattr(
            transfer_migration, "PROFILE_INDEX", "CREATE INDEX broken ON missing(value)"
        )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        TransferStore(workspace)
    assert store.profiles() == (p,) and store.history() == (original,)
    with store.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='history_profile'"
        ).fetchone()


def test_latest_read_failure_retains_completed_result_for_retry():
    finished = run(state=TransferState.FAILED)
    service = MagicMock(completed=None)
    service.poll.return_value = finished
    service.latest.side_effect = OperationError(Issue.STATE_STORAGE)
    ui = SimpleNamespace(
        service=service,
        owner=MagicMock(),
        history=MagicMock(before=""),
        queue=SimpleNamespace(storage_error=False),
        scheduling=SimpleNamespace(service=None),
        render=MagicMock(),
        failed=MagicMock(),
    )
    TransferController.reload(ui)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        ui.owner.submit.call_args.args[0]()
    assert service.completed == finished


def test_missing_index_rolls_back_record_and_retention(workspace):
    store = TransferStore(workspace)
    old = run(state=TransferState.FAILED)
    store.record(old)
    with store.connect() as db:
        db.execute("DROP INDEX history_profile")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.record(run())
    assert store.history() == (old,)


def test_migration_backup_quota_preserves_every_original(workspace):
    store, p, original = legacy_store(workspace)
    for i in range(5):
        write_private(workspace / f"transfers-v1-{i}.sqlite3.backup", b"retained")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        TransferStore(workspace)
    assert store.profiles() == (p,) and store.history() == (original,)
    assert len(tuple(workspace.glob("transfers-v1-*.sqlite3.backup"))) == 5
