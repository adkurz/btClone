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
