"""Durable event retry bounds and safe history on actual private log files."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.models import Issue
from btclone.infrastructure.activity import activity_logger, history
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.infrastructure.paths import prepare_directory


@pytest.mark.parametrize("failure", [OSError, PermissionError, RuntimeError])
def test_failed_logging_retains_time_and_safe_history_without_replaying_work(
    workspace, monkeypatch, failure
):
    prepare_directory(workspace)
    logger = activity_logger(workspace)
    clock = [0.0]
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.time",
        SimpleNamespace(monotonic=lambda: clock[0]),
    )
    tracker = OperationActivity(logger)
    real_info = logger.info
    failed = MagicMock(side_effect=failure("private-handler-canary"))
    monkeypatch.setattr(logger, "info", failed)
    try:
        first = tracker.append("preferences", Issue.NONE)
        assert tracker.flush() == Issue.ACTIVITY_STORAGE
        second = tracker.append("error", Issue.CONFIG_CONFLICT)
        assert tracker.flush() == Issue.ACTIVITY_STORAGE
        assert not tracker.retry_ready
        failed.assert_called_once()
        assert not history(workspace)
        assert tracker.history(workspace) == (first, second)
        monkeypatch.setattr(logger, "info", real_info)
        clock[0] = 4.99
        assert tracker.flush() == Issue.ACTIVITY_STORAGE and not history(workspace)
        clock[0] = 5
        assert tracker.retry_ready and tracker.flush() == Issue.NONE
        assert not tracker.retry_ready
        assert history(workspace) == (first, second)
        assert tracker.history(workspace) == (first, second)
        assert tracker.flush() == Issue.NONE and history(workspace) == (first, second)
        assert "canary" not in (workspace / "activity.jsonl").read_text(
            encoding="utf-8"
        )
    finally:
        for handler in logger.handlers:
            handler.close()


def test_retry_work_and_memory_are_bounded_and_overflow_stays_visible():
    logger = MagicMock()
    tracker = OperationActivity(logger)
    for _ in range(201):
        tracker.append("preferences", Issue.NONE)
    assert tracker.flush() == Issue.ACTIVITY_STORAGE
    assert logger.info.call_count == 20
    for _ in range(9):
        tracker.flush()
    assert logger.info.call_count == 200
    assert not tracker.retry_ready
    assert tracker.flush() == Issue.ACTIVITY_STORAGE
    assert (
        logger.info.call_count == 200
    )  # Overflow never silently evicts a queued entry.
    with pytest.raises(ValueError):
        tracker.append("password=private-canary", Issue.NONE)


def test_retry_after_uncertain_write_does_not_duplicate_history_view(
    workspace, monkeypatch
):
    prepare_directory(workspace)
    logger = activity_logger(workspace)
    tracker = OperationActivity(logger)
    clock = [0.0]
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.time",
        SimpleNamespace(monotonic=lambda: clock[0]),
    )
    real_info = logger.info

    def written_then_failed(message):
        real_info(message)
        raise OSError("private-flush-canary")

    monkeypatch.setattr(logger, "info", written_then_failed)
    try:
        event = tracker.append("preferences", Issue.NONE)
        assert tracker.flush() == Issue.ACTIVITY_STORAGE
        assert history(workspace) == (event,)
        assert tracker.history(workspace) == (event,)
        monkeypatch.setattr(logger, "info", real_info)
        clock[0] = 5
        assert tracker.flush() == Issue.NONE
        assert history(workspace) == (event, event)
        assert tracker.history(workspace) == (event,)
    finally:
        for handler in logger.handlers:
            handler.close()


def test_stalled_writer_keeps_append_history_retry_and_shutdown_nonblocking(
    workspace, monkeypatch
):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    prepare_directory(workspace)
    logger = activity_logger(workspace)
    tracker = OperationActivity(logger)
    entered, release = threading.Event(), threading.Event()
    real_info = logger.info
    threads = []

    def held(message):
        threads.append(threading.get_ident())
        entered.set()
        assert release.wait(5)
        real_info(message)

    monkeypatch.setattr(logger, "info", held)
    try:
        first = tracker.append("transfer", Issue.NONE)
        tracker.flush_async()
        assert entered.wait(3)
        writer = tracker._writer
        with ThreadPoolExecutor(max_workers=1) as executor:
            second = executor.submit(tracker.append, "preferences", Issue.NONE).result(
                timeout=3
            )
            assert executor.submit(tracker.history, workspace).result(timeout=3) == (
                first,
                second,
            )
            executor.submit(tracker.close, 0.01).result(timeout=3)
        for _ in range(10):
            tracker.flush_async()
        assert tracker._writer is writer and writer.is_alive()
        assert tracker.issue == Issue.NONE and not tracker.retry_ready
        assert len(threads) == 1 and threads[0] != threading.get_ident()
        release.set()
        tracker.close(timeout=3)
        assert not writer.is_alive() and history(workspace) == (first, second)
    finally:
        release.set()
        tracker.close(timeout=3)
        for handler in logger.handlers:
            handler.close()


def test_writer_start_failure_is_safe_and_retains_event(monkeypatch):
    tracker = OperationActivity(MagicMock())
    clock = [0.0]
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.time",
        SimpleNamespace(monotonic=lambda: clock[0]),
    )
    event = tracker.append("transfer", Issue.NONE)
    with monkeypatch.context() as patch:
        patch.setattr(
            "threading.Thread.start",
            MagicMock(side_effect=RuntimeError("private-thread-canary")),
        )
        tracker.flush_async()
    assert tracker.issue == Issue.ACTIVITY_STORAGE and not tracker.retry_ready
    assert tuple(tracker._pending) == (event,)
    clock[0] = 5
    tracker.close(timeout=3)
    assert tracker.issue == Issue.NONE and not tracker.retry_ready
    tracker.logger.info.assert_called_once()


def test_real_handler_peer_and_logging_shutdown_do_not_wait_for_stalled_emit(
    workspace, monkeypatch
):
    import logging
    import threading
    import weakref
    from concurrent.futures import ThreadPoolExecutor

    from btclone.infrastructure.activity import record

    prepare_directory(workspace)
    logger = activity_logger(workspace)
    handler = logger.handlers[0]
    tracker = OperationActivity(logger)
    entered, release = threading.Event(), threading.Event()
    real_emit = handler.emit

    def held(record):
        entered.set()
        assert release.wait(5)
        real_emit(record)

    monkeypatch.setattr(handler, "emit", held)
    try:
        event = tracker.append("transfer", Issue.NONE)
        tracker.flush_async()
        assert entered.wait(3)
        with ThreadPoolExecutor(max_workers=1) as executor:
            with pytest.raises(OSError, match="busy"):
                executor.submit(record, logger, "mount_attention", Issue.RC).result(
                    timeout=3
                )
            executor.submit(logging.shutdown, [weakref.ref(handler)]).result(timeout=3)
            executor.submit(handler.close).result(timeout=3)
        assert tracker._writer.is_alive()
        release.set()
        tracker.close(timeout=3)
        assert history(workspace) == (event,)
    finally:
        release.set()
        tracker.close(timeout=3)
        handler.close()
