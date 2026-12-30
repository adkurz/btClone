"""Negative paths for transfer inputs, state retention, parsing and ownership."""

import io
import json
import threading
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from history_helpers import seed_history

from btclone.application import transfer_safety
from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_paths import TransferAccess, overlap
from btclone.domain.transfers import (
    Endpoint,
    TransferKind,
    TransferMetrics,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.infrastructure import transfer_process
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.paths import prepare_directory
from btclone.infrastructure.transfer_process import TransferProcess, arguments, metrics
from btclone.infrastructure.transfer_store import TransferStore, decode


def profile():
    return TransferProfile.new(
        str(uuid4()), "fixture", Endpoint("C:\\source"), Endpoint("C:\\destination")
    )


def log_error(run, message, **fields):
    """Inject one structured rclone error through the production parser."""
    from btclone.infrastructure.transfer_diagnostics import retain_log

    return retain_log(run, {"level": "error", "msg": message, **fields})


def run(**values):
    return replace(
        TransferRun(
            str(uuid4()),
            profile(),
            TransferState.PREVIEWING,
            datetime.now(UTC).isoformat(),
        ),
        **values,
    )


@pytest.mark.parametrize(
    "values",
    [
        {"name": ""},
        {"name": "x\nprivate"},
        {"profile_id": "invalid"},
        {"profile_id": str(uuid4()).upper()},
        {"kind": "sync"},
        {"transfers": 0},
        {"transfers": True},
        {"checkers": 2**63},
        {"checkers": "4"},
        {"bandwidth": -1},
        {"bandwidth": 1.5},
        {"max_delete": True},
        {"max_delete": -2},
        {"max_delete": 2**63},
        {"checksum": 1},
        {"includes": ("x",) * 101},
        {"excludes": ["x"]},
        {"includes": ("x\n",)},
        {"excludes": ("x" * 1025,)},
        {"backup": Endpoint("versions", str(uuid4()))},
    ],
)
def test_invalid_profile(values):
    with pytest.raises((ValueError, TypeError)):
        replace(profile(), **values)


@pytest.mark.parametrize(
    "path",
    [
        "",
        "relative",
        "C:\\",
        "C:\\x\\..\\y",
        "C:\\x:secret",
        "\\\\server\\share\\x",
        "C:\\x\nprivate",
    ],
)
def test_invalid_local_endpoint(path):
    with pytest.raises(ValueError):
        Endpoint(path)


@pytest.mark.parametrize("path", ["/root", "../x", "x/../y", "a:b", "a\\b", "x\0y"])
def test_invalid_remote_endpoint(path):
    with pytest.raises(ValueError):
        Endpoint(path, str(uuid4()))


def test_equal_endpoints_and_malformed_counters():
    p = profile()
    with pytest.raises(ValueError):
        replace(p, destination=p.source)
    for kwargs in (
        {"bytes": -1},
        {"errors": True},
        {"total": 2**64},
        {"speed": float("nan")},
        {"eta": "private"},
    ):
        with pytest.raises(ValueError):
            TransferMetrics(**kwargs)
    for kwargs in (
        {"state": "running"},
        {"preview": 1},
        {"started_at": ""},
        {"started_at": "2026-01-01"},
        {"finished_at": "2026-01-01"},
        {"exit_code": "secret"},
        {"added": -1},
    ):
        with pytest.raises(ValueError):
            run(**kwargs)


def test_report_review_deletion_limit_and_no_snapshot_claim():
    r = run(
        profile=replace(profile(), kind=TransferKind.MOVE),
        added=2,
        changed=1,
        matched=3,
    )
    assert r.source_removals == 6
    assert run().source_removals == 0
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        r.require_review()
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        run(state=TransferState.REVIEW, report_errors=1).require_review()
    r = run(
        state=TransferState.REVIEW,
        profile=replace(profile(), kind=TransferKind.SYNC, max_delete=0),
        removed=1,
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        r.require_review()
    replace(r, profile=replace(r.profile, max_delete=1)).require_review()
    replace(
        r, profile=replace(r.profile, max_delete=-1), removed=2**63 - 1
    ).require_review()


def test_legacy_temporary_bisync_remains_readable_without_start_authority(workspace):
    review = run(
        profile=replace(profile(), kind=TransferKind.BISYNC),
        state=TransferState.REVIEW,
        temporary=True,
        bisync_resync="path1",
    )
    store = TransferStore(workspace)
    store.record(review)
    (retained,) = store.history()
    assert retained == review
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        retained.require_review()


@pytest.mark.parametrize(
    "state", [TransferState.SUCCEEDED, TransferState.FAILED, TransferState.RUNNING]
)
def test_temporary_history_hides_consumed_reviews_across_pages_and_restart(
    workspace, state
):
    store = TransferStore(workspace)
    review = run(temporary=True, state=TransferState.REVIEW)
    expired = replace(
        review,
        run_id=str(uuid4()),
        state=TransferState.INTERRUPTED,
        issue=Issue.TRANSFER_REVIEW,
    )
    failed_preview = run(
        profile=review.profile, temporary=True, state=TransferState.FAILED
    )
    other_draft = replace(review.profile, profile_id=str(uuid4()))
    unstarted = run(profile=other_draft, temporary=True, state=TransferState.REVIEW)
    saved_review = run(state=TransferState.REVIEW)
    saved_execution = run(
        profile=saved_review.profile, preview=False, state=TransferState.SUCCEEDED
    )
    store.save(saved_review.profile)
    seed_history(
        store,
        (expired, failed_preview, review, unstarted, saved_review, saved_execution),
    )
    assert review in store.history() and expired in store.history()

    execution = run(profile=review.profile, temporary=True, preview=False, state=state)
    store.record(execution)
    visible = (saved_execution, saved_review, unstarted, failed_preview)
    assert store.history() == (execution, *visible)
    assert store.history(execution.run_id) == visible

    reopened = TransferStore(workspace)
    reopened.recover()
    assert tuple(item.run_id for item in reopened.history()) == (
        execution.run_id,
        *(item.run_id for item in visible),
    )
    if state == TransferState.RUNNING:
        recovered = reopened.history()[0]
        assert recovered.state == TransferState.INTERRUPTED
        assert recovered.issue == Issue.OUTCOME_UNKNOWN


@pytest.mark.parametrize("limit", [None, -1, 0, 7, 1000000])
def test_sync_deletion_limit_persistence_and_execution(workspace, limit):
    store = TransferStore(workspace)
    assert profile().max_delete is None
    p = replace(profile(), kind=TransferKind.SYNC, max_delete=limit)
    store.save(p)
    assert TransferStore(workspace).profiles() == (p,)
    for preview in (True, False):
        args = arguments(run(profile=p, preview=preview), "s", "d", "")
        if preview or limit is None:
            assert "--max-delete" not in args
        else:
            assert args[args.index("--max-delete") + 1] == str(limit)


@pytest.mark.parametrize("kind", list(TransferKind))
@pytest.mark.parametrize("preview", [False, True])
def test_default_transfer_delegates_tuning_to_rclone(kind, preview):
    p = replace(profile(), kind=kind)
    assert (p.bandwidth, p.transfers, p.checkers, p.max_delete) == (None,) * 4
    assert not p.includes and not p.excludes and not p.checksum and p.backup is None
    args = arguments(run(profile=p, preview=preview), "s", "d", "")
    for flag in (
        "--transfers",
        "--checkers",
        "--bwlimit",
        "--max-delete",
        "--low-level-retries",
        "--timeout",
        "--contimeout",
        "--max-backlog",
        "--delete-after",
        "--checksum",
        "--backup-dir",
        "--include",
        "--exclude",
        "--filter",
    ):
        assert flag not in args
    if preview and kind != TransferKind.BISYNC:
        assert args[args.index("--retries") + 1] == "1"
        assert "--combined" in args
    else:
        assert "--retries" not in args and "--combined" not in args


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"transfers": 2, "checkers": 4, "bandwidth": 0, "max_delete": -1},
        {"transfers": 16, "checkers": 32, "bandwidth": 1234, "max_delete": 0},
    ],
)
def test_default_and_legacy_explicit_settings_survive_reopen(workspace, values):
    store = TransferStore(workspace)
    p = replace(profile(), **values)
    store.save(p)
    r = run(profile=p)
    store.record(r)
    reopened = TransferStore(workspace)
    assert reopened.profiles() == (p,)
    assert reopened.history() == (r,)
    args = arguments(replace(r, preview=False), "s", "d", "")
    for key in ("transfers", "checkers"):
        if key in values:
            assert args[args.index("--" + key) + 1] == str(values[key])
    if "bandwidth" in values:
        assert args[args.index("--bwlimit") + 1] == str(values["bandwidth"]) + "B"


