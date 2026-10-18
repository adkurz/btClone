"""Durable mount faults coalesce by profile without losing recovery or secrets."""

from dataclasses import replace

import pytest

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountState, WriteStatus
from btclone.infrastructure.activity import activity_logger, history
from btclone.infrastructure.mount_activity import MountActivity
from btclone.infrastructure.paths import prepare_directory


@pytest.fixture
def activity(workspace):
    prepare_directory(workspace)
    logger = activity_logger(workspace)
    try:
        yield MountActivity(logger), workspace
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
    restored = tracker.observe((good,)).events
    assert len(restored) == 1 and restored[0].code == "mount_restored"
    assert not tracker.observe((good,)).events
    assert tracker.observe((fault,)).events[0].issue == Issue.RC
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
    assert len(history(root)) == 3


def test_write_failure_retries_original_fault_even_after_status_recovers(
    activity, monkeypatch
):
    tracker, root = activity
    original = tracker.logger.info

    def unavailable(*args):
        raise OSError("secret-canary")

    monkeypatch.setattr(tracker.logger, "info", unavailable)
    fault = replace(healthy(), state=MountState.DEGRADED, issue=Issue.RC)
    result = tracker.observe((fault,))
    assert (
        not result.events and result.issue == Issue.ACTIVITY_STORAGE and tracker.pending
    )
    assert tracker.observe((fault,)).issue == Issue.ACTIVITY_STORAGE
    monkeypatch.setattr(tracker.logger, "info", original)
    result = tracker.observe((healthy(),))
    assert [event.code for event in result.events] == [
        "mount_attention",
        "mount_restored",
    ]
    assert result.issue == Issue.NONE and not tracker.pending
    assert history(root) == result.events


def test_disk_failure_backlog_is_bounded_and_reports_overflow(activity, monkeypatch):
    tracker, root = activity
    original = tracker.logger.info

    def unavailable(*args):
        raise OSError("unavailable")

    monkeypatch.setattr(tracker.logger, "info", unavailable)
    good = healthy()
    fault = replace(good, state=MountState.DEGRADED, issue=Issue.RC)
    for index in range(251):
        result = tracker.observe((fault if index % 2 == 0 else good,))
        assert result.issue == Issue.ACTIVITY_STORAGE and not result.events
    monkeypatch.setattr(tracker.logger, "info", original)
    result = tracker.observe((fault,))
    assert len(result.events) == 200 and tracker.pending
    assert result.issue == Issue.ACTIVITY_STORAGE
    result = tracker.observe((fault,))
    assert len(result.events) == 1 and not tracker.pending
    assert result.events[0].issue == Issue.RC


def test_unknown_or_stopped_observation_does_not_claim_recovery(activity):
    tracker, root = activity
    tracker.observe((replace(healthy(), issue=Issue.RC),))
    for observation in (
        replace(healthy(), state=MountState.STOPPED),
        replace(healthy(), ready=False),
        replace(healthy(), writes=WriteStatus()),
    ):
        assert not tracker.observe((observation,)).events
    assert len(history(root)) == 1


def test_unsupported_polling_does_not_hide_successful_measured_recovery(activity):
    tracker, root = activity
    tracker.observe((replace(healthy(), state=MountState.DEGRADED, issue=Issue.RC),))
    result = tracker.observe((replace(healthy(), rc=False, polling=None),))
    assert len(result.events) == 1 and result.events[0].code == "mount_restored"
