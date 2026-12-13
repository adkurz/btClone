"""Bounded RC/pipe failures, owned-process cleanup and cache sharing probes."""

import io
import json
import os
import threading
import time
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
import pywintypes
import win32con
import win32file
from test_mount_boundaries import profile

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import CacheMode
from btclone.domain.rclone_diagnostics import RcloneCause, RcloneFailure
from btclone.infrastructure import mount_cache
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.mount_cache import cache_open_files, stopped_cache_is_clean
from btclone.infrastructure.mount_diagnostics import MountStartupDiagnostics
from btclone.infrastructure.mount_process import MountProcess, write_status
from btclone.infrastructure.paths import prepare_directory


def test_cache_handles_do_not_confuse_attributes_with_sharing(workspace):
    prepare_directory(workspace)
    file = workspace / "cached"
    write_private(file, b"sensitive content is never read")
    assert cache_open_files(workspace) is False
    handle = win32file.CreateFile(
        str(file), win32con.GENERIC_READ | win32con.GENERIC_WRITE, 3, None, 3, 0, None
    )
    try:
        assert cache_open_files(workspace) is True
    finally:
        handle.Close()
    assert cache_open_files(workspace) is False


def test_live_cache_probe_allows_readers_and_leaves_metadata_available(workspace):
    prepare_directory(workspace)
    metadata = workspace / "vfsMeta"
    metadata.mkdir()
    stamp = metadata / "cached"
    write_private(stamp, b"rclone metadata")
    data = workspace / "cached"
    write_private(data, b"cached data")
    reader = win32file.CreateFile(str(data), win32con.GENERIC_READ, 7, None, 3, 0, None)
    writer = win32file.CreateFile(
        str(stamp), win32con.GENERIC_WRITE, 0, None, 3, 0, None
    )
    try:
        assert cache_open_files(workspace, metadata=metadata, entry_budget=10) is False
        assert cache_open_files(workspace, metadata=metadata) is True
        assert cache_open_files(workspace) is True
    finally:
        writer.Close()
        reader.Close()


def test_cache_unreadable_and_reparse_are_unknown(workspace, monkeypatch):
    prepare_directory(workspace)
    monkeypatch.setattr("win32api.GetFileAttributes", lambda path: 0x400)
    assert cache_open_files(workspace) is None

    def denied(path):
        raise PermissionError("private")

    monkeypatch.setattr("win32api.GetFileAttributes", denied)
    assert cache_open_files(workspace) is None


def test_cache_observation_budget_never_establishes_clear_after_partial_scan(workspace):
    prepare_directory(workspace)
    (workspace / "first").touch()
    (workspace / "second").touch()
    assert cache_open_files(workspace, entry_budget=1) is None
    assert cache_open_files(workspace, entry_budget=2) is False


def test_cancelled_cache_walk_leaves_owned_files_readable(workspace):
    prepare_directory(workspace)
    path = workspace / "cached"
    write_private(path, b"retained content")
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(OperationError, match=Issue.CANCELLED):
        cache_open_files(workspace, cancel=cancel)
    assert path.read_bytes() == b"retained content"
    assert cache_open_files(workspace) is False


@pytest.mark.parametrize(
    "error,expected", [(2, False), (5, None), (32, True), (33, True)]
)
def test_cache_probe_failure_classification(workspace, monkeypatch, error, expected):
    prepare_directory(workspace)
    write_private(workspace / "cached", b"private")

    def failed(*args):
        raise pywintypes.error(error, "CreateFile", "private")

    monkeypatch.setattr("win32file.CreateFile", failed)
    assert cache_open_files(workspace) is expected


