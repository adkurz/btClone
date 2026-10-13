"""Sanitize remote failures to typed outcomes; never expose provider error bodies."""

import json
from typing import Any, cast

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import ConnectionState


class ConnectionFailure(OperationError):
    def __init__(self, state: ConnectionState) -> None:
        super().__init__(Issue.REMOTE_CONNECTION)
        self.state = state


def connection_error(body: bytes) -> ConnectionFailure:
    try:
        raw = json.loads(body)
        error = (
            cast(dict[str, Any], raw).get("error", "") if isinstance(raw, dict) else ""
        )
        if not isinstance(error, str):
            error = ""
    except ValueError, TypeError:
        error = ""
    error = error.lower()
    if any(
        s in error
        for s in (
            "certificate",
            "host key",
            "knownhosts",
            "known_hosts",
            "tls handshake",
        )
    ):
        state = ConnectionState.TRUST
    elif any(
        s in error
        for s in (
            "401",
            "403",
            "530",
            "authentication",
            "authenticate",
            "unauthorized",
            "login incorrect",
            "permission denied",
        )
    ):
        state = ConnectionState.AUTHENTICATION
    elif any(s in error for s in ("not supported", "not implemented", "unsupported")):
        state = ConnectionState.UNSUPPORTED
    elif any(
        s in error
        for s in ("not found", "does not exist", "no such file", "404", "550")
    ):
        state = ConnectionState.PATH
    elif any(
        s in error
        for s in ("timeout", "timed out", "connection", "no such host", "network")
    ):
        state = ConnectionState.NETWORK
    else:
        state = ConnectionState.FAILED
    return ConnectionFailure(state)
