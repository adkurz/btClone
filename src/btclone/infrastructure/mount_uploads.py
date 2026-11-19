"""Combine the owned rclone's VFS queue and upload accounting for display."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from typing import Any, cast

from btclone.domain.models import OperationError
from btclone.domain.mounts import UploadProgress, UploadRetry, WriteStatus
from btclone.domain.vfs_diagnostics import count


def _upload_direction(entry: object) -> bool | None:
    """Recognize rclone's destination field, including for a streamed write."""
    if isinstance(entry, dict):
        if isinstance(entry.get("dstFs"), str) and entry["dstFs"]:
            return True
        if (
            "dstFs" not in entry
            and isinstance(entry.get("srcFs"), str)
            and entry["srcFs"]
        ):
            return False
    return None


def active_uploads(core: dict[str, Any]) -> bool | None:
    transfers = core.get("transferring", [])
    if not core or not isinstance(transfers, list):
        return None
    unknown = False
    for entry in transfers:
        direction = _upload_direction(entry)
        if direction is True:
            return True
        if direction is None:
            unknown = True
    return None if unknown else False


def active_upload_count(core: dict[str, Any]) -> int | None:
    """Count current uploads when every reported transfer has a known direction."""
    transfers = core.get("transferring", [])
    if not core or not isinstance(transfers, list):
        return None
    directions = [_upload_direction(entry) for entry in transfers]
    return None if None in directions else directions.count(True)


def upload_retry(
    writes: WriteStatus,
    stats: dict[str, Any],
    core: dict[str, Any],
    queue: dict[str, Any],
) -> UploadRetry | None:
    """Report a VFS retry from attempted queue entries and matching counters."""
    disk = stats.get("diskCache")
    entries = queue.get("queue")
    if (
        not writes.has_current_failure
        or core.get("fatalError") is not False
        or not isinstance(disk, dict)
        or count(disk.get("erroredFiles")) != 0
        or disk.get("outOfSpace") is not False
        or not isinstance(entries, list)
    ):
        return None
    names: set[str] = set()
    active = 0
    waiting_retry = active_retry = False
    for entry in entries:
        if not isinstance(entry, dict):
            return None
        name, uploading = entry.get("name"), entry.get("uploading")
        tries = count(entry.get("tries"))
        if (
            not isinstance(name, str)
            or not name
            or name in names
            or type(uploading) is not bool
            or tries is None
        ):
            return None
        names.add(name)
        if uploading:
            active += 1
            active_retry |= tries > 1
        else:
            waiting_retry |= tries > 0
    if (writes.queued, writes.uploading) != (len(entries) - active, active):
        return None
    if waiting_retry:
        return UploadRetry.WAITING
    return UploadRetry.UPLOADING if active_retry else None


@dataclass(frozen=True)
class _File:
    size: int | None
    done: int | None
    bytes_per_second: float | None = None


def _rate(value: object) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    try:
        rate = float(value)
    except OverflowError:
        return None
    return rate if isfinite(rate) and rate >= 0 else None


def _active(core: dict[str, Any]) -> dict[str, _File] | None:
    entries = core.get("transferring", [])
    if not core or not isinstance(entries, list):
        return None
    files: dict[str, _File] = {}
    for entry in entries:
        direction = _upload_direction(entry)
        if direction is False:
            continue
        if direction is None:
            return None
        transfer = cast(dict[str, Any], entry)
        name = transfer.get("name")
        if not isinstance(name, str) or not name or name in files:
            return None
        size, done = count(transfer.get("size")), count(transfer.get("bytes"))
        files[name] = _File(
            size,
            min(size, done) if size is not None and done is not None else done,
            _rate(transfer.get("speedAvg")),
        )
    return files


def _upload_rate(active: dict[str, _File] | None, writes: WriteStatus) -> float | None:
    """Sum the measured rates when all observed uploads are accounted for."""
    uploading = writes.uploading
    if active is None or (uploading is not None and uploading > len(active)):
        return None
    if not active:
        return 0.0 if uploading == 0 and writes.queued else None
    total = 0.0
    for file in active.values():
        if file.bytes_per_second is None:
            return None
        total += file.bytes_per_second
    return total if isfinite(total) else None


def _pending(
    queue: dict[str, Any], active: dict[str, _File]
) -> dict[str, _File] | None:
    entries = queue.get("queue")
    if not isinstance(entries, list):
        return None
    files = active.copy()
    names: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            return None
        name, uploading = entry.get("name"), entry.get("uploading")
        if (
            not isinstance(name, str)
            or not name
            or name in names
            or type(uploading) is not bool
        ):
            return None
        names.add(name)
        size = count(entry.get("size"))
        transfer = active.get(name, _File(None, None))
        done = transfer.done if uploading else 0
        if size is not None and done is not None:
            done = min(size, done)
        files[name] = _File(size, done)
    return files


