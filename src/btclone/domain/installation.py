"""Legacy installation metadata and developer-only reviewed fixture contracts."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Dependency(StrEnum):
    RCLONE = "rclone"
    WINFSP = "winfsp"


class Stage(StrEnum):
    CHECKING = "checking"
    DOWNLOADING = "downloading"
    VERIFYING = "verifying"
    EXTRACTING = "extracting"
    INSTALLING = "installing"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    RESTART_REQUIRED = "restart_required"
    READY = "ready"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Artifact:
    dependency: Dependency
    version: str
    url: str
    sha256: str
    size: int
    archive_members: tuple[str, ...] = ()
    publisher: str = ""
    certificate_sha256: str = ""


@dataclass(frozen=True)
class Progress:
    dependency: Dependency
    stage: Stage
    completed_bytes: int | None = None
    total_bytes: int | None = None


@dataclass(frozen=True)
class InstallRecord:
    dependency: Dependency
    version: str
    path: str
    ownership: str
    artifact_sha256: str
    restart_boot: str = ""


@dataclass(frozen=True)
class InstallRun:
    id: str
    dependency: Dependency
    stage: Stage
    directory: str
    destination: str
    pid: int = 0
    process_created: str = ""
    candidate: str = ""
    boot: str = ""
    executable_sha256: str = ""


ProgressSink = Callable[[Progress], None]


class InstallationRepository(Protocol):
    """Existing installation records are hints, with no mutation capability."""

    def records(self) -> tuple[InstallRecord, ...]: ...
