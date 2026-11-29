"""Language-neutral evidence shared by rclone operations."""

import re
from dataclasses import dataclass
from enum import StrEnum

from btclone.domain.models import Issue, OperationError


class RcloneResponseError(OperationError):
    """Keep upstream wording separate from the exception's public issue code."""

    __slots__ = ("rclone_message",)

    def __init__(self, issue: Issue, rclone_message: str = "") -> None:
        super().__init__(issue)
        self.rclone_message = rclone_message


class RcloneCause(StrEnum):
    AUTHORIZATION_DENIED = "authorization_denied"
    TOKEN_EXCHANGE = "token_exchange"
    AUTHENTICATION = "authentication"
    PERMISSION = "permission"
    TLS = "tls"
    SSH_HOST_KEY = "ssh_host_key"
    DNS = "dns"
    CONNECTION = "connection"
    TIMEOUT = "timeout"
    PORT_IN_USE = "port_in_use"
    PATH = "path"
    INVALID_OPTION = "invalid_option"
    RATE_LIMIT = "rate_limit"
    SERVER_ERROR = "server_error"
    SERVICE_UNAVAILABLE = "service_unavailable"
    CONFIG_SAVE = "config_save"
    UNSUPPORTED = "unsupported"
    SPACE = "space"
    WINFSP = "winfsp"


_HTTP_CAUSES = {
    401: RcloneCause.AUTHENTICATION,
    403: RcloneCause.PERMISSION,
    404: RcloneCause.PATH,
    408: RcloneCause.TIMEOUT,
    429: RcloneCause.RATE_LIMIT,
    500: RcloneCause.SERVER_ERROR,
    502: RcloneCause.SERVICE_UNAVAILABLE,
    503: RcloneCause.SERVICE_UNAVAILABLE,
    504: RcloneCause.SERVICE_UNAVAILABLE,
}


def valid_rclone_version(version: str) -> bool:
    """Accept only the public version form recognized by dependency detection."""
    return re.fullmatch(r"\d+\.\d+\.\d+(?:[-\w.]+)?", version) is not None


def http_cause(status: int | None) -> RcloneCause | None:
    return _HTTP_CAUSES.get(status) if status is not None else None


@dataclass(frozen=True)
class RcloneFailure:
    """A classified error. Provider response text stays at the adapter boundary."""

    cause: RcloneCause | None = None
    provider_status: int | None = None
