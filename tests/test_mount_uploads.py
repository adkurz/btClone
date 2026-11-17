"""Mount progress through queue, accounting and completed-transfer samples."""

from datetime import UTC, datetime, timedelta

import pytest

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import UploadProgress, UploadRetry, WriteStatus
from btclone.infrastructure.mount_uploads import MountUploads, upload_retry


def core(transfers, *active):
    return {"transfers": transfers, "transferring": list(active)}


def queued(name, size, *, uploading=False):
    return {"name": name, "size": size, "uploading": uploading}


def transfer(name, rate, *, download=False, size=100):
    return {
        "name": name,
        "size": size,
        "bytes": 25,
        "srcFs" if download else "dstFs": "remote:",
        "speed": 4000,
        "speedAvg": rate,
    }


def completion(name, size, stamp, *, download=False, error=""):
    return {
        "name": name,
        "size": size,
        "bytes": size,
        "checked": False,
        "completed_at": stamp.isoformat(),
        "error": error,
        "srcFs" if download else "dstFs": "remote:",
    }


@pytest.mark.parametrize(
    "tries,uploading,expected",
    [
        (0, False, None),
        (1, True, None),
        (1, False, UploadRetry.WAITING),
        (2, True, UploadRetry.UPLOADING),
        (True, False, None),
        (None, False, None),
    ],
)
def test_vfs_retry_requires_an_earlier_attempt(tries, uploading, expected):
    entry = dict(queued("file", 100, uploading=uploading), tries=tries)
    writes = WriteStatus(int(not uploading), int(uploading), failed=1)
    stats = {"diskCache": {"erroredFiles": 0, "outOfSpace": False}}
    assert (
        upload_retry(writes, stats, {"fatalError": False}, {"queue": [entry]})
        is expected
    )


@pytest.mark.parametrize(
    "queue,queued_count,failed,historical,fatal,cache_errors,out_of_space",
    [
        (None, 1, 1, False, False, 0, False),
        ([], 1, 1, False, False, 0, False),
        ([None], 1, 1, False, False, 0, False),
        ("retry", 2, 1, False, False, 0, False),
        ("retry", 1, 0, False, False, 0, False),
        ("retry", 1, 1, True, False, 0, False),
        ("retry", 1, 1, False, True, 0, False),
        ("retry", 1, 1, False, None, 0, False),
        ("retry", 1, 1, False, False, 1, False),
        ("retry", 1, 1, False, False, None, False),
        ("retry", 1, 1, False, False, 0, True),
    ],
)
def test_retry_does_not_hide_faults_or_assume_missing_queue_evidence(
    queue, queued_count, failed, historical, fatal, cache_errors, out_of_space
):
    writes = WriteStatus(queued_count, 0, failed, historical_errors_only=historical)
    stats = {"diskCache": {"erroredFiles": cache_errors, "outOfSpace": out_of_space}}
    if queue == "retry":
        queue = [dict(queued("file", 100), tries=1)]
    assert upload_retry(writes, stats, {"fatalError": fatal}, {"queue": queue}) is None


def test_aggregate_retains_only_successful_uploads_in_the_current_period():
    uploads = MountUploads()
    completed = []

    def history():
        return {"transferred": completed}

    assert uploads.observe(WriteStatus(0, 0), core(1), {"queue": []}, history) is None
    now = datetime.now(UTC)
    completed.append(completion("old", 120, now - timedelta(seconds=1)))
    snapshot = uploads.observe(
        WriteStatus(1, 1),
        core(
            1,
            {"name": "first", "size": 100, "bytes": 25, "dstFs": "remote:"},
            {"name": "read", "size": 400, "bytes": 210, "srcFs": "remote:"},
        ),
        {"queue": [queued("first", 100, uploading=True), queued("second", 100)]},
        history,
    )
    assert snapshot == UploadProgress(2, 25, 200)

    completed.extend(
        [
            completion("read", 400, now, download=True),
            completion("second", 100, now + timedelta(milliseconds=1), error="failed"),
            completion("first", 100, now + timedelta(milliseconds=2)),
        ]
    )
    for _ in range(2):
        assert uploads.observe(
            WriteStatus(1, 0),
            core(3),
            {"queue": [queued("second", 100)]},
            history,
        ) == UploadProgress(2, 100, 200, bytes_per_second=0)

    assert uploads.observe(
        WriteStatus(2, 0),
        core(3),
        {"queue": [queued("second", 100), queued("third", 200)]},
        history,
    ) == UploadProgress(3, 100, 400, bytes_per_second=0)


def test_direct_upload_shows_processed_bytes_for_unknown_size():
    uploads = MountUploads()
    snapshot = uploads.observe(
        WriteStatus(0, 0),
        core(0, transfer("stream", 8.5, size=-1)),
        {"queue": []},
        lambda: {"transferred": []},
    )
    assert snapshot == UploadProgress(1, 25, bytes_per_second=8.5)
    assert snapshot.percent is None


def test_rate_sums_only_active_uploads_and_survives_missing_progress_data():
    uploads = MountUploads()
    sample = core(
        0,
        transfer("one", 800),
        transfer("two", 400.5),
        transfer("read", 9000, download=True),
    )
    writes = WriteStatus(1, 2)
    queue = {"queue": [queued("next", 300)]}
    for available in (queue, {}):
        progress = uploads.observe(writes, sample, available, lambda: {})
        assert progress.percent is None
        assert progress.bytes_per_second == 1200.5
    assert (
        uploads.observe(WriteStatus(1, 3), sample, queue, lambda: {}).bytes_per_second
        is None
    )