@pytest.mark.parametrize(
    "payload,metadata,expected",
    [
        (None, None, True),
        (b"cached", b'{"Dirty":false}', True),
        (b"cached", b'{"Dirty":true}', False),
        (b"cached", b'{"Dirty":0}', False),
        (b"cached", b'{"Dirty":false', False),
        (b"cached", None, False),
        (None, b'{"Dirty":false}', True),
        (None, b'{"Dirty":true}', False),
        (None, b"{}", False),
        (None, b'{"Dirty":false', False),
    ],
)
def test_stopped_cache_requires_clean_metadata_for_all_entries(
    workspace, payload, metadata, expected
):
    data = workspace / "vfs"
    meta = workspace / "vfsMeta"
    data.mkdir(parents=True)
    (meta / "nested").mkdir(parents=True)
    data_file = data / "nested" / "sample"
    meta_file = meta / "nested" / "sample"
    if payload is not None:
        data_file.parent.mkdir()
        data_file.write_bytes(payload)
    if metadata is not None:
        meta_file.write_bytes(metadata)
    paths = (str(data), str(meta))
    assert stopped_cache_is_clean(paths, deadline=time.monotonic() + 10) is expected
    assert not stopped_cache_is_clean(paths, deadline=time.monotonic() - 1)
    if payload is not None:
        assert data_file.read_bytes() == payload
    if metadata is not None:
        assert meta_file.read_bytes() == metadata


def test_stopped_cache_expires_during_file_scan(workspace, monkeypatch):
    prepare_directory(workspace)
    data = workspace / "vfs"
    meta = workspace / "vfsMeta"
    data.mkdir()
    meta.mkdir()
    payload, stamp = data / "sample", meta / "sample"
    payload.write_bytes(b"cached")
    stamp.write_bytes(b'{"Dirty":false}')
    ticks = iter((0.0, 1.0))
    monkeypatch.setattr(mount_cache, "time", SimpleNamespace(monotonic=ticks.__next__))

    assert not stopped_cache_is_clean((str(data), str(meta)), deadline=1.0)
    assert payload.read_bytes() == b"cached"
    assert stamp.read_bytes() == b'{"Dirty":false}'


@pytest.mark.parametrize("with_payload", [False, True])
def test_stopped_cache_cannot_use_locked_metadata(workspace, with_payload):
    data = workspace / "vfs"
    meta = workspace / "vfsMeta"
    data.mkdir(parents=True)
    meta.mkdir()
    if with_payload:
        (data / "sample").touch()
    stamp = meta / "sample"
    stamp.write_bytes(b'{"Dirty":false}')
    handle = win32file.CreateFile(
        str(stamp), win32con.GENERIC_WRITE, 0, None, 3, 0, None
    )
    try:
        assert not stopped_cache_is_clean(
            (str(data), str(meta)), deadline=time.monotonic() + 10
        )
    finally:
        handle.Close()


@pytest.mark.parametrize("linked_leaf", ["payload", "metadata"])
def test_stopped_cache_rejects_shared_file_identity(workspace, linked_leaf):
    data = workspace / "vfs"
    meta = workspace / "vfsMeta"
    data.mkdir(parents=True)
    meta.mkdir()
    payload, stamp = data / "sample", meta / "sample"
    payload.write_bytes(b"cached")
    stamp.write_bytes(b'{"Dirty":false}')
    owned = payload if linked_leaf == "payload" else stamp
    outside = workspace / "other-link"
    os.link(owned, outside)

    assert not stopped_cache_is_clean(
        (str(data), str(meta)), deadline=time.monotonic() + 10
    )
    assert outside.samefile(owned)


def process(workspace):
    prepare_directory(workspace)
    result = MountProcess(SimpleNamespace(), profile(), "Z:", workspace, workspace)
    result.url = "http://127.0.0.1:12345"
    return result


