"""Extract diagnostic evidence at the rclone boundary."""

import json
import re
from http import HTTPStatus

_HTTP_ERROR = re.compile(
    r"(?<![\w./-])(?:HTTP(?:/[0-9.]+)?(?: (?:status(?: code)?|error))?"
    r"|status code)[ :]+([45][0-9]{2})\b"
    r"|(?<![\w./-])("
    + "|".join(
        re.escape(f"{status.value} {status.phrase}")
        for status in HTTPStatus
        if 400 <= status <= 599
    )
    + r")\b",
    re.IGNORECASE,
)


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
    status = None
    for match in _HTTP_ERROR.finditer(message):
        # WebDAV appends the actual status after the server's response text.
        status = int((match[1] or match[2])[:3])
    return status
