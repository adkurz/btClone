"""Typed installation contracts; consent freezes a reviewed artifact and target."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from rclone_manager.domain.models import Assessment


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
class Offer:
    artifact: Artifact
    destination: str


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


@dataclass(frozen=True)
class InstallResult:
    record: InstallRecord
    assessment: Assessment
    restart_required: bool = False


ProgressSink = Callable[[Progress], None]


class InstallationRepository(Protocol):
    def records(self) -> tuple[InstallRecord, ...]: ...
    def runs(self) -> tuple[InstallRun, ...]: ...
    def save_run(self, run: InstallRun) -> None: ...
    def finish(self, run: InstallRun, record: InstallRecord) -> None: ...


class InstallBackend(Protocol):
    def offer(self, dependency: Dependency) -> Offer: ...
    def install(self, offer: Offer, progress: ProgressSink) -> InstallResult: ...
    def reconcile(self, progress: ProgressSink) -> None: ...