@pytest.mark.parametrize("checksum", [False, True])
def test_saved_checksum_setting_survives_future_upstream_default_changes(checksum):
    args = arguments(run(profile=replace(profile(), checksum=checksum)), "s", "d", "")
    assert ("--checksum" in args) is checksum
    assert ("--checksum=false" in args) is not checksum


@pytest.mark.parametrize("kind", list(TransferKind))
@pytest.mark.parametrize("preview", [False, True])
def test_version_backups_keep_remote_roots_relative(kind, preview):
    r = run(profile=replace(profile(), kind=kind), preview=preview)
    bisync = kind == TransferKind.BISYNC
    args = arguments(
        r,
        "first:src",
        "second:dst",
        "second:",
        source_backup="first:" if bisync else "",
    )
    flag = "--backup-dir2" if bisync else "--backup-dir"
    assert args[args.index(flag) + 1] == "second:" + r.run_id
    if bisync:
        assert args[args.index("--backup-dir1") + 1] == "first:" + r.run_id


@pytest.mark.parametrize(
    ("root", "prefix"),
    [
        ("remote:sub/versions/", "remote:sub/versions/"),
        ("C:\\versions\\", "C:\\versions/"),
    ],
)
def test_version_backups_keep_one_separator_below_root(root, prefix):
    r = run()
    args = arguments(r, "s", "d", root)
    assert args[args.index("--backup-dir") + 1] == prefix + r.run_id


