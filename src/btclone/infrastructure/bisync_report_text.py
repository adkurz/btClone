"""Best-effort text filtering for the session-only Bisync preview report."""

import re
import unicodedata

_MAX_LINE_TEXT = 1024
# Scan each scheme candidate once. Keep punctuation before the first valid
# scheme start, and do not retry at interior word boundaries on failure.
_URL = re.compile(
    r"(?<![a-z0-9+.-])(?>([a-z0-9+.-]*?)\b[a-z])[a-z0-9+.-]*+://[^\s<>\"']*",
    re.IGNORECASE,
)
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_QUOTE = re.compile(r"[\"']")
_QUOTED = {
    '"': re.compile(r'"(?:\\.|[^"\\])*+"'),
    "'": re.compile(r"'(?:\\.|[^'\\])*+'"),
}
_AUTH = re.compile(
    r"\b(?:authorization|proxy-authorization|cookie|set-cookie|bearer|basic)\b.*",
    re.IGNORECASE,
)
# Search the field for a sensitive word separately from testing its separator.
# A missing separator cannot restart the keyword search inside the same field.
_SECRET = re.compile(
    r"(?<![\w.-])([.-]*+)"
    r"(?=[\w.-]*(?:password|passwd|secret|token|credential|key|signature|session))"
    r"\w[\w.-]*+(?=[:=\s]).*"
    r"|\b(?:pass|user(?:name)?|login)(?=[:=\s]).*",
    re.IGNORECASE,
)
_ASSIGNMENT = re.compile(r"(?<![\w.-])([.-]*+)\w[\w.-]*+=.*")
_OPAQUE = re.compile(r"[\w%+~/=-]{24,}")
_EMAIL = re.compile(r"(?<![^\s@])[^\s@]++@[^\s@]++")
_BODY = re.compile(r"[<{]|\b(?:response\s+body|request\s+body)\s*:", re.IGNORECASE)


def _redact_quotes(text: str) -> str:
    """Replace complete quoted values without retrying a failed suffix scan."""
    parts: list[str] = []
    unmatched: set[str] = set()
    end = 0
    for opening in _QUOTE.finditer(text):
        quote = opening[0]
        if opening.start() < end or quote in unmatched:
            continue
        if quoted := _QUOTED[quote].match(text, opening.start()):
            parts.extend((text[end : opening.start()], "[redacted value]"))
            end = quoted.end()
        else:
            # Every remaining quote of this kind is escaped. Starting at one
            # of them cannot find a closing quote either, so skip those retries.
            unmatched.add(quote)
    parts.append(text[end:])
    return "".join(parts)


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
    result = _URL.sub(r"\1[redacted URL]", first)
    if match := _BODY.search(result):
        result = result[: match.start()] + "[redacted response]"
    result = _AUTH.sub("[redacted authentication]", result)
    result = _SECRET.sub(r"\1[redacted credential]", result)
    result = _redact_quotes(result)
    result = _ASSIGNMENT.sub(r"\1[redacted value]", result)
    result = _EMAIL.sub("[redacted address]", result)
    result = _OPAQUE.sub("[redacted identifier]", result)
    result = " ".join(result.split())
    truncated = bool(rest) or len(result) > _MAX_LINE_TEXT
    return result[:_MAX_LINE_TEXT], truncated
