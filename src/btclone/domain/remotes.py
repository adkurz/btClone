"""Provider-driven forms and configuration-scoped remote identities."""

import math
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import RcloneCause, RcloneResponseError

if TYPE_CHECKING:
    from btclone.domain.configuration import ConfigView


SetupFailureReason = RcloneCause
MAX_REMOTE_NAME = 256


class RemoteSetupError(RcloneResponseError):
    """Carry RC evidence and the upstream wording for the setup dialog."""

    def __init__(
        self,
        reason: SetupFailureReason | None,
        issue: Issue = Issue.REMOTE_SETUP,
        *,
        provider_status: int | None = None,
        control_status: int | None = None,
        rclone_message: str = "",
    ) -> None:
        super().__init__(issue, rclone_message)
        self.reason = reason
        self.provider_status = provider_status
        self.control_status = control_status


def safe_backend(value: str) -> str:
    """Retain bounded public rclone identifiers, including names with spaces.

    This display/schema boundary never interprets backend options. Invalid raw
    configuration values remain hidden rather than becoming diagnostic text.
    """
    return value if re.fullmatch(r"[a-z][a-z0-9_ ]{0,127}", value) else ""


def remote_name(value: str) -> str:
    """Use rclone's Unicode name rules; reject Windows drive ambiguity."""
    if (
        not value
        or len(value) > MAX_REMOTE_NAME
        or value.startswith(("-", " "))
        or value.endswith(" ")
        or len(value) == 1
        or any(not (c.isalnum() or c in "_-. +@") for c in value)
    ):
        raise OperationError(Issue.REMOTE_INPUT)
    return value


def new_remote_name(value: str, existing: Collection[str]) -> str:
    """Validate a new name against rclone's case-sensitive section names."""
    name = remote_name(value)
    if name in existing:
        raise OperationError(Issue.REMOTE_NAME_EXISTS)
    return name


def parse_rclone_boolean(value: str) -> bool:
    """Parse the boolean spellings accepted by rclone's Go configuration loader."""
    if value in {"1", "t", "T", "TRUE", "true", "True"}:
        return True
    if value in {"0", "f", "F", "FALSE", "false", "False"}:
        return False
    raise OperationError(Issue.REMOTE_INPUT)


@dataclass(frozen=True)
class Option:
    name: str
    help: str
    kind: str = "string"
    default: str = field(default="", repr=False)
    required: bool = False
    password: bool = False
    sensitive: bool = False
    advanced: bool = False
    exclusive: bool = False
    examples: tuple[tuple[str, str], ...] = ()
    provider: str = ""
    hidden: bool = False
    # Conceal private answers without changing rclone's password encoding flag.
    private_input: bool = False
    wrapper_target: bool = False

    @property
    def secret(self) -> bool:
        # Sensitive controls rclone's redacted exports, not password input:
        # host/user/account identifiers also carry it. Typed boolean switches
        # may refer to credentials in their names. Explicit protection wins.
        return (
            self.password
            or self.private_input
            or (
                self.kind != "bool"
                and bool(
                    re.search(
                        r"password|token|secret|key_pem|api_key|access_key|cookie",
                        self.name,
                        re.I,
                    )
                )
            )
        )

    def _check_size(self, value: str) -> None:
        # Named wrapper targets use the controller's request budget. Keep
        # ordinary options and local paths subject to their existing limits.
        if len(value) > 65536:
            prefix, separator, _ = value[: MAX_REMOTE_NAME + 1].partition(":")
            if not self.wrapper_target or self.secret or not separator:
                raise OperationError(Issue.REMOTE_INPUT)
            remote_name(prefix)

    def validate(self, value: str) -> str:
        self._check_size(value)
        if "\0" in value or (self.required and not value):
            raise OperationError(Issue.REMOTE_INPUT)
        if self.exclusive and value and value not in {v for v, _ in self.examples}:
            raise OperationError(Issue.REMOTE_INPUT)
        if value:
            if self.kind == "bool" and value not in {"true", "false"}:
                raise OperationError(Issue.REMOTE_INPUT)
            if re.fullmatch(r"u?int(8|16|32|64)?", self.kind):
                if not re.fullmatch(r"-?\d{1,20}", value):
                    raise OperationError(Issue.REMOTE_INPUT)
                width = re.search(r"\d+", self.kind)
                bits = int(width[0]) if width else 64
                low, high = (
                    (0, 2**bits)
                    if self.kind.startswith("u")
                    else (-(2 ** (bits - 1)), 2 ** (bits - 1))
                )
                if not low <= int(value) < high:
                    raise OperationError(Issue.REMOTE_INPUT)
            if self.name == "port" and (
                not re.fullmatch(r"\d{1,5}", value) or not 1 <= int(value) <= 65535
            ):
                raise OperationError(Issue.REMOTE_INPUT)
            if self.kind == "Tristate" and value not in {"true", "false", "unset"}:
                raise OperationError(Issue.REMOTE_INPUT)
            if self.kind == "float64":
                try:
                    valid = math.isfinite(float(value))
                except ValueError:
                    valid = False
                if not valid:
                    raise OperationError(Issue.REMOTE_INPUT)
            if (
                self.kind == "SizeSuffix"
                and value != "off"
                and not re.fullmatch(
                    r"\d+(\.\d+)?\s*([kKmMgGtTpP]([iI]([bB])?|[bB])?|[bB])?", value
                )
            ):
                raise OperationError(Issue.REMOTE_INPUT)
            if (
                self.kind == "Duration"
                and value not in {"off", "0"}
                and not re.fullmatch(
                    r"-?(\d+(\.\d+)?(ns|us|µs|ms|s|m|h|d|w|M|y))+|-?\d+(\.\d+)?", value
                )
            ):
                raise OperationError(Issue.REMOTE_INPUT)
        return value

    def applies_to(self, provider: str) -> bool:
        if not self.provider:
            return True
        matched = provider in self.provider.lstrip("!").split(",")
        return not matched if self.provider.startswith("!") else matched


