"""Classify the directory probe without exposing rclone's response text."""

import re

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.rclone_diagnostics import (
    rc_error_message,
    reported_http_status,
)

_PROVIDER_HTTP_STATES = {
    401: ConnectionState.AUTHENTICATION,
    403: ConnectionState.PERMISSION,
    404: ConnectionState.PATH,
    429: ConnectionState.RATE_LIMIT,
    502: ConnectionState.SERVICE_UNAVAILABLE,
    503: ConnectionState.SERVICE_UNAVAILABLE,
    504: ConnectionState.SERVICE_UNAVAILABLE,
}
_FAILURE_MARKERS = (
    (ConnectionState.TRUST, ("host key", "knownhosts", "known_hosts")),
    (
        ConnectionState.TLS,
        ("x509:", "certificate invalid", "certificate verification", "tls handshake"),
    ),
    (ConnectionState.DNS, ("no such host", "name resolution", "server misbehaving")),
    (
        ConnectionState.TIMEOUT,
        ("timed out", "i/o timeout", "deadline exceeded", "connection timeout"),
    ),
    (
        ConnectionState.NETWORK,
        (
            "connection refused",
            "connection reset",
            "network is unreachable",
            "actively refused",
        ),
    ),
    (
        ConnectionState.AUTHENTICATION,
        (
            "authentication failed",
            "unable to authenticate",
            "login incorrect",
            "invalid credentials",
            "invalid_grant",
            "permission denied (publickey",
        ),
    ),
    (
        ConnectionState.PERMISSION,
        ("permission denied", "access is denied", "forbidden"),
    ),
    (ConnectionState.UNSUPPORTED, ("not supported", "not implemented", "unsupported")),
    (
        ConnectionState.PATH,
        (
            "directory not found",
            "object not found",
            "no such file",
            "the system cannot find the path",
            "does not exist",
        ),
    ),
)


class ConnectionFailure(OperationError):
    """Carry the failure classification and statuses only."""

    def __init__(
        self, state: ConnectionState, provider_status: int | None, control_status: int
    ) -> None:
        super().__init__(Issue.REMOTE_CONNECTION)
        self.state = state
        self.provider_status = provider_status
        self.control_status = control_status


def _backend_state(message: str, provider_status: int | None) -> ConnectionState:
    if provider_status is not None:
        return _PROVIDER_HTTP_STATES.get(provider_status, ConnectionState.FAILED)
    for state, markers in _FAILURE_MARKERS:
        if any(marker in message for marker in markers):
            return state
    # FTP reply codes are distinct from HTTP provider statuses.
    if re.search(r"(?:^|: )530(?:[ -]|$)", message):
        return ConnectionState.AUTHENTICATION
    return ConnectionState.FAILED


def connection_error(body: bytes | bytearray, control_status: int) -> ConnectionFailure:
    """Keep the loopback HTTP response separate from reported provider evidence."""
    message = rc_error_message(body).lower()
    if (
        not message
        or control_status in {400, 401, 403}
        or (control_status == 404 and message.startswith("couldn't find method"))
    ):
        return ConnectionFailure(ConnectionState.LOCAL_CONTROL, None, control_status)
    provider_status = reported_http_status(message)
    return ConnectionFailure(
        _backend_state(message, provider_status), provider_status, control_status
    )