def test_scoped_typed_arguments_and_unknown_metrics():
    r = run(
        profile=replace(
            profile(),
            kind=TransferKind.SYNC,
            bandwidth=1024,
            checksum=True,
            includes=("*.txt",),
            excludes=("private/**",),
        )
    )
    args = arguments(r, "source", "destination", "backup")
    assert "--max-delete" not in args
    assert "--dry-run" in args and "--checksum" in args
    assert args[args.index("--bwlimit") + 1] == "1024B"
    assert args[args.index("--backup-dir") + 1] == "backup/" + r.run_id
    filters = ["--filter", "- private/**", "--filter", "+ *.txt", "--filter", "- /**"]
    assert args[-len(filters) :] == filters
    assert "--include" not in args and "--exclude" not in args
    actual = arguments(replace(r, preview=False), "s", "d", "")
    assert "--dry-run" not in actual
    assert "--max-delete" not in actual
    assert actual[-len(filters) :] == filters
    assert metrics({}) == TransferMetrics()
    for invalid in (None, True, -1, "private", float("inf"), 2**1000):
        assert metrics({"bytes": invalid, "speed": invalid}).bytes is None
        assert metrics({"bytes": invalid, "speed": invalid}).speed is None
    assert metrics({"bytes": 42, "speed": 1.5}).bytes == 42
    move_args = arguments(
        replace(r, profile=replace(r.profile, kind=TransferKind.MOVE)), "s", "d", ""
    )
    assert move_args[move_args.index("--disable") + 1] == "DirMove"


def test_store_roundtrip_retention_and_restart_no_replay(workspace):
    prepare_directory(workspace)
    store = TransferStore(workspace)
    p = profile()
    store.save(p)
    assert TransferStore(workspace).profiles() == (p,)
    seed_history(store, (run(profile=p) for _ in range(198)))
    for _ in range(4):
        store.record(run(profile=p))
    assert len(store.history()) == 200
    store.recover()
    assert all(
        r.state == TransferState.INTERRUPTED and r.issue == Issue.TRANSFER_REVIEW
        for r in store.history()
    )
    complete = run(state=TransferState.SUCCEEDED, preview=False)
    store.record(complete)
    store.recover()
    assert store.history()[0] == complete
    review = run(state=TransferState.REVIEW)
    store.record(review)
    store.recover()
    assert store.history()[0].state == TransferState.INTERRUPTED
    store.delete(p.profile_id)
    assert not store.profiles() and store.history()


