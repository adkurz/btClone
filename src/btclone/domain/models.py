"""Immutable nonsecret state exchanged across worker and GUI boundaries."""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from btclone.domain.hotkeys import DEFAULT_TOGGLE_HOTKEY


class Language(StrEnum):
    """Built-in preference keys, alongside dynamically discovered locales."""

    SYSTEM = "system"
    ENGLISH = "en"
    GERMAN = "de"


def language_preference(value: object) -> str:
    """Validate stored and CLI locale identifiers before resource lookup."""
    if isinstance(value, str) and (
        value == Language.SYSTEM
        or re.fullmatch(r"[A-Za-z]{2,3}(?:[_-][A-Za-z0-9]{1,8}){0,4}", value)
    ):
        return value
    raise ValueError("Invalid language identifier")


class Appearance(StrEnum):
    """Native wx appearance requested on the next application start."""

    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


class SizeUnit(StrEnum):
    """Locale-independent preference for displaying measured byte values."""

    AUTOMATIC = "automatic"
    BYTES = "bytes"
    KB = "kb"
    MB = "mb"
    GB = "gb"


class NotificationMode(StrEnum):
    ERRORS = "errors"
    ALL = "all"
    QUIET = "quiet"


class State(StrEnum):
    NOT_CHECKED = "not_checked"
    MISSING = "missing"
    READY = "ready"
    INVALID = "invalid"
    FAILED = "failed"


class Issue(StrEnum):
    SCHEDULE_INPUT = "schedule_input"
    SCHEDULE_CLOCK = "schedule_clock"
    SCHEDULE_PREVIEW_ONLY = "schedule_preview_only"
    SCHEDULE_CHANGED = "schedule_changed"
    SCHEDULE_PROFILE_CHANGED = "schedule_profile_changed"
    TRANSFER_INPUT = "transfer_input"
    TRANSFER_DEFAULTS = "transfer_defaults"
    TRANSFER_BUSY = "transfer_busy"
    QUEUE_CHANGED = "queue_changed"
    QUEUE_FULL = "queue_full"
    TRANSFER_MOUNTS = "transfer_mounts"
    TRANSFER_REVIEW = "transfer_review"
    TRANSFER_FAILED = "transfer_failed"
    HOTKEY_INVALID = "hotkey_invalid"
    HOTKEY_UNAVAILABLE = "hotkey_unavailable"
    NONE = "none"
    MISSING = "missing"
    PATH = "path"
    ARCHITECTURE = "architecture"
    VERSION = "version"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    OUTPUT_LIMIT = "output_limit"
    COMMAND_TOO_LONG = "command_too_long"
    CHANGED = "changed"
    CHECK_FAILED = "check_failed"
    STATE_STORAGE = "state_storage"
    PRIVATE_STORAGE = "private_storage"
    ACTIVITY_STORAGE = "activity_storage"
    WORK_QUEUE_FULL = "work_queue_full"
    UNEXPECTED = "unexpected"
    ACTIVATION = "activation"
    DOWNLOAD = "download"
    HASH = "hash"
    ARCHIVE = "archive"
    SIGNATURE = "signature"
    TRUST_UNAVAILABLE = "trust_unavailable"
    DESTINATION = "destination"
    ALREADY_INSTALLED = "already_installed"
    ELEVATION = "elevation"
    INSTALLER = "installer"
    OUTCOME_UNKNOWN = "outcome_unknown"
    CLEANUP = "cleanup"
    BACKUP_IN_USE = "backup_in_use"
    WORK_FILES_FULL = "work_files_full"  # Historical Activity records.
    CONFIG_MISSING = "config_missing"
    CONFIG_INVALID = "config_invalid"
    CONFIG_LOCKED = "config_locked"
    CONFIG_CONFLICT = "config_conflict"
    CONFIG_ACCESS = "config_access"
    CONFIG_SPECIAL = "config_special"
    CONFIG_RECOVERY = "config_recovery"
    CREDENTIAL = "credential"
    RC = "rc"
    CONFIG_CONTEXT = "config_context"
    REMOTE_INPUT = "remote_input"
    REMOTE_NAME_EXISTS = "remote_name_exists"
    REMOTE_CREATE_TRANSFER = "remote_create_transfer"
    REMOTE_CHANGE_TRANSFER = "remote_change_transfer"
    REMOTE_CHANGE_MOUNT = "remote_change_mount"
    REMOTE_DELETE_TRANSFER = "remote_delete_transfer"
    REMOTE_DELETE_MOUNT = "remote_delete_mount"
    REMOTE_DELETE_PROFILE = "remote_delete_profile"
    REMOTE_METADATA = "remote_metadata"
    REMOTE_DEPENDENCY = "remote_dependency"
    REMOTE_UNSUPPORTED = "remote_unsupported"
    REMOTE_SETUP = "remote_setup"
    REMOTE_STALE = "remote_stale"
    REMOTE_CONNECTION = "remote_connection"
    REMOTE_CONTEXT = "remote_context"
    REMOTE_CRYPT_CONFIRM = "remote_crypt_confirm"
    MOUNT_INPUT = "mount_input"
    MOUNT_BUSY = "mount_busy"
    MOUNT_DEPENDENCY = "mount_dependency"
    MOUNT_START = "mount_start"
    MOUNT_WRITES = "mount_writes"
    MOUNT_UPLOAD_ACTIVE = "mount_upload_active"
    MOUNT_RECOVERY = "mount_recovery"
    MOUNT_CACHE_REMOVAL = "mount_cache_removal"
    MOUNT_IDENTITY = "mount_identity"
    MOUNT_SESSION = "mount_session"
    MOUNT_REDIRECTION = "mount_redirection"
    MOUNT_SPACE = "mount_space"
    LOGIN_STARTUP = "login_startup"
    TRAY = "tray"


