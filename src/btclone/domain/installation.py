"""Legacy installation metadata retained for existing-path discovery."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Dependency(StrEnum):
    RCLONE = "rclone"
    WINFSP = "winfsp"


@dataclass(frozen=True)
class InstallRecord:
    dependency: Dependency
    version: str
    path: str
    ownership: str
    artifact_sha256: str
    restart_boot: str = ""


class InstallationRepository(Protocol):
    """Existing installation records are hints, with no mutation capability."""

    def records(self) -> tuple[InstallRecord, ...]: ...
