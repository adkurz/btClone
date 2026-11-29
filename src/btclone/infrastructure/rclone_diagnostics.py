"""Extract diagnostic evidence at the rclone boundary."""

import json
import re
from http import HTTPStatus

from btclone.domain.rclone_diagnostics import RcloneCause as Cause
from btclone.domain.rclone_diagnostics import RcloneFailure, http_cause

LOG_LINE_LIMIT = 65536

_HTTP_ERROR = re.compile(
    r"(?<![\w./-])(?:HTTP(?:/[0-9.]+)?(?: (?:status(?: code)?|error))?"
    r"|status ?code)[ :]+([45][0-9]{2})\b"
    r"|(?<![\w./-])("
    + "|".join(
        re.escape(f"{status.value} {status.phrase}")
        for status in HTTPStatus
        if 400 <= status <= 599
    )
    + r")\b",
    re.IGNORECASE,
)

# WebDAV appends the HTTP status line to its error text, including custom reason
# phrases supplied by the server. Match that position before scanning the body.
_HTTP_STATUS_LINE = re.compile(r"([45][0-9]{2})(?: [^\r\n]*)?")


_LOG_ERROR = re.compile(
    r"^(?:\d{4}[-/]\d{2}[-/]\d{2}[T ][0-9:.Z+-]+\s+)?"
    r"(?:(?:ERROR|CRITICAL|FATAL)\s*:\s*|(?=Failed(?:\s|:)))",
    re.IGNORECASE,
)
_SGR = re.compile(r"\x1b\[[0-9;]*m")
_CAUSES = (
    (Cause.WINFSP, ("cannot find winfsp",)),
    (
        Cause.PORT_IN_USE,
        ("address already in use", "only one usage of each socket address"),
    ),
    (Cause.AUTHORIZATION_DENIED, ("access_denied", "authorization denied")),
    (
        Cause.TOKEN_EXCHANGE,
        (
            "invalid_grant",
            "cannot fetch token",
            "failed to get token",
            "failed to configure token",
        ),
    ),
    (Cause.SSH_HOST_KEY, ("host key", "knownhosts", "known_hosts")),
    (
        Cause.TLS,
        (
            "x509:",
            "certificate invalid",
            "certificate verify",
            "certificate verification",
            "tls handshake",
        ),
    ),
    (Cause.DNS, ("no such host", "name resolution", "server misbehaving")),
    (
        Cause.TIMEOUT,
        ("timed out", "i/o timeout", "deadline exceeded", "connection timeout"),
    ),
    (
        Cause.CONNECTION,
        (
            "connection refused",
            "connection reset",
            "network is unreachable",
            "actively refused",
        ),
    ),
    (Cause.RATE_LIMIT, ("rate limit exceeded",)),
    (
        Cause.AUTHENTICATION,
        (
            "invalid_client",
            "authentication failed",
            "authentication refused",
            "authentication required",
            "unable to authenticate",
            "too many authentication failures",
            "no supported authentication methods available",
            "login incorrect",
            "login failed",
            "login refused",
            "invalid credentials",
            "permission denied (publickey",
            "permission denied (password",
            "permission denied (keyboard-interactive",
        ),
    ),
    (Cause.PERMISSION, ("permission denied", "access is denied", "forbidden")),
    (Cause.SPACE, ("no space left on device", "there is not enough space on the disk")),
    (Cause.UNSUPPORTED, ("not supported", "not implemented", "unsupported")),
    (
        Cause.PATH,
        (
            "directory not found",
            "object not found",
            "no such file",
            "the system cannot find the path",
            "does not exist",
        ),
    ),
    (
        Cause.INVALID_OPTION,
        (
            "couldn't find backend",
            "invalid option",
            "invalid remote name",
            "unknown provider",
            "required option",
            "invalid character in",
            "unknown flag:",
        ),
    ),
)


def plain_log_error(line: str) -> str | None:
    """Recognize complete default rclone error records, including startup errors."""
    if match := _LOG_ERROR.match(line):
        return line[match.end() :].partition("\n")[0]
    return None


def clean_log_message(message: str) -> str:
    return _SGR.sub("", message).strip()


def local_control_failure(message: str, status: int) -> bool:
    return (
        not message.strip()
        or status in {400, 401, 403}
        or (status == 404 and message.lower().startswith("couldn't find method"))
    )


def classify_rclone_failure(message: str) -> RcloneFailure:
    """Identify known protocol and process errors with fixed, typed evidence."""
    text = clean_log_message(message).lower()
    status = reported_http_status(text)
    cause = http_cause(status)
    if cause is not None:
        return RcloneFailure(cause, status)
    for cause, markers in _CAUSES:
        if any(marker in text for marker in markers):
            return RcloneFailure(cause, status)
    # An FTP reply code is not an HTTP status.
    if status is None and re.search(r"(?:^|: )530(?:[ -]|$)", text):
        return RcloneFailure(Cause.AUTHENTICATION)
    return RcloneFailure(provider_status=status)


def rc_error_message(body: bytes | bytearray) -> str:
    """Read only the error field from a bounded response that may echo inputs."""
    try:
        result = json.loads(body)
    except ValueError, RecursionError:
        return ""
    message = result.get("error") if isinstance(result, dict) else None
    return message if isinstance(message, str) else ""


def reported_http_status(message: str) -> int | None:
    """Recognize protocol status forms rather than bare numbers in free text."""
    prefix, _, tail = message.rpartition(": ")
    if (match := _HTTP_STATUS_LINE.fullmatch(tail)) and (
        prefix.endswith("couldn't list files") or "couldn't list files: " in prefix
    ):
        return int(match[1])
    status = None
    for match in _HTTP_ERROR.finditer(message):
        # WebDAV appends the actual status after the server's response text.
        status = int((match[1] or match[2])[:3])
    return status
