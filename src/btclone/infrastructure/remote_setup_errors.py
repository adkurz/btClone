"""Recognize setup failures without passing arbitrary provider text to the UI."""

import json

from btclone.domain.remotes import RemoteSetupError, SetupFailureReason

_CAUSES = (
    (
        SetupFailureReason.PORT_IN_USE,
        ("address already in use", "only one usage of each socket address"),
    ),
    (
        SetupFailureReason.AUTHORIZATION_DENIED,
        ("access_denied", "authorization denied"),
    ),
    (SetupFailureReason.SSH_HOST_KEY, ("host key", "knownhosts", "known_hosts")),
    (SetupFailureReason.TLS, ("x509:", "certificate verify", "tls handshake")),
    (SetupFailureReason.DNS, ("no such host", "name resolution", "server misbehaving")),
    (SetupFailureReason.TIMEOUT, ("timed out", "timeout", "deadline exceeded")),
    (
        SetupFailureReason.CONNECTION,
        (
            "connection refused",
            "connection reset",
            "network is unreachable",
            "actively refused",
        ),
    ),
    (
        SetupFailureReason.RATE_LIMIT,
        ("429 too many requests", "rate limit exceeded", "error 429:"),
    ),
    (
        SetupFailureReason.SERVICE_UNAVAILABLE,
        ("502 bad gateway", "503 service unavailable", "504 gateway timeout"),
    ),
    (
        SetupFailureReason.AUTHENTICATION,
        (
            "invalid_client",
            "401 unauthorized",
            "authentication failed",
            "unable to authenticate",
            "invalid credentials",
        ),
    ),
    (
        SetupFailureReason.PERMISSION,
        ("403 forbidden", "permission denied", "access is denied"),
    ),
    (
        SetupFailureReason.TOKEN_EXCHANGE,
        (
            "invalid_grant",
            "cannot fetch token",
            "failed to get token",
            "failed to configure token",
        ),
    ),
    (
        SetupFailureReason.PATH,
        (
            "no such file or directory",
            "404 not found",
            "the system cannot find the path",
        ),
    ),
    (
        SetupFailureReason.INVALID_OPTION,
        (
            "couldn't find backend",
            "invalid option",
            "invalid remote name",
            "unknown provider",
            "required option",
            "invalid character in",
        ),
    ),
)


def setup_error(message: object) -> RemoteSetupError:
    """Return a safe classification of the actual reason, when recognized."""
    if isinstance(message, str):
        text = message.lower()
        for reason, markers in _CAUSES:
            if any(marker in text for marker in markers):
                return RemoteSetupError(reason)
    return RemoteSetupError(None)


def setup_response_error(body: bytearray) -> RemoteSetupError:
    """Extract the error field only. RC can echo request inputs elsewhere."""
    try:
        result = json.loads(body)
    except ValueError, RecursionError:
        return setup_error(None)
    return setup_error(result.get("error") if isinstance(result, dict) else None)