@pytest.mark.parametrize(
    "cache_mode,delay,errors,cache_errors,history,readback_errors,expected",
    [
        (CacheMode.FULL, 5, 1, 0, ["context canceled"], 1, 0),
        (CacheMode.WRITES, 5, 2, 0, ["context canceled"] * 2, 2, 0),
        (CacheMode.WRITES, 5, 2, 0, ["unavailable", "context canceled"], 2, 2),
        (
            CacheMode.WRITES,
            5,
            1,
            0,
            ["HTTP 503 error: context canceled"],
            1,
            1,
        ),
        (CacheMode.WRITES, 5, 1, 1, ["context canceled"], 1, 1),
        (CacheMode.WRITES, 5, 1, 0, [None], 1, 1),
        (CacheMode.WRITES, 5, 1, 0, None, 1, 1),
        (CacheMode.WRITES, 5, 1, 0, ["context canceled"], 2, 2),
        (CacheMode.WRITES, 0, 1, 0, ["context canceled"], 1, 1),
        (CacheMode.MINIMAL, 5, 1, 0, ["context canceled"], 1, 1),
        (CacheMode.OFF, 5, 1, 0, ["context canceled"], 1, 1),
    ],
)
def test_only_corroborated_buffered_cancellations_are_historical_with_pending_writes(
    workspace,
    cache_mode,
    delay,
    errors,
    cache_errors,
    history,
    readback_errors,
    expected,
):
    item = process(workspace)
    item.profile = replace(
        item.profile,
        vfs=replace(item.profile.vfs, cache_mode=cache_mode, write_back_s=delay),
    )
    disk = {"uploadsQueued": 1, "uploadsInProgress": 0, "erroredFiles": cache_errors}
    stats = {"errors": errors, "lastError": "context canceled", "fatalError": False}
    if cache_mode == CacheMode.OFF:
        stats["transferring"] = [{"dstFs": "test:"}]
    snapshot = (
        None
        if history is None
        else [{"checked": False, "error": error} for error in history]
    )
    with httpx.Client(
        transport=httpx.MockTransport(
            MagicMock(
                side_effect=[
                    httpx.Response(200, json=stats),
                    httpx.Response(
                        503 if snapshot is None else 200, json={"transferred": snapshot}
                    ),
                    httpx.Response(200, json={**stats, "errors": readback_errors}),
                    # rclone may prune the corroborating entry later in this run.
                    httpx.Response(200, json=stats),
                ]
            )
        )
    ) as item.client:
        writes, _ = item.write_status({"diskCache": disk})
        assert writes.failed == max(errors, cache_errors, expected)
        assert writes.has_current_failure == bool(expected)
        if cache_mode == CacheMode.FULL:
            writes, _ = item.write_status({"diskCache": disk})
            assert writes.failed == errors and not writes.has_current_failure


@pytest.mark.parametrize(
    "queued,uploading,cache_errors,transfers,fatal,historical",
    [
        (0, 0, 0, [], False, True),
        (0, 0, 0, [{"srcFs": "test:"}], False, True),
        (1, 0, 0, [], False, False),
        (0, 1, 0, [], False, False),
        (0, 0, 0, [{"dstFs": "test:"}], False, False),
        (0, 0, 0, [{}], False, False),
        (0, 0, 1, [], False, False),
        (0, 0, None, [], False, False),
        (0, 0, 0, [], True, False),
    ],
)
def test_cumulative_errors_remain_visible_when_classifying_a_mount_failure(
    queued, uploading, cache_errors, transfers, fatal, historical
):
    stats = {
        "diskCache": {
            "uploadsQueued": queued,
            "uploadsInProgress": uploading,
            "erroredFiles": cache_errors,
        }
    }
    core = {"errors": 2, "fatalError": fatal, "transferring": transfers}
    writes = write_status(stats, core, True)
    assert writes.failed == 2
    assert writes.has_current_failure is not historical


@pytest.mark.parametrize(
    "failure", ["status", "json", "list", "oversized", "timeout", "transport"]
)
def test_rc_failures_never_escape_as_backend_text(workspace, monkeypatch, failure):
    item = process(workspace)

    def respond(request):
        if failure == "transport":
            raise httpx.ConnectError("private token")
        if failure == "status":
            return httpx.Response(500, json={"error": "private token"})
        if failure == "json":
            return httpx.Response(200, content=b"private token")
        if failure == "list":
            return httpx.Response(200, json=[])
        return httpx.Response(
            200, content=b"x" * (1024 * 1024 + 1) if failure == "oversized" else b"{}"
        )

    item.client = httpx.Client(transport=httpx.MockTransport(respond))
    if failure == "timeout":
        times = iter([0, 100])
        monkeypatch.setattr(
            "btclone.infrastructure.mount_process.time.monotonic", lambda: next(times)
        )
    try:
        with pytest.raises(OperationError) as error:
            item.call("vfs/stats")
        assert str(error.value) in {"rc", "output_limit"}
        assert not item.rc_verified
        with pytest.raises(OperationError, match="rc"):
            item.call("config/update")
    finally:
        item.client.close()


