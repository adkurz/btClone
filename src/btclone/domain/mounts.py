"""Nonsecret mount profiles and measured runtime observations."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from uuid import UUID

from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import RcloneFailure
from btclone.domain.remote_directory import MAX_REMOTE_PATH


class MountMode(StrEnum):
    FIXED = "fixed"
    NETWORK = "network"


class CacheMode(StrEnum):
    OFF = "off"
    MINIMAL = "minimal"
    WRITES = "writes"
    FULL = "full"


class MountState(StrEnum):
    STOPPED = "stopped"
    STARTING = "starting"
    MOUNTED = "mounted"
    DEGRADED = "degraded"
    STOPPING = "stopping"
    BLOCKED = "blocked"
    FAILED = "failed"
    RECOVERING = "recovering"
    NEEDS_ACTION = "needs_action"


class UploadRetry(StrEnum):
    WAITING = "waiting"
    UPLOADING = "uploading"


@dataclass(frozen=True)
class VfsDefaults:
    """Rclone defaults in editor units, with -1 for disabled cache quotas."""

    cache_mode: CacheMode
    numeric: Mapping[str, int]


@dataclass(frozen=True)
class VfsSettings:
    cache_mode: CacheMode | None = None
    read_only: bool = False
    max_size_mib: int | None = None
    max_age_s: int | None = None
    min_free_mib: int | None = None
    cache_poll_s: int | None = None
    write_back_s: int | None = None
    dir_cache_s: int | None = None
    poll_s: int | None = None
    buffer_mib: int | None = None
    read_ahead_mib: int | None = None

    def __post_init__(self) -> None:
        if (
            self.cache_mode is not None and type(self.cache_mode) is not CacheMode
        ) or type(self.read_only) is not bool:
            raise OperationError(Issue.MOUNT_INPUT)
        for value in (self.max_size_mib, self.min_free_mib):
            if value is not None and (type(value) is not int or value < -1):
                raise OperationError(Issue.MOUNT_INPUT)
        for value in (
            self.max_age_s,
            self.cache_poll_s,
            self.write_back_s,
            self.dir_cache_s,
            self.poll_s,
            self.buffer_mib,
            self.read_ahead_mib,
        ):
            if value is not None and (type(value) is not int or value < 0):
                raise OperationError(Issue.MOUNT_INPUT)

    def arguments(self) -> tuple[str, ...]:
        values = (
            ("--vfs-cache-mode", self.cache_mode, ""),
            ("--vfs-cache-max-size", self.max_size_mib, "Mi"),
            ("--vfs-cache-max-age", self.max_age_s, "s"),
            ("--vfs-cache-min-free-space", self.min_free_mib, "Mi"),
            ("--vfs-cache-poll-interval", self.cache_poll_s, "s"),
            ("--vfs-write-back", self.write_back_s, "s"),
            ("--dir-cache-time", self.dir_cache_s, "s"),
            ("--poll-interval", self.poll_s, "s"),
            ("--buffer-size", self.buffer_mib, "Mi"),
            ("--vfs-read-ahead", self.read_ahead_mib, "Mi"),
        )
        return tuple(
            part
            for flag, value, unit in values
            if value is not None
            for part in (flag, "off" if value == -1 else f"{value}{unit}")
        ) + (("--read-only",) if self.read_only else ())


PRESETS = {
    "general": VfsSettings(cache_mode=CacheMode.FULL, max_size_mib=10 * 1024),
    "conservative": VfsSettings(
        cache_mode=CacheMode.WRITES, buffer_mib=4, write_back_s=1
    ),
    "readonly": VfsSettings(cache_mode=CacheMode.OFF, read_only=True, buffer_mib=4),
}


@dataclass(frozen=True)
class MountProfile:
    profile_id: str
    config_id: str
    remote_id: str
    name: str
    subpath: str = ""
    target: str = "auto"
    mode: MountMode = MountMode.FIXED
    cache_root: str = ""
    vfs: VfsSettings = field(default_factory=VfsSettings)
    automatic_recovery: bool = False
    automount: bool = False

    def __post_init__(self) -> None:
        for identity in (self.profile_id, self.config_id, self.remote_id):
            if str(UUID(identity)) != identity:
                raise OperationError(Issue.MOUNT_INPUT)
        if (
            not self.name.strip()
            or len(self.name) > 128
            or any(
                ord(c) < 32
                for c in self.name + self.subpath + self.target + self.cache_root
            )
            or len(self.subpath) > MAX_REMOTE_PATH
            or len(self.target) > 260
            or len(self.cache_root) > 4096
            or type(self.mode) is not MountMode
            or type(self.vfs) is not VfsSettings
            or type(self.automatic_recovery) is not bool
            or type(self.automount) is not bool
            or (self.cache_root and not Path(self.cache_root).is_absolute())
        ):
            raise OperationError(Issue.MOUNT_INPUT)
        if (
            self.target != "auto"
            and not re.fullmatch(r"[D-Z]:", self.target)
            and (not Path(self.target).is_absolute() or self.mode != MountMode.FIXED)
        ):
            raise OperationError(Issue.MOUNT_INPUT)


@dataclass(frozen=True)
class UploadProgress:
    """Display data for the current upload period on one mount."""

    files: int | None
    bytes_done: int | None = None
    total_bytes: int | None = None
    pending_files: int | None = None
    bytes_per_second: float | None = None

    @property
    def percent(self) -> int | None:
        if self.bytes_done is None or self.total_bytes is None:
            return None
        return 100 * self.bytes_done // self.total_bytes if self.total_bytes else 0


@dataclass(frozen=True)
class WriteStatus:
    queued: int | None = None
    uploading: int | None = None
    failed: int | None = None
    active_transfers: int | None = None
    cache_open: bool | None = None
    historical_errors_only: bool = False
    progress: UploadProgress | None = None
    retry: UploadRetry | None = None
    core_upload_active: bool = False

    @property
    def has_active_upload(self) -> bool:
        """Recognize uploads from the VFS queue or direction-aware transfer stats."""
        return bool(self.uploading) or self.core_upload_active

    @property
    def has_current_failure(self) -> bool:
        return bool(self.failed) and not self.historical_errors_only

    @property
    def clear(self) -> bool:
        return (
            self.cache_open is False
            and (self.queued, self.uploading, self.active_transfers) == (0, 0, 0)
            and (self.failed == 0 or self.historical_errors_only)
        )


class MountStage(StrEnum):
    PREPARE = "prepare"
    START = "start"
    CACHE = "cache"
    READINESS = "readiness"
    CONTROL = "control"
    UPLOAD = "upload"
    EXIT = "exit"
    STOP = "stop"


@dataclass(frozen=True)
class MountObservation:
    profile_id: str
    state: MountState = MountState.STOPPED
    target: str = ""
    pid: int | None = None
    ready: bool = False
    rc: bool = False
    polling: bool | None = None
    writes: WriteStatus = field(default_factory=WriteStatus)
    issue: Issue = Issue.NONE
    checked_at: str = ""
    suppressed_bytes: int = 0
    desired: bool = False
    retry_attempts: int = 0
    retry_at: float = 0
    retained: bool = False
    automatic: bool = False
    stage: MountStage | None = None
    rclone_failure: RcloneFailure = field(default_factory=RcloneFailure)
    backend: str = ""
    rclone_version: str = ""
    exit_code: int | None = None
    rclone_message: str = field(default="", repr=False)
    rc_grace_until: float | None = None

    @property
    def rc_grace_active(self) -> bool:
        """Only defer a live control fault, even if supervision overrides the sample."""
        return (
            self.rc_grace_until is not None
            and self.pid is not None
            and self.state == MountState.DEGRADED
            and self.issue == Issue.RC
            and self.stage == MountStage.CONTROL
            and not self.writes.has_current_failure
        )

    @property
    def attention_issue(self) -> Issue:
        """Classify a fault from measured state, including failed VFS writes."""
        if self.issue != Issue.NONE:
            return self.issue
        if self.state in {MountState.DEGRADED, MountState.FAILED}:
            return Issue.MOUNT_START
        if self.pid and self.writes.has_current_failure and self.writes.retry is None:
            return Issue.MOUNT_WRITES
        return Issue.NONE
