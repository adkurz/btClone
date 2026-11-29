"""Classify the directory probe without exposing rclone's response text."""

from btclone.domain.models import Issue, OperationError
from btclone.domain.rclone_diagnostics import RcloneCause as Cause
from btclone.domain.remotes import ConnectionState
from btclone.infrastructure.rclone_diagnostics import (
    classify_rclone_failure,
    local_control_failure,
    rc_error_message,
)

_CONNECTION_STATES = {
    Cause.AUTHENTICATION: ConnectionState.AUTHENTICATION,
    Cause.PERMISSION: ConnectionState.PERMISSION,
    Cause.SSH_HOST_KEY: ConnectionState.TRUST,
    Cause.TLS: ConnectionState.TLS,
    Cause.DNS: ConnectionState.DNS,
    Cause.TIMEOUT: ConnectionState.TIMEOUT,
    Cause.CONNECTION: ConnectionState.NETWORK,
    Cause.UNSUPPORTED: ConnectionState.UNSUPPORTED,
    Cause.PATH: ConnectionState.PATH,
    Cause.RATE_LIMIT: ConnectionState.RATE_LIMIT,
    Cause.SERVICE_UNAVAILABLE: ConnectionState.SERVICE_UNAVAILABLE,
}


class ConnectionFailure(OperationError):
    """Carry the failure classification and statuses only."""

    def __init__(
        self,
        state: ConnectionState,
        provider_status: int | None,
        control_status: int,
        cause: Cause | None = None,
    ) -> None:
        super().__init__(Issue.REMOTE_CONNECTION)
        self.state = state
        self.provider_status = provider_status
        self.control_status = control_status
        self.cause = cause


def connection_error(body: bytes | bytearray, control_status: int) -> ConnectionFailure:
    """Keep the loopback HTTP response separate from reported provider evidence."""
    message = rc_error_message(body)
    if local_control_failure(message, control_status):
        return ConnectionFailure(ConnectionState.LOCAL_CONTROL, None, control_status)
    failure = classify_rclone_failure(message)
    state = ConnectionState.FAILED
    if failure.cause is not None:
        state = _CONNECTION_STATES.get(failure.cause, state)
    return ConnectionFailure(
        state, failure.provider_status, control_status, failure.cause
    )