def test_storage_limits_reject_before_writing_and_preserve_unicode(workspace):
    prepare_directory(workspace)
    store = TransferStore(workspace)
    p = replace(profile(), name="Übertragung 日本語", includes=("ä/*.txt",))
    store.save(p)
    r = run(profile=p)
    store.record(r)
    huge = replace(
        p, includes=("日本語" * 340,) * 100, excludes=("日本語" * 340,) * 100
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        store.save(huge)
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        store.record(replace(r, profile=huge))
    assert store.profiles() == (p,) and store.history() == (r,)
    with pytest.raises(ValueError):
        replace(p, name="\ud800")


@pytest.mark.parametrize(
    "value",
    ["invalid", "{}", "[]", "x" * 262145],
    ids=["json", "object", "list", "oversize"],
)
def test_corrupt_transfer_metadata_fails_closed(value):
    for is_run in (True, False):
        with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
            decode(value, run=is_run)


def test_store_corruption_schema_limits_and_id_mismatch(workspace):
    prepare_directory(workspace)
    store = TransferStore(workspace)
    p = profile()
    with store.connect() as db:
        (version,) = db.execute("PRAGMA user_version").fetchone()
        db.execute(f"PRAGMA user_version={version + 1}")
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        TransferStore(workspace)
    with store.connect() as db:
        db.execute(f"PRAGMA user_version={version}")
        db.execute(
            "INSERT INTO profiles VALUES (?,?)", ("wrong", json.dumps(asdict(p)))
        )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.profiles()
    with store.connect() as db:
        db.execute("DELETE FROM profiles")
        for _i in range(128):
            item = replace(p, profile_id=str(uuid4()))
            db.execute(
                "INSERT INTO profiles VALUES (?,?)",
                (item.profile_id, json.dumps(asdict(item))),
            )
    with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
        store.save(p)
    with store.connect() as db:
        db.execute(
            "INSERT INTO profiles VALUES (?,?)", (p.profile_id, json.dumps(asdict(p)))
        )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.profiles()
    with store.connect() as db:
        db.execute(
            "INSERT INTO history VALUES (?,?)", ("wrong", json.dumps(asdict(run())))
        )
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        store.history()
    with (
        pytest.raises(OperationError, match=Issue.STATE_STORAGE),
        store.connect() as db,
    ):
        db.execute("invalid sql")


def test_streams_discard_secret_diagnostics_and_bound_lines():
    process = TransferProcess(SimpleNamespace(), run())
    process._read(
        io.BytesIO(b"+ private-file\n* changed\n- gone\n= matched\n! private error\n"),
        True,
    )
    assert (
        process.run.added,
        process.run.changed,
        process.run.removed,
        process.run.matched,
        process.run.report_errors,
    ) == (1, 1, 1, 1, 1)
    process._read(
        io.BytesIO(b'not json\n[]\n{"stats":{"bytes":7},"password":"canary-secret"}\n'),
        False,
    )
    assert process.run.metrics.bytes == 7
    process._read(
        io.BytesIO(b'{"provider":' + b"[" * 1100 + b"0" + b"]" * 1100 + b"}\n"), False
    )
    assert process.run.metrics.bytes == 7
    assert "private" not in repr(process.run) and "canary-secret" not in repr(
        process.run
    )
    process._read(io.BytesIO(b"x" * 70000 + b"\n"), False)
    assert process.issue == Issue.OUTPUT_LIMIT
    process._read(io.BytesIO(b"unrecognized\n"), True)
    assert process.issue == Issue.TRANSFER_FAILED
    stream = MagicMock()
    stream.readline.side_effect = OSError("private")
    process._read(stream, False)
    assert process.issue == Issue.TRANSFER_FAILED


@pytest.mark.parametrize(
    "case,expected",
    [
        ("success", TransferState.SUCCEEDED),
        ("preview", TransferState.REVIEW),
        ("failure", TransferState.FAILED),
        ("cancel", TransferState.CANCELLED),
        ("long_runtime", TransferState.SUCCEEDED),
        ("reports", TransferState.SUCCEEDED),
        ("counters", TransferState.SUCCEEDED),
    ],
)
def test_process_observed_terminal_states(case, expected):
    process = TransferProcess(SimpleNamespace(), run(preview=case == "preview"))
    process.process = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    process.process.poll.return_value = 2 if case == "failure" else 0
    process.tree = MagicMock()
    if case == "cancel":
        process.process.poll.return_value = None
        process.request_cancel()
        assert process.run.state == TransferState.CANCELLING
        process.process.poll.return_value = 0
    if case == "long_runtime":
        process.started -= 86401
    if case == "reports":
        process.run = replace(process.run, report_errors=1)
    if case == "counters":
        process.run = replace(process.run, metrics=TransferMetrics(errors=1))
    assert process.inspect().state == expected
    assert process.tree is None


def test_process_running_and_start_failure_ownership(monkeypatch):
    process = TransferProcess(SimpleNamespace(), run())
    with pytest.raises(OperationError):
        process.inspect()
    process.request_cancel()
    child = MagicMock(stdout=io.BytesIO(), stderr=io.BytesIO())
    child.poll.return_value = None
    process.process = child
    assert process.inspect().state == TransferState.PREVIEWING
    process.readers = [SimpleNamespace(is_alive=lambda: True)]
    child.poll.return_value = 0
    assert process.inspect().state == TransferState.PREVIEWING

    @contextmanager
    def executable(context, cancel):
        yield Path("C:/rclone.exe")

    monkeypatch.setattr(transfer_process, "verified_executable", executable)
    monkeypatch.setattr(transfer_process, "config_arguments", lambda *a, **k: ())
    monkeypatch.setattr(transfer_process, "operation_environment", lambda c: {})
    monkeypatch.setattr(transfer_process, "PreviewCatalog", MagicMock())
    monkeypatch.setattr(transfer_process.subprocess, "Popen", lambda *a, **k: child)
    monkeypatch.setattr(
        transfer_process,
        "ProcessTree",
        MagicMock(side_effect=OperationError(Issue.CHECK_FAILED)),
    )
    process = TransferProcess(
        SimpleNamespace(
            binding=SimpleNamespace(
                path="C:/config",
                credential=None,
                cwd="C:/",
                location_context=(),
                observation="observed",
            ),
            state_directory="C:/state",
        ),
        run(),
    )
    with pytest.raises(OperationError):
        process.start("s", "d", "", threading.Event())
    child.kill.assert_called_once()
    child.wait.assert_called_once()
    assert child.stdout.closed and child.stderr.closed


def test_service_guards_failure_paths_and_missing_approval(workspace, monkeypatch):
    prepare_directory(workspace)
    config = SimpleNamespace(
        repository=SimpleNamespace(directory=workspace),
        guards=(guards := WorkloadGuards()),
        workloads=guards.active,
        running_mounts=lambda: False,
        remote_referenced=guards.remote_referenced,
        cancel=threading.Event(),
    )
    monkeypatch.setattr(
        "btclone.application.transfers.RemoteService", lambda c: SimpleNamespace()
    )
    service = TransferService(config)
    assert service.poll() is None and service.take_configuration_view() is None
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        service.profile("missing")
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute("missing", confirmed=True)
    prepared = SimpleNamespace(
        context=SimpleNamespace(), access=TransferAccess(), local_roots=()
    )
    monkeypatch.setattr("btclone.application.transfers.prepare", lambda *a: prepared)
    p = profile()
    service.save(p)
    assert config.remote_referenced(p.config_id, "unrelated") is False
    remote = Endpoint("", str(uuid4()))
    service.save(replace(p, destination=remote))
    assert config.remote_referenced(p.config_id, remote.remote_id)
    service.save(p)
    service.review = run(profile=p, state=TransferState.REVIEW), prepared, -1000000
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(service.review[0].run_id)
    service.launching = True
    assert config.workloads()
    for operation in (
        lambda: service.save(p),
        lambda: service.delete(p.profile_id),
        lambda: service.preview(p.profile_id),
    ):
        with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
            operation()
    service.launching = False
    service.cancel.set()
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        service.preview(p.profile_id, reset_cancel=False)
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        service._launch(p, prepared, preview=True)
    service.cancel.clear()
    config.cancel.set()
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        service._launch(p, prepared, preview=True)
    config.cancel.clear()
    prepared.context = SimpleNamespace(
        binding=SimpleNamespace(path="C:/config"), rclone_version="1.76.0"
    )
    prepared.source, prepared.destination, prepared.backup = "s", "d", ""
    fake = SimpleNamespace(
        process=None,
        catalog=None,
        start=MagicMock(side_effect=OperationError(Issue.HASH)),
    )
    monkeypatch.setattr(
        "btclone.application.transfers.TransferProcess",
        lambda context, run, roots, **kwargs: (setattr(fake, "run", run), fake)[1],
    )
    with pytest.raises(OperationError, match=Issue.HASH):
        service.preview(p.profile_id)
    assert not service.active() and service.history()[0].state == TransferState.FAILED
    fake.process = MagicMock()
    fake.process.poll.return_value = None
    fake.stop_after_failed_start = MagicMock()
    with pytest.raises(OperationError):
        service.preview(p.profile_id)
    assert service.active()
    fake.stop_after_failed_start.assert_called_once_with(Issue.HASH)
    service.pool.release(fake.run.run_id)
    service.delete(p.profile_id)
    assert not service.profiles()


def test_local_path_validation_and_native_failure(workspace, monkeypatch):
    prepare_directory(workspace)
    assert overlap("C:/one", "c:\\ONE\\two")
    assert not overlap("C:/one", "C:/ones")
    assert overlap("", "subdir")
    assert overlap("a/../subdir", "subdir/child")
    leaf = workspace / "file"
    write_private(leaf, b"fixture")
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        transfer_safety.local_path(str(leaf))
    monkeypatch.setattr(
        Path, "resolve", MagicMock(side_effect=PermissionError("private"))
    )
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        transfer_safety.local_path(str(workspace))
