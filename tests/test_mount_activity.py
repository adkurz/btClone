"""Durable mount faults coalesce by profile without losing recovery or secrets."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import count
from threading import Event, get_ident
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountState, WriteStatus
from btclone.infrastructure.activity import activity_logger, history
from btclone.infrastructure.mount_activity import MountActivity
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.infrastructure.paths import prepare_directory


@pytest.fixture
def activity(workspace):
    prepare_directory(workspace)
    logger = activity_logger(workspace)
    try:
        yield MountActivity(OperationActivity(logger)), workspace
    finally:
        for handler in logger.handlers:
            handler.close()


def healthy(identity="profile-secret-canary"):
    return MountObservation(
        identity,
        MountState.MOUNTED,
        target="target-secret-canary",
        pid=123,
        ready=True,
        rc=True,
        writes=WriteStatus(0, 0, 0, 0, False),
    )


def test_faults_recovery_and_health_are_logged_once_per_transition(activity):
    tracker, root = activity
    good = healthy()
    fault = replace(good, state=MountState.DEGRADED, issue=Issue.RC)
    failed = replace(
        good, state=MountState.FAILED, pid=None, issue=Issue.MOUNT_RECOVERY
    )
    assert not tracker.observe((good,)).events
    assert tracker.observe((fault,)).events[0].issue == Issue.RC
    assert not tracker.observe(
        (replace(fault, checked_at="later", suppressed_bytes=8),)
    ).events
    assert tracker.observe((failed,)).events[0].issue == Issue.MOUNT_RECOVERY
    assert not tracker.observe((replace(failed, state=MountState.BLOCKED),)).events
    assert not tracker.observe((replace(good, writes=WriteStatus()),)).events
    historical = replace(
        good, writes=replace(good.writes, failed=2, historical_errors_only=True)
    )
    restored = tracker.observe((historical,)).events
    assert len(restored) == 1 and restored[0].code == "mount_restored"
    assert not tracker.observe((good,)).events
    assert tracker.observe((fault,)).events[0].issue == Issue.RC
    assert tracker.activity.flush() == Issue.NONE
    saved = history(root)
    assert [item.issue for item in saved] == [
        Issue.RC,
        Issue.MOUNT_RECOVERY,
        Issue.NONE,
        Issue.RC,
    ]
    content = (root / "activity.jsonl").read_text(encoding="utf-8")
    assert "secret-canary" not in content and "later" not in content


@pytest.mark.parametrize(
    "change, issue",
    [
        ({"writes": WriteStatus(0, 0, 2, 0, False)}, Issue.MOUNT_WRITES),
        ({"state": MountState.DEGRADED, "ready": False}, Issue.MOUNT_START),
        ({"state": MountState.FAILED}, Issue.MOUNT_START),
    ],
)
def test_faults_without_explicit_issue_and_multiple_profiles(activity, change, issue):
    tracker, root = activity
    first = replace(healthy("first"), **change)
    second = replace(first, profile_id="second")
    assert [item.issue for item in tracker.observe((first, second)).events] == [
        issue,
        issue,
    ]
    assert not tracker.observe((first, second)).events
    assert not tracker.observe(
        (replace(first, writes=WriteStatus(1, 2, 7, 3, True)), second)
    ).events
    # Removing a profile releases its state; a later profile needs its own event.
    tracker.observe((first,))
    assert len(tracker.observe((first, second)).events) == 1
    assert tracker.activity.flush() == Issue.NONE
    assert len(history(root)) == 3


@pytest.mark.parametrize("failure", [OSError, RuntimeError])
def test_write_failure_retries_original_fault_even_after_status_recovers(
    activity, monkeypatch, failure
):
    tracker, root = activity
    writer = tracker.activity
    original = writer.logger.info
    clock = [0.0]
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.time",
        SimpleNamespace(monotonic=lambda: clock[0]),
    )
    unavailable = MagicMock(side_effect=failure("secret-canary"))
    monkeypatch.setattr(writer.logger, "info", unavailable)
    fault = replace(healthy(), state=MountState.DEGRADED, issue=Issue.RC)
    first = tracker.observe((fault,)).events
    assert len(first) == 1 and not tracker.pending
    unavailable.assert_not_called()
    assert writer.flush() == Issue.ACTIVITY_STORAGE
    assert not tracker.observe((fault,)).events
    restored = tracker.observe((healthy(),)).events
    assert len(restored) == 1 and restored[0].code == "mount_restored"
    assert writer.history(root) == (*first, *restored)
    assert not history(root)
    monkeypatch.setattr(writer.logger, "info", original)
    assert writer.flush() == Issue.ACTIVITY_STORAGE and not history(root)
    clock[0] = 5
    assert writer.flush() == Issue.NONE and not tracker.pending
    assert history(root) == (*first, *restored)
    assert not tracker.observe((healthy(),)).events
    assert "canary" not in (root / "activity.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("origin", ["mount", "operation"])
def test_shared_backlog_is_bounded_and_retries_latest_unqueued_transition(
    activity, origin, monkeypatch
):
    tracker, root = activity
    writer = tracker.activity
    # Burst events need distinct observation times; history intentionally
    # deduplicates identical events and exposes only the latest 200 entries.
    stamp, ticks = datetime.now(UTC), count()
    monkeypatch.setattr(
        "btclone.infrastructure.operation_activity.datetime",
        SimpleNamespace(now=lambda zone: stamp + timedelta(microseconds=next(ticks))),
    )
    good = healthy()
    fault = replace(good, state=MountState.DEGRADED, issue=Issue.RC)
    retained = []
    for index in range(200):
        if origin == "mount":
            retained.extend(
                tracker.observe((fault if index % 2 == 0 else good,)).events
            )
        else:
            retained.append(writer.append("preferences", Issue.NONE))
    assert len(retained) == 200 and not tracker.pending
    assert not tracker.observe((fault,)).events and tracker.pending
    assert writer.issue == Issue.ACTIVITY_STORAGE
    assert writer.history(root) == tuple(retained)
    for _ in range(10):
        writer.flush()
    assert history(root) == tuple(retained)
    accepted = tracker.observe((fault,)).events
    assert len(accepted) == 1 and not tracker.pending
    assert not tracker.observe((fault,)).events
    restored = tracker.observe((good,)).events
    assert len(restored) == 1 and restored[0].code == "mount_restored"
    # Saturation remains visible for this session even after all retained writes.
    assert writer.flush() == Issue.ACTIVITY_STORAGE
    assert history(root) == (*retained[2:], *accepted, *restored)
    assert (
        len((root / "activity.jsonl").read_text(encoding="utf-8").splitlines()) == 202
    )
    with pytest.raises(ValueError, match="Unknown activity code"):
        writer.try_append("password=secret-canary", Issue.NONE)


def test_stalled_mount_emit_does_not_block_observation_follow_up_or_shutdown(
    activity, monkeypatch
):
    tracker, root = activity
    writer = tracker.activity
    handler = writer.logger.handlers[0]
    entered, release = Event(), Event()
    real_emit = handler.emit
    thread_ids = []

    def held(record):
        thread_ids.append(get_ident())
        entered.set()
        assert release.wait(5), "Test-owned logging gate was not released"
        real_emit(record)

    monkeypatch.setattr(handler, "emit", held)
    fault = replace(healthy(), state=MountState.DEGRADED, issue=Issue.RC)
    try:
        with ThreadPoolExecutor(max_workers=1) as worker:
            first = worker.submit(tracker.observe, (fault,)).result(timeout=3).events
            writer.flush_async()
            assert entered.wait(3)
            assert not worker.submit(tracker.observe, (fault,)).result(timeout=3).events
            restored = (
                worker.submit(tracker.observe, (healthy(),)).result(timeout=3).events
            )
            follow_up = worker.submit(writer.append, "preferences", Issue.NONE).result(
                timeout=3
            )
            assert worker.submit(writer.history, root).result(timeout=3) == (
                *first,
                *restored,
                follow_up,
            )
            worker.submit(writer.close, 0.01).result(timeout=3)
            worker.submit(handler.close).result(timeout=3)
            assert writer._writer.is_alive()
            assert thread_ids[0] != worker.submit(get_ident).result(timeout=3)
            release.set()
            writer.close(timeout=3)
            assert history(root) == (*first, *restored, follow_up)
            assert not writer._writer.is_alive()
    finally:
        release.set()
        writer.close(timeout=3)


def test_unknown_or_stopped_observation_does_not_claim_recovery(activity):
    tracker, root = activity
    tracker.observe((replace(healthy(), issue=Issue.RC),))
    for observation in (
        replace(healthy(), state=MountState.STOPPED),
        replace(healthy(), ready=False),
        replace(healthy(), writes=WriteStatus()),
    ):
        assert not tracker.observe((observation,)).events
    assert tracker.activity.flush() == Issue.NONE
    assert len(history(root)) == 1


def test_unsupported_polling_does_not_hide_successful_measured_recovery(activity):
    tracker, root = activity
    tracker.observe((replace(healthy(), state=MountState.DEGRADED, issue=Issue.RC),))
    result = tracker.observe((replace(healthy(), rc=False, polling=None),))
    assert len(result.events) == 1 and result.events[0].code == "mount_restored"