@dataclass(frozen=True)
class Assessment:
    state: State = State.NOT_CHECKED
    issue: Issue = Issue.NONE
    path: str = ""
    version: str = ""
    architecture: str = ""
    sha256: str = ""
    identity: str = ""
    checked_at: str = ""
    ownership: str = "external"


@dataclass(frozen=True)
class TransferLimits:
    """Process slots and aggregate transfer bandwidth in bytes per second."""

    jobs: int = 1
    bandwidth: int = 0

    def __post_init__(self) -> None:
        if (
            type(self.jobs) is not int
            or not 1 <= self.jobs <= 8
            or type(self.bandwidth) is not int
            or not 0 <= self.bandwidth <= 2**63 - 1
        ):
            raise ValueError("Invalid transfer limits")

    @property
    def slots(self) -> int:
        # Never pass a zero (unlimited) share for a tiny positive budget.
        return min(self.jobs, self.bandwidth or self.jobs)

    def effective(self, profile_limit: int | None) -> int | None:
        if not self.bandwidth:
            return profile_limit
        share = self.bandwidth // self.slots
        return min(share, profile_limit or share)


@dataclass(frozen=True)
class QueuePreferences:
    """Dispatch policy, independent of the current jobs and pause state."""

    pause_on_error: bool = False
    auto_resume: bool = False

    def __post_init__(self) -> None:
        if type(self.pause_on_error) is not bool or type(self.auto_resume) is not bool:
            raise ValueError("Invalid queue preferences")


@dataclass(frozen=True)
class Settings:
    language: str = Language.SYSTEM
    selected: Assessment | None = None
    revision: int = 0
    close_to_tray: bool = False
    toggle_window_hotkey: str = DEFAULT_TOGGLE_HOTKEY
    size_unit: SizeUnit = SizeUnit.AUTOMATIC
    notifications: NotificationMode = NotificationMode.ERRORS
    appearance: Appearance = Appearance.SYSTEM
    default_mount_parent: str = ""
    transfer_limits: TransferLimits = TransferLimits()
    queue_preferences: QueuePreferences = QueuePreferences()


@dataclass(frozen=True)
class Discovery:
    candidates: tuple[Assessment, ...]
    winfsp: Assessment
    selected: Assessment | None


class OperationError(Exception):
    """Carries a safe code only; raw OS/subprocess diagnostics are never UI text."""

    def __init__(self, issue: Issue) -> None:
        self.issue = issue
        super().__init__(issue.value)


class SettingsRepository(Protocol):
    def load(self) -> Settings: ...
    def save(self, settings: Settings) -> Settings: ...


class DependencyProbe(Protocol):
    def rclone(self, path: str) -> Assessment: ...
    def candidates(self) -> tuple[str, ...]: ...
    def winfsp(self) -> Assessment: ...