def _completion_time(value: object) -> datetime | None:
    if isinstance(value, str):
        try:
            stamp = datetime.fromisoformat(value)
            return stamp if stamp.tzinfo is not None else None
        except ValueError:
            pass
    return None


def _completed_since(
    history: dict[str, Any], cutoff: datetime
) -> list[tuple[datetime, dict[str, Any]]] | None:
    entries = history.get("transferred")
    if not isinstance(entries, list):
        return None
    recent = []
    for entry in entries:
        if not isinstance(entry, dict):
            return None
        if entry.get("checked") is True or (
            isinstance(entry.get("error"), str) and entry["error"]
        ):
            continue
        stamp = _completion_time(entry.get("completed_at"))
        if (
            stamp is None
            or entry.get("checked") is not False
            or entry.get("error") != ""
        ):
            return None
        if stamp > cutoff:
            recent.append((stamp, entry))
    return recent


class MountUploads:
    """Keep aggregate completions and their time boundary for one process."""

    def __init__(self) -> None:
        now = datetime.now(UTC)
        self._reset(0, (now, now))

    def _reset(
        self, successful: int | None, stats_window: tuple[datetime, datetime]
    ) -> None:
        self.cutoff, self.idle_sample_end = stats_window
        self.successful = successful
        self.files = 0
        self.bytes = 0

    def observe_active(self, core: dict[str, Any]) -> UploadProgress:
        """Report live accounting without inferring the state of the VFS queue."""
        active = _active(core)
        writes = WriteStatus()
        return self._unavailable(writes, active, _upload_rate(active, writes))

    def observe(
        self,
        writes: WriteStatus,
        core: dict[str, Any],
        queue: dict[str, Any],
        read_history: Callable[[], dict[str, Any]],
        *,
        stats_window: tuple[datetime, datetime] | None = None,
    ) -> UploadProgress | None:
        """Report a byte-weighted snapshot, retaining successful uploads until idle."""
        transfers = count(core.get("transfers"))
        active = _active(core)
        if (
            writes.queued == writes.uploading == 0
            and active == {}
            and queue.get("queue") == []
        ):
            now = datetime.now(UTC)
            self._reset(transfers, stats_window or (now, now))
            return None

        rate = _upload_rate(active, writes)
        files = _pending(queue, active) if active is not None else None
        if not files:
            return self._unavailable(writes, active, rate)

        done = _sum_known(file.done for file in files.values())
        try:
            history = read_history()
        except OperationError:
            history = {}
        if not self._collect(history, transfers, files):
            return UploadProgress(
                None, done, pending_files=len(files), bytes_per_second=rate
            )

        total = _sum_known(file.size for file in files.values())
        return UploadProgress(
            self.files + len(files),
            self.bytes + done if done is not None else None,
            self.bytes + total if total is not None else None,
            bytes_per_second=rate,
        )

    def _collect(
        self,
        history: dict[str, Any],
        successful: int | None,
        pending: dict[str, _File],
    ) -> bool:
        cutoff = self.cutoff
        recent = _completed_since(history, cutoff)
        if recent is None or successful is None or self.successful is None:
            return False
        expected = successful - self.successful
        # core/stats can already count a transfer completed during the idle
        # request. Discard the whole overlap only when the later history
        # accounts for every new success without it.
        if len(recent) > expected:
            cutoff = max(cutoff, self.idle_sample_end)
            recent = [(stamp, entry) for stamp, entry in recent if stamp > cutoff]
        # The counter includes downloads and can expose pruned or ambiguous
        # history. Publish a total only when the records agree with it.
        if len(recent) != expected:
            return False

        files, transferred_bytes = 0, 0
        for stamp, entry in recent:
            direction = _upload_direction(entry)
            if direction is None:
                return False
            if direction:
                name = entry.get("name")
                if not isinstance(name, str) or not name:
                    return False
                if name in pending:
                    # Revisit once the matching pending row disappears.
                    return False
                size = count(entry.get("size"))
                if size is None:
                    size = count(entry.get("bytes"))
                if size is None:
                    return False
                files += 1
                transferred_bytes += size
            cutoff = max(cutoff, stamp)
        self.files += files
        self.bytes += transferred_bytes
        self.cutoff = cutoff
        self.successful = successful
        return True

    def _unavailable(
        self,
        writes: WriteStatus,
        active: dict[str, _File] | None,
        rate: float | None,
    ) -> UploadProgress:
        """Keep an incomplete observation distinct from a verified idle queue."""
        done = _sum_known(file.done for file in active.values()) if active else None
        pending = None
        if (
            writes.queued is not None
            and active is not None
            and writes.uploading == len(active)
        ):
            pending = (writes.queued + len(active)) or None
        return UploadProgress(None, done, pending_files=pending, bytes_per_second=rate)


def _sum_known(values: Iterable[int | None]) -> int | None:
    total = 0
    for value in values:
        if value is None:
            return None
        total += value
    return total
