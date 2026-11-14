"""Mount progress through queue, accounting and completed-transfer samples."""

from datetime import UTC, datetime, timedelta

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import UploadProgress, WriteStatus
from btclone.infrastructure.mount_uploads import MountUploads


def core(transfers, *active):
    return {"transfers": transfers, "transferring": list(active)}


def queued(name, size, *, uploading=False):
    return {"name": name, "size": size, "uploading": uploading}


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
        ) == UploadProgress(2, 100, 200)

    assert uploads.observe(
        WriteStatus(2, 0),
        core(3),
        {"queue": [queued("second", 100), queued("third", 200)]},
        history,
    ) == UploadProgress(3, 100, 400)


def test_direct_upload_shows_processed_bytes_for_unknown_size():
    uploads = MountUploads()
    snapshot = uploads.observe(
        WriteStatus(0, 0),
        core(0, {"name": "stream", "size": -1, "bytes": 25, "dstFs": "remote:"}),
        {"queue": []},
        lambda: {"transferred": []},
    )
    assert snapshot == UploadProgress(1, 25)
    assert snapshot.percent is None


def test_missing_completion_history_preserves_pending_count():
    uploads = MountUploads()
    queue = {"queue": [queued("next", 100)]}
    stats = WriteStatus(1, 0)

    def failed_history():
        raise OperationError(Issue.RC)

    assert uploads.observe(stats, core(1), queue, failed_history) == UploadProgress(
        None, 0, pending_files=1
    )
    assert uploads.observe(
        stats, core(1), queue, lambda: {"transferred": []}
    ) == UploadProgress(None, 0, pending_files=1)
    assert uploads.observe(stats, core(1), {}, failed_history) == UploadProgress(
        None, pending_files=1
    )


def test_initial_unavailable_queue_is_distinct_from_verified_idle():
    uploads = MountUploads()

    def history():
        return {"transferred": []}

    assert uploads.observe(WriteStatus(0, 0), core(0), {}, history) == UploadProgress(
        None
    )
    assert uploads.observe(WriteStatus(0, 0), core(0), {"queue": []}, history) is None


def test_uncertain_status_does_not_reset_completed_uploads():
    uploads = MountUploads()
    complete = completion("first", 100, datetime.now(UTC) + timedelta(milliseconds=1))
    history = {"transferred": [complete]}
    pending = {"queue": [queued("second", 100)]}
    assert uploads.observe(
        WriteStatus(1, 0), core(1), pending, lambda: history
    ) == UploadProgress(2, 100, 200)
    assert uploads.observe(
        WriteStatus(0, 0), core(1), {}, lambda: history
    ) == UploadProgress(None)
    assert uploads.observe(
        WriteStatus(1, 0), core(1), pending, lambda: history
    ) == UploadProgress(2, 100, 200)
