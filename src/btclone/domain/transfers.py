"""Config-scoped directory transfers and measured, nonsecret run history."""

import math
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from uuid import UUID, uuid4

from btclone.domain.bisync import RESYNC_MODES, BisyncOptions
from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import (
    RcloneCause,
    http_cause,
    valid_rclone_version,
)

MAX_DIAGNOSTICS = 12


class TransferDiagnosticKind(StrEnum):
    ERROR = "error"
    COMMAND_FAILED = "command_failed"
    FILESYSTEM = "filesystem"
    PERMISSION = "permission"
    AUTHENTICATION = "authentication"
    TLS = "tls"
    SSH_HOST_KEY = "ssh_host_key"
    DNS = "dns"
    CONNECTION = "connection"
    TIMEOUT = "timeout"
    PATH = "path"
    RATE_LIMIT = "rate_limit"
    SERVICE_UNAVAILABLE = "service_unavailable"
    INVALID_OPTION = "invalid_option"
    UNSUPPORTED = "unsupported"
    SPACE = "space"
    HTTP = "http"
    BISYNC_ACCESS = "bisync_access"
    BISYNC_RESYNC = "bisync_resync"


@dataclass(frozen=True)
class TransferDiagnostic:
    """An application-owned category with optional bounded HTTP status evidence."""

    kind: TransferDiagnosticKind
    status: int | None = None

    def __post_init__(self) -> None:
        if type(self.kind) is not TransferDiagnosticKind:
            raise ValueError("Invalid transfer diagnostic kind")
        if self.kind == TransferDiagnosticKind.HTTP:
            if type(self.status) is not int or not 400 <= self.status <= 599:
                raise ValueError("Invalid HTTP error status")
        elif self.status is not None:
            raise ValueError("Unexpected HTTP error status")

    @property
    def cause(self) -> RcloneCause | None:
        if self.kind == TransferDiagnosticKind.HTTP:
            return http_cause(self.status)
        return _TRANSFER_CAUSES.get(self.kind.value)


_TRANSFER_CAUSES = {cause.value: cause for cause in RcloneCause}


class TransferKind(StrEnum):
    COPY = "copy"
    MOVE = "move"
    SYNC = "sync"
    BISYNC = "bisync"


class TransferState(StrEnum):
    PREVIEWING = "previewing"
    REVIEW = "review"
    RUNNING = "running"
    CANCELLING = "cancelling"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"

    @property
    def active(self) -> bool:
        return self in {self.PREVIEWING, self.RUNNING, self.CANCELLING}


def identity(value: str) -> None:
    if str(UUID(value)) != value:
        raise ValueError("Invalid transfer identity")


def text(value: str, limit: int | None = 4096, *, empty: bool = False) -> None:
    if (
        (not value and not empty)
        or (limit is not None and len(value) > limit)
        or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value)
    ):
        raise ValueError("Invalid transfer input")


@dataclass(frozen=True)
class Endpoint:
    """A local absolute directory or a UUID-bound named remote directory."""

    path: str
    remote_id: str = ""

    def __post_init__(self) -> None:
        if self.remote_id:
            text(self.path, None, empty=True)
            identity(self.remote_id)
            if (
                self.path.startswith(("/", "\\"))
                or "\\" in self.path
                or ":" in self.path
                or ".." in PurePosixPath(self.path).parts
            ):
                raise ValueError("Invalid remote directory")
        else:
            text(self.path)
            path = Path(self.path)
            if (
                not path.is_absolute()
                or path == Path(path.anchor)
                or ".." in path.parts
                or self.path.startswith("\\\\")
                or ":" in self.path[2:]
            ):
                raise ValueError("Invalid local directory")