def test_rc_success_drops_cookies_and_owns_cleanup(workspace):
    item = process(workspace)
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200, json={}, headers={"set-cookie": "secret=not-replayed"}
        )

    item.client = httpx.Client(transport=httpx.MockTransport(respond))
    assert item.call("core/version") == {}
    assert item.rc_verified
    item.call("vfs/queue")
    assert "cookie" not in requests[-1].headers
    item.dispose()
    assert item.client is None and item.password == "" and item.url == ""
    with pytest.raises(OperationError, match="rc"):
        item.call("core/version")


def test_mount_config_dump_enforces_the_configuration_response_limit(
    workspace, monkeypatch
):
    item = process(workspace)
    content = b'{"local":{"type":"local"}}'
    monkeypatch.setattr(
        "btclone.infrastructure.mount_process.CONFIG_SIZE_LIMIT", len(content)
    )

    def respond(request):
        return httpx.Response(200, content=content)

    with httpx.Client(transport=httpx.MockTransport(respond)) as item.client:
        assert item.call("config/dump") == {"local": {"type": "local"}}
        content += b" "
        with pytest.raises(OperationError, match=Issue.OUTPUT_LIMIT):
            item.call("config/dump")
        assert not item.rc_verified


@pytest.mark.parametrize("job_failure", [True, False])
def test_launch_owns_before_resume_and_retains_live_on_dispose(
    workspace, monkeypatch, job_failure
):
    item = process(workspace)
    item.context = SimpleNamespace(
        binding=SimpleNamespace(
            path=str(workspace / "test.conf"),
            credential=None,
            cwd=str(workspace),
            location_context=(),
        ),
        state_directory=str(workspace),
    )

    @contextmanager
    def verified(context, cancel):
        yield workspace / "verified.exe"

    monkeypatch.setattr(
        "btclone.infrastructure.mount_process.verified_executable", verified
    )
    child = MagicMock()
    child.stderr = None
    child.poll.return_value = None
    launch = MagicMock(return_value=child)
    monkeypatch.setattr("btclone.infrastructure.mount_process.subprocess.Popen", launch)
    tree = MagicMock()

    def owned(pid):
        if job_failure:
            raise OperationError(Issue.CHECK_FAILED)
        return tree

    monkeypatch.setattr("btclone.infrastructure.mount_process.ProcessTree", owned)
    if job_failure:
        with pytest.raises(OperationError, match="check_failed"):
            item.start(threading.Event())
        child.kill.assert_called_once()
        child.poll.return_value = 0
        item.dispose()
    else:
        item.start(threading.Event())
        with pytest.raises(OperationError, match="mount_busy"):
            item.dispose()
        item.dispose(force=True)
        tree.close.assert_called_once()
        child.kill.assert_called_once()
    launch.assert_called_once()
    (arguments,) = launch.call_args.args
    assert "--timeout" not in arguments
    assert "--contimeout" not in arguments


def test_force_stop_before_spawn_cancels_only_that_launch(workspace, monkeypatch):
    item = process(workspace)
    item.context = SimpleNamespace(binding=SimpleNamespace(location_context=()))
    launch = MagicMock()
    monkeypatch.setattr("btclone.infrastructure.mount_process.subprocess.Popen", launch)
    item.request_force_stop()

    with pytest.raises(OperationError, match=Issue.CANCELLED):
        item._launch(["verified.exe"])
    launch.assert_not_called()
    assert item.process is None and item.force_requested


def test_pipe_errors_are_bounded_and_sanitized(workspace, monkeypatch):
    item = process(workspace)
    assert item.drain() is None
    child = MagicMock()
    child.stderr = io.BytesIO()
    child.poll.return_value = None
    item.process = child
    monkeypatch.setattr("msvcrt.get_osfhandle", lambda fd: 1)
    monkeypatch.setattr(child.stderr, "fileno", lambda: 1)

    def peek(*args):
        raise pywintypes.error(5, "PeekNamedPipe", "private")

    monkeypatch.setattr("win32pipe.PeekNamedPipe", peek)
    item._drain_background()
    assert item.drain_issue == Issue.MOUNT_START
    monkeypatch.setattr("win32pipe.PeekNamedPipe", lambda *args: (b"", 0, 0))
    assert item.drain() is None

    def broken(*args):
        raise pywintypes.error(109, "PeekNamedPipe", "private")

    monkeypatch.setattr("win32pipe.PeekNamedPipe", broken)
    assert item.drain() is None


