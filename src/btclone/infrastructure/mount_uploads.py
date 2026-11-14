"""Combine the owned rclone's VFS queue and upload accounting for display."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from btclone.domain.models import OperationError
from btclone.domain.mounts import UploadProgress, WriteStatus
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


@dataclass(frozen=True)
class _File:
    size: int | None
    done: int | None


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
            size, min(size, done) if size is not None and done is not None else done
        )
    return files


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


class MountUploads:
    """Keep only aggregate completions and a time boundary for one process."""

    def __init__(self) -> None:
        self._reset(0, datetime.now(UTC))

    def _reset(self, successful: int | None, cutoff: datetime) -> None:
        self.cutoff = cutoff
        self.successful = successful
        self.files = 0
        self.bytes = 0
        self.in_progress = False

    def observe(
        self,
        writes: WriteStatus,
        core: dict[str, Any],
        queue: dict[str, Any],
        read_history: Callable[[], dict[str, Any]],
        *,
        sampled_at: datetime | None = None,
    ) -> UploadProgress | None:
        """Report a byte-weighted snapshot, retaining successful uploads until idle."""
        transfers = count(core.get("transfers"))
        active = _active(core)
        if (
            writes.queued == writes.uploading == 0
            and active == {}
            and queue.get("queue") == []
        ):
            self._reset(transfers, sampled_at or datetime.now(UTC))
            return None

        files = _pending(queue, active) if active is not None else None
        if not files:
            return self._unavailable(writes, core, active)

        self.in_progress = True
        done = _sum_known(file.done for file in files.values())
        try:
            history = read_history()
        except OperationError:
            history = {}
        if not self._collect(history, transfers, files):
            return UploadProgress(None, done, pending_files=len(files))

        total = _sum_known(file.size for file in files.values())
        return UploadProgress(
            self.files + len(files),
            self.bytes + done if done is not None else None,
            self.bytes + total if total is not None else None,
        )

    def _collect(
        self,
        history: dict[str, Any],
        successful: int | None,
        pending: dict[str, _File],
    ) -> bool:
        entries = history.get("transferred")
        if not isinstance(entries, list):
            return False
        recent = []
        for entry in entries:
            if not isinstance(entry, dict):
                return False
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
                return False
            if stamp > self.cutoff:
                recent.append((stamp, entry))

        # The process-wide success counter detects a gap if rclone pruned
        # completions before they could be read. It includes downloads as well.
        if (
            successful is None
            or self.successful is None
            or successful - self.successful != len(recent)
        ):
            return False
        files, transferred_bytes = 0, 0
        cutoff = self.cutoff
        accepted = 0
        for stamp, entry in sorted(recent, key=lambda item: item[0]):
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
            cutoff = stamp
            accepted += 1
        self.files += files
        self.bytes += transferred_bytes
        self.cutoff = cutoff
        self.successful += accepted
        return True

    def _unavailable(
        self, writes: WriteStatus, core: dict[str, Any], active: dict[str, _File] | None
    ) -> UploadProgress | None:
        if writes.queued or writes.uploading or active_uploads(core):
            self.in_progress = True
        if not self.in_progress:
            return None
        done = _sum_known(file.done for file in active.values()) if active else None
        pending = None
        if (
            writes.queued is not None
            and active is not None
            and writes.uploading == len(active)
        ):
            pending = (writes.queued + len(active)) or None
        return UploadProgress(None, done, pending_files=pending)


def _sum_known(values: Iterable[int | None]) -> int | None:
    total = 0
    for value in values:
        if value is None:
            return None
        total += value
    return total
