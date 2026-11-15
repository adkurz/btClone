"""Nonsecret configuration identities, observations and immutable launch contexts."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import UUID, uuid4

if TYPE_CHECKING:
    from btclone.domain.remotes import Remote


class ConfigSourceMode(StrEnum):
    RCLONE_DEFAULT = "rclone_default"
    EXPLICIT_PATH = "explicit_path"
    MANAGED_PRIVATE = "managed_private"


class ConfigProtectionMode(StrEnum):
    PLAINTEXT = "plaintext"
    ENCRYPTED = "encrypted"


class ConfigState(StrEnum):
    READY = "ready"
    LOCKED = "locked"
    MISSING = "missing"
    CHANGED = "changed"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"
    RECOVERY = "recovery"


@dataclass(frozen=True)
class CredentialReference:
    config_id: str
    generation: str
    namespace: str = "btClone"

    def __post_init__(self) -> None:
        for value in (self.config_id, self.generation):
            if str(UUID(value)) != value:
                raise ValueError("Invalid credential identity")
        if self.namespace != "btClone" and not self.namespace.startswith(
            "btClone-test-"
        ):
            raise ValueError("Invalid credential namespace")
        if len(self.namespace) > 80 or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"
            for c in self.namespace
        ):
            raise ValueError("Invalid credential namespace")

    @property
    def service(self) -> str:
        return f"{self.namespace}/config/{self.config_id}/unlock/v1/{self.generation}"

    @property
    def username(self) -> str:
        return "config-unlock"

    @classmethod
    def new(cls, config_id: str, namespace: str = "btClone") -> CredentialReference:
        return cls(config_id, str(uuid4()), namespace)


class SecretStore(Protocol):
    def store(self, reference: CredentialReference, password: str) -> None: ...
    def retrieve(self, reference: CredentialReference) -> str: ...
    def delete(self, reference: CredentialReference) -> None: ...


@dataclass(frozen=True)
class Observation:
    path: str
    target: str
    sha256: str
    identity: str
    protection: ConfigProtectionMode
    writable: bool
    private: bool


@dataclass(frozen=True)
class ConfigBinding:
    config_id: str
    source: ConfigSourceMode
    path: str
    cwd: str
    observation: Observation
    credential: CredentialReference | None = None
    location_context: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if (
            str(UUID(self.config_id)) != self.config_id
            or not Path(self.path).is_absolute()
            or not Path(self.cwd).is_absolute()
        ):
            raise ValueError("Invalid configuration binding")
        if self.observation.path != self.path:
            raise ValueError("Invalid configuration observation")
        if self.credential and self.credential.config_id != self.config_id:
            raise ValueError("Credential belongs to another configuration")
        if (
            self.observation.protection == ConfigProtectionMode.PLAINTEXT
            and self.credential
        ):
            raise ValueError("Plaintext configuration cannot have an active credential")
        allowed = {
            "USERPROFILE",
            "HOME",
            "HOMEDRIVE",
            "HOMEPATH",
            "APPDATA",
            "LOCALAPPDATA",
            "XDG_CONFIG_HOME",
            "RCLONE_CONFIG",
        }
        if (
            len(self.location_context) > len(allowed)
            or len({key for key, _ in self.location_context})
            != len(self.location_context)
            or any(
                key not in allowed or len(value) > 32768
                for key, value in self.location_context
            )
        ):
            raise ValueError("Invalid configuration location context")


@dataclass(frozen=True)
class RemoteMetadata:
    name: str
    backend: str


@dataclass(frozen=True)
class ConfigView:
    binding: ConfigBinding | None
    state: ConfigState
    remotes: tuple[RemoteMetadata, ...] = ()
    discovered_path: str = ""
    # Only active, freshly validated views carry revision-bound identity rows.
    # None distinguishes an inspection/non-ready result from a verified empty list.
    remote_rows: tuple[Remote, ...] | None = None
    # Inspected candidates are not the user's active source.
    is_preview: bool = False
    # The file and metadata committed successfully; only disposable cleanup failed.
    cleanup_failed: bool = False
    # Startup detected a new revision at the same confirmed target and protection.
    revision_changed: bool = False


@dataclass(frozen=True)
class ConfigBackup:
    backup_id: str
    binding: ConfigBinding
    path: str
    sha256: str
    created_at: str

    def __post_init__(self) -> None:
        if (
            str(UUID(self.backup_id)) != self.backup_id
            or not Path(self.path).is_absolute()
            or len(self.sha256) != 64
            or any(char not in "0123456789abcdef" for char in self.sha256)
            or datetime.fromisoformat(self.created_at).tzinfo is None
        ):
            raise ValueError("Invalid configuration backup metadata")


@dataclass(frozen=True)
class PendingConfig:
    operation_id: str
    before: ConfigBinding | None
    after: ConfigBinding
    candidate: str
    candidate_hash: str
    phase: str
    action: str = "replace"
    expected_hash: str = ""
    remote_updates: tuple[tuple[str, str, str], ...] | None = None


@dataclass(frozen=True)
class LaunchContext:
    executable: str
    executable_hash: str
    binding: ConfigBinding
    state_directory: str = ""