def test_pipe_flood_retains_no_unbounded_backend_output(workspace, monkeypatch):
    item = process(workspace)
    item.url = ""
    child = MagicMock()
    child.stderr.closed = False
    item.process = child
    monkeypatch.setattr("msvcrt.get_osfhandle", lambda fd: 1)
    monkeypatch.setattr("win32pipe.PeekNamedPipe", lambda *args: (b"", 4096, 0))
    monkeypatch.setattr("os.read", lambda *args: b"x" * 4096)
    item.drain()
    item.drain()
    assert len(item.buffer) <= 65536 and item.suppressed == 131072


def test_startup_diagnostics_read_complete_records_and_skip_oversized_ones():
    records = MountStartupDiagnostics()
    records.feed(b"2026/11/28 12:00:00 ERROR : private-canary: HTTP 4")
    records.feed(b"03 Forbidden\r\n")
    records.feed(b"FATAL: " + b"x" * 65536)
    records.feed(b" 401 Unauthorized\nNOTICE: 503 Service Unavailable\n")
    assert records.failure == RcloneFailure(RcloneCause.PERMISSION, 403)
    records.feed(b"CRITICAL: Fatal error: cannot find WinFsp")
    records.finish()
    assert records.failure == RcloneFailure(RcloneCause.WINFSP)
    assert "private-canary" not in repr(vars(records))
    assert not records._fragment
    records.clear()
    records.feed(
        b"ERROR : Failed to create vfs cache - disabling: no space left on device\n"
    )
    assert records.cache_error
    assert records.failure == RcloneFailure(RcloneCause.SPACE)


def test_unsupported_polling_does_not_invalidate_stop_diagnostics():
    records = MountStartupDiagnostics()
    for message in (
        'rc: "vfs/poll-interval": error: poll-interval is not supported by this remote',
        'rc: "vfs/poll-interval": error: unexpected response',
    ):
        records.feed(json.dumps({"level": "error", "msg": message}).encode() + b"\n")
    assert records.error_generation == 1
    assert records.message == 'rc: "vfs/poll-interval": error: unexpected response'


@pytest.mark.parametrize("drain_fails", [False, True])
def test_stop_error_snapshot_accounts_for_buffered_diagnostics(
    workspace, monkeypatch, drain_fails
):
    item = process(workspace)

    def drain():
        item.startup_diagnostics.feed(b"ERROR : Failed to copy: context canceled\n")
        if drain_fails:
            raise OSError("pipe read failed")

    monkeypatch.setattr(item, "drain", drain)
    assert item.snapshot_stop_errors() == 1
    assert item.drain_issue == (Issue.MOUNT_START if drain_fails else Issue.NONE)


def test_mount_json_error_keeps_unclassified_multiline_wording():
    records = MountStartupDiagnostics()
    message = "Account holder must confirm the storage agreement\noriginal-canary"
    records.feed(json.dumps({"level": "error", "msg": message}).encode() + b"\n")
    assert records.message == message
    assert records.failure == RcloneFailure()
    assert "original-canary" not in repr(records)


def test_auth_cleanup_only_retries_native_sharing(workspace, monkeypatch):
    item = process(workspace)
    item.auth_bytes = b"owned htpasswd"
    write_private(item.auth, item.auth_bytes)
    original = __import__(
        "btclone.infrastructure.mount_process", fromlist=["dispose_leaf"]
    ).dispose_leaf
    attempts = []

    def sharing(*args, **kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            try:
                raise pywintypes.error(32, "CreateFile", "private")
            except pywintypes.error as exc:
                raise OperationError(Issue.CLEANUP) from exc
        original(*args, **kwargs)

    monkeypatch.setattr("btclone.infrastructure.mount_process.dispose_leaf", sharing)
    item.dispose()
    assert len(attempts) == 2 and not item.auth.exists()