@dataclass(frozen=True)
class Provider:
    name: str
    description: str
    options: tuple[Option, ...]
    prefix: str = ""
    virtual: bool | None = None

    def option(self, name: str) -> Option:
        return next((o for o in self.options if o.name == name), Option(name, ""))


@dataclass(frozen=True)
class Remote:
    config_id: str
    remote_id: str
    revision: str
    name: str
    backend: str

    def __post_init__(self) -> None:
        for value in (self.config_id, self.remote_id):
            if str(UUID(value)) != value:
                raise ValueError("Invalid remote identity")
        if not re.fullmatch(r"[a-f0-9]{64}", self.revision):
            raise ValueError("Invalid remote revision")


@dataclass(frozen=True)
class RemoteEditor:
    remote: Remote | None
    provider: Provider
    values: dict[str, str] = field(repr=False)
    present: frozenset[str] = frozenset()
    config_id: str | None = None
    targets: tuple[Remote, ...] = ()
    # Memory-only native password inputs, never ordinary values or diagnostics.
    passwords: dict[str, str | None] = field(
        default_factory=dict[str, str | None], repr=False
    )


@dataclass(frozen=True)
class ProviderCatalog:
    config_id: str
    providers: tuple[Provider, ...]
    remotes: tuple[Remote, ...] = ()


@dataclass(frozen=True)
class Question:
    option: Option
    retry: bool = False


class ConnectionState(StrEnum):
    SUCCESS = "success"
    AUTHENTICATION = "authentication"
    PERMISSION = "permission"
    TRUST = "trust"
    TLS = "tls"
    UNSUPPORTED = "unsupported"
    DNS = "dns"
    NETWORK = "network"
    TIMEOUT = "timeout"
    PATH = "path"
    RATE_LIMIT = "rate_limit"
    SERVICE_UNAVAILABLE = "service_unavailable"
    LOCAL_CONTROL = "local_control"
    LOCAL_CONTROL_TIMEOUT = "local_control_timeout"
    FAILED = "failed"


class ConnectionStage(StrEnum):
    READ_CONFIGURATION = "read_configuration"
    READ_BACKENDS = "read_backends"
    START_CONTROL = "start_control"
    LIST_DIRECTORY = "list_directory"


@dataclass(frozen=True)
class ConnectionResult:
    """Revision-bound test result and display-only upstream wording."""

    remote: Remote
    state: ConnectionState
    checked_at: str
    stage: ConnectionStage = ConnectionStage.LIST_DIRECTORY
    rclone_version: str = ""
    provider_status: int | None = None
    control_status: int | None = None
    cause: RcloneCause | None = None
    rclone_message: str = field(default="", repr=False)


@dataclass(frozen=True)
class RemoteResult:
    remotes: tuple[Remote, ...] = ()
    question: Question | None = None
    config_view: ConfigView | None = None


@dataclass(frozen=True)
class SetupOutcome:
    """Remote setup result and safe presentation data from the worker."""

    result: RemoteResult | None = None
    issue: Issue = Issue.NONE
    reason: SetupFailureReason | None = None
    config_view: ConfigView | None = None
    provider_status: int | None = None
    control_status: int | None = None
    rclone_version: str = ""
    rclone_message: str = field(default="", repr=False)