@dataclass(frozen=True)
class TransferDefaults:
    """Public defaults read from the selected executable, never btClone presets."""

    bandwidth: int
    transfers: int
    checkers: int
    max_delete: int
    checksum: bool
    bisync: BisyncOptions = field(default_factory=BisyncOptions)

    def __post_init__(self) -> None:
        for value, minimum, maximum in (
            (self.bandwidth, 0, 2**63 - 1),
            (self.transfers, 1, 2**63 - 1),
            (self.checkers, 1, 2**63 - 1),
            (self.max_delete, -1, 2**63 - 1),
        ):
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError("Unsupported rclone transfer default")
        if type(self.checksum) is not bool:
            raise ValueError("Invalid rclone checksum default")


@dataclass(frozen=True)
class TransferProfile:
    profile_id: str
    config_id: str
    name: str
    source: Endpoint
    destination: Endpoint
    kind: TransferKind = TransferKind.COPY
    includes: tuple[str, ...] = ()
    excludes: tuple[str, ...] = ()
    # None delegates to the selected rclone; explicit saved values stay authoritative.
    bandwidth: int | None = None  # Bytes/second; zero is unlimited.
    transfers: int | None = None
    checkers: int | None = None
    max_delete: int | None = None  # Minus one is unlimited; zero blocks deletions.
    checksum: bool = False
    backup: Endpoint | None = None
    bisync: BisyncOptions = field(default_factory=BisyncOptions)
    source_backup: Endpoint | None = None

    def __post_init__(self) -> None:
        identity(self.profile_id)
        identity(self.config_id)
        text(self.name, 120)
        if type(self.kind) is not TransferKind or self.source == self.destination:
            raise ValueError("Invalid transfer operation")
        for value, minimum, maximum in (
            (self.bandwidth, 0, 2**63 - 1),
            (self.transfers, 1, 2**63 - 1),
            (self.checkers, 1, 2**63 - 1),
            (self.max_delete, -1, 2**63 - 1),
        ):
            if value is not None and (
                type(value) is not int or not minimum <= value <= maximum
            ):
                raise ValueError("Invalid transfer limit")
        if type(self.checksum) is not bool:
            raise ValueError("Invalid checksum setting")
        for patterns in (self.includes, self.excludes):
            if type(patterns) is not tuple or len(patterns) > 100:
                raise ValueError("Too many filters")
            for pattern in patterns:
                text(pattern, 1024)
        if (
            self.backup
            and self.kind != TransferKind.BISYNC
            and self.backup.remote_id != self.destination.remote_id
        ):
            raise ValueError("Backup must use the destination filesystem")
        if type(self.bisync) is not BisyncOptions:
            raise ValueError("Invalid Bisync settings")
        if self.source_backup and self.kind != TransferKind.BISYNC:
            raise ValueError("Source backups require Bisync")

    def same_transfer_as(self, other: TransferProfile) -> bool:
        """Compare profile identity and all settings except the display name."""
        return (
            self.profile_id == other.profile_id
            and replace(self, name=other.name) == other
        )

    @classmethod
    def new(
        cls, config_id: str, name: str, source: Endpoint, destination: Endpoint
    ) -> TransferProfile:
        return cls(str(uuid4()), config_id, name, source, destination)


@dataclass(frozen=True)
class TransferMetrics:
    bytes: int | None = None
    total: int | None = None
    speed: float | None = None
    eta: float | None = None
    errors: int | None = None
    transfers: int | None = None
    checks: int | None = None
    deletes: int | None = None
    retries: int | None = None

    def __post_init__(self) -> None:
        for key in (
            "bytes",
            "total",
            "errors",
            "transfers",
            "checks",
            "deletes",
            "retries",
        ):
            value = getattr(self, key)
            if value is not None and (
                type(value) is not int or not 0 <= value <= 2**63 - 1
            ):
                raise ValueError("Invalid measured counter")
        for value in (self.speed, self.eta):
            if value is not None and (
                type(value) not in (int, float)
                or not 0 <= value <= 2**63 - 1
                or not math.isfinite(value)
            ):
                raise ValueError("Invalid measured rate")


