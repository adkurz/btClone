"""Best-effort text filtering for the session-only Bisync preview report."""

import re
import unicodedata

_MAX_LINE_TEXT = 1024
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s<>\"']*", re.IGNORECASE)
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_QUOTED = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'")
_AUTH = re.compile(
    r"\b(?:authorization|proxy-authorization|cookie|set-cookie|bearer|basic)\b.*",
    re.IGNORECASE,
)
_SECRET = re.compile(
    r"\b(?:[\w.-]*(?:password|passwd|secret|token|credential|key|signature|session)[\w.-]*|pass|user(?:name)?|login)"
    r"\s*(?:[:=]\s*|\s+).*",
    re.IGNORECASE,
)
_ASSIGNMENT = re.compile(r"\b[\w.-]+=.*")
_OPAQUE = re.compile(r"[\w%+~/=-]{24,}")
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+")
_BODY = re.compile(r"[<{]|\b(?:response\s+body|request\s+body)\s*:", re.IGNORECASE)


def sanitize(message: str) -> tuple[str, bool]:
    """Redact before clipping so a truncated credential cannot escape detection."""
    # Rclone messages can contain multiline provider bodies or tracebacks. Only
    # retain the first line; the rest is not a safe standalone diagnostic.
    first, *rest = message.splitlines() or [""]
    # Hidden characters must not split a sensitive key or URL and evade
    # redaction before being removed for display.
    first = "".join(
        c for c in _ANSI.sub("", first) if not unicodedata.category(c).startswith("C")
    )
    result = _URL.sub("[redacted URL]", first)
    if match := _BODY.search(result):
        result = result[: match.start()] + "[redacted response]"
    result = _AUTH.sub("[redacted authentication]", result)
    result = _SECRET.sub("[redacted credential]", result)
    result = _QUOTED.sub("[redacted value]", result)
    result = _ASSIGNMENT.sub("[redacted value]", result)
    result = _EMAIL.sub("[redacted address]", result)
    result = _OPAQUE.sub("[redacted identifier]", result)
    result = " ".join(result.split())
    truncated = bool(rest) or len(result) > _MAX_LINE_TEXT
    return result[:_MAX_LINE_TEXT], truncated