@pytest.mark.parametrize(
    "rate", [None, True, "300", -1, float("inf"), float("nan"), 10**400]
)
def test_invalid_rate_preserves_percentage_without_showing_a_partial_rate(rate):
    one = transfer("one", 500)
    two = transfer("two", rate)
    if rate is None:
        del two["speedAvg"]
    progress = MountUploads().observe(
        WriteStatus(0, 2),
        core(0, one, two),
        {"queue": []},
        lambda: {"transferred": []},
    )
    assert progress.percent == 25
    assert progress.bytes_per_second is None


def test_missing_completion_history_preserves_pending_count():
    uploads = MountUploads()
    queue = {"queue": [queued("next", 100)]}
    stats = WriteStatus(1, 0)

    def failed_history():
        raise OperationError(Issue.RC)

    assert uploads.observe(stats, core(1), queue, failed_history) == UploadProgress(
        None, 0, pending_files=1, bytes_per_second=0
    )
    assert uploads.observe(
        stats, core(1), queue, lambda: {"transferred": []}
    ) == UploadProgress(None, 0, pending_files=1, bytes_per_second=0)
    assert uploads.observe(stats, core(1), {}, failed_history) == UploadProgress(
        None, pending_files=1, bytes_per_second=0
    )


def test_initial_unavailable_queue_is_distinct_from_verified_idle():
    uploads = MountUploads()

    def history():
        return {"transferred": []}

    assert uploads.observe(WriteStatus(0, 0), core(0), {}, history) == UploadProgress(
        None
    )
    assert uploads.observe(WriteStatus(0, 0), core(0), {"queue": []}, history) is None


@pytest.mark.parametrize(
    "unexpected_metadata",
    [
        {"completed_at": "invalid timestamp"},
        {"dstFs": None},
        {"name": ""},
        {"name": "pending"},
        {"size": -1, "bytes": None},
    ],
)
def test_ambiguous_completion_preserves_progress_until_valid_readback(
    unexpected_metadata,
):
    uploads = MountUploads()
    current = completion("complete", 50, datetime.now(UTC) + timedelta(milliseconds=1))
    pending = {"queue": [queued("pending", 100)]}
    writes = WriteStatus(1, 0)
    incomplete = {"transferred": [{**current, **unexpected_metadata}]}
    assert uploads.observe(
        writes, core(1), pending, lambda: incomplete
    ) == UploadProgress(None, 0, pending_files=1, bytes_per_second=0)
    # An unknown announced size can use the exact bytes from the completed log.
    validated = {"transferred": [{**current, "size": -1}]}
    for _ in range(2):
        assert uploads.observe(
            writes, core(1), pending, lambda: validated
        ) == UploadProgress(2, 50, 150, bytes_per_second=0)


@pytest.mark.parametrize("counted_at_idle", [False, True])
def test_idle_stats_window_reconciles_completions_on_either_side_of_the_counter(
    counted_at_idle,
):
    uploads = MountUploads()
    request = datetime.now(UTC)
    response = request + timedelta(milliseconds=3)
    completed = [completion("boundary", 100, request + timedelta(milliseconds=1))]

    def history():
        return {"transferred": completed}

    assert (
        uploads.observe(
            WriteStatus(0, 0),
            core(int(counted_at_idle)),
            {"queue": []},
            history,
            stats_window=(request, response),
        )
        is None
    )

    # Another upload completes in the new period before the next poll.
    completed.append(completion("next", 50, response + timedelta(milliseconds=1)))
    pending = {"queue": [queued("pending", 150)]}
    expected = (
        UploadProgress(2, 50, 200, bytes_per_second=0)
        if counted_at_idle
        else UploadProgress(3, 150, 300, bytes_per_second=0)
    )
    for _ in range(2):
        assert uploads.observe(WriteStatus(1, 0), core(2), pending, history) == expected


def test_ambiguous_idle_stats_window_does_not_guess_which_upload_finished():
    uploads = MountUploads()
    request = datetime.now(UTC)
    response = request + timedelta(milliseconds=3)
    completed = [
        completion("first", 100, request + timedelta(milliseconds=1)),
        completion("second", 50, request + timedelta(milliseconds=2)),
    ]

    def history():
        return {"transferred": completed}

    assert (
        uploads.observe(
            WriteStatus(0, 0),
            core(1),
            {"queue": []},
            history,
            stats_window=(request, response),
        )
        is None
    )
    assert uploads.observe(
        WriteStatus(1, 0), core(2), {"queue": [queued("pending", 150)]}, history
    ) == UploadProgress(None, 0, pending_files=1, bytes_per_second=0)


def test_uncertain_status_does_not_reset_completed_uploads():
    uploads = MountUploads()
    complete = completion("first", 100, datetime.now(UTC) + timedelta(milliseconds=1))
    history = {"transferred": [complete]}
    pending = {"queue": [queued("second", 100)]}
    assert uploads.observe(
        WriteStatus(1, 0), core(1), pending, lambda: history
    ) == UploadProgress(2, 100, 200, bytes_per_second=0)
    assert uploads.observe(
        WriteStatus(0, 0), core(1), {}, lambda: history
    ) == UploadProgress(None)
    assert uploads.observe(
        WriteStatus(1, 0), core(1), pending, lambda: history
    ) == UploadProgress(2, 100, 200, bytes_per_second=0)