class TransferFailureStage(StrEnum):
    PREPARE = "prepare"
    START = "start"


@dataclass(frozen=True)
class TransferRun:
    run_id: str
    profile: TransferProfile
    state: TransferState
    started_at: str
    finished_at: str = ""
    metrics: TransferMetrics = field(default_factory=TransferMetrics)
    added: int = 0
    changed: int = 0
    removed: int = 0
    matched: int = 0
    report_errors: int = 0
    issue: Issue = Issue.NONE
    exit_code: int | None = None
    preview: bool = True
    source: str = ""
    destination: str = ""
    config_path: str = ""
    diagnostics: tuple[TransferDiagnostic, ...] = ()
    diagnostics_truncated: bool = False
    # Historical run metadata only; new launches never select this retired mode.
    additions_only: bool = False
    # One reviewed run only. Never save initialization as a recurring profile flag.
    bisync_resync: str = ""
    temporary: bool = False
    rclone_version: str = ""
    failure_stage: TransferFailureStage | None = None

    def __post_init__(self) -> None:
        identity(self.run_id)
        if type(self.rclone_version) is not str or (
            self.rclone_version and not valid_rclone_version(self.rclone_version)
        ):
            raise ValueError("Invalid rclone version")
        if type(self.bisync_resync) is not str or (
            self.bisync_resync
            and (
                self.profile.kind != TransferKind.BISYNC
                or self.bisync_resync not in RESYNC_MODES
            )
        ):
            raise ValueError("Invalid Bisync resync request")
        if (
            type(self.diagnostics) is not tuple
            or len(self.diagnostics) > MAX_DIAGNOSTICS
            or any(type(d) is not TransferDiagnostic for d in self.diagnostics)
            or type(self.diagnostics_truncated) is not bool
            or (
                self.failure_stage is not None
                and type(self.failure_stage) is not TransferFailureStage
            )
        ):
            raise ValueError("Invalid transfer diagnostics")
        for value, endpoint in (
            (self.source, self.profile.source),
            (self.destination, self.profile.destination),
        ):
            text(value, None if endpoint.remote_id else 8192, empty=True)
        text(self.config_path, 8192, empty=True)
        if (
            type(self.state) is not TransferState
            or type(self.issue) is not Issue
            or type(self.preview) is not bool
            or type(self.temporary) is not bool
            or type(self.additions_only) is not bool
            or (
                self.additions_only
                and (self.preview or self.profile.kind != TransferKind.COPY)
            )
        ):
            raise ValueError("Invalid transfer state")
        for stamp in (self.started_at, self.finished_at):
            if stamp and datetime.fromisoformat(stamp).tzinfo is None:
                raise ValueError("Invalid transfer timestamp")
        if not self.started_at:
            raise ValueError("Missing transfer timestamp")
        if self.exit_code is not None and type(self.exit_code) is not int:
            raise ValueError("Invalid exit code")
        for counter in (
            self.added,
            self.changed,
            self.removed,
            self.matched,
            self.report_errors,
        ):
            if type(counter) is not int or not 0 <= counter <= 2**63 - 1:
                raise ValueError("Invalid report counter")

    @property
    def source_removals(self) -> int:
        return (
            self.added + self.changed + self.matched
            if self.profile.kind == TransferKind.MOVE
            else 0
        )

    def require_review(self) -> None:
        if (
            self.state != TransferState.REVIEW
            or not self.preview
            or self.report_errors
            or (self.temporary and self.profile.kind == TransferKind.BISYNC)
        ):
            raise OperationError(Issue.TRANSFER_REVIEW)
        if (
            self.profile.kind == TransferKind.SYNC
            and self.profile.max_delete is not None
            and self.profile.max_delete >= 0
            and self.removed > self.profile.max_delete
        ):
            raise OperationError(Issue.TRANSFER_REVIEW)
