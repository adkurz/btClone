"""Bounded, deliberately lossy display of untrusted rclone error messages.

Only message/object strings enter this boundary, never arbitrary JSON fields.
URLs, quoted values, credentials, opaque identifiers and response bodies are
removed before persistence. Do not add raw-output logging here. Redaction is
conservative: useful HTTP status/reason and operation text remain, while some
filenames and provider details may also be hidden. No config or keyring read is
needed, including for plaintext jobs.
"""

import re
import unicodedata
from dataclasses import replace

from btclone.domain.transfers import (
    MAX_DIAGNOSTIC_BYTES,
    MAX_DIAGNOSTIC_LENGTH,
    MAX_DIAGNOSTICS,
    TransferRun,
)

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
_PLAIN_ERROR = re.compile(
    r"^(?:\d{4}[-/]\d{2}[-/]\d{2}[T ][0-9:.Z+-]+\s+)?"
    r"(?:(?:ERROR|CRITICAL|FATAL)\s*:\s*|Failed(?:\s|:))",
    re.IGNORECASE,
)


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
    truncated = bool(rest) or len(result) > MAX_DIAGNOSTIC_LENGTH
    return result[:MAX_DIAGNOSTIC_LENGTH], truncated


def retain(run: TransferRun, message: str, obj: str = "") -> TransferRun:
    """Keep the first distinct errors and signal bounds without altering counters."""
    message, clipped = sanitize(message) if message else ("", False)
    obj, obj_clipped = sanitize(obj) if obj else ("", False)
    # Reserve room for the actual error even when a provider supplies a long
    # object path. Both this clipping and the final combined limit are visible.
    obj_clipped |= len(obj) > 256
    obj = obj[:256]
    combined = f"{obj}: {message}" if obj and message else message or obj
    if not combined:
        return run
    clipped |= obj_clipped or len(combined) > MAX_DIAGNOSTIC_LENGTH
    combined = combined[:MAX_DIAGNOSTIC_LENGTH]
    if combined in run.diagnostics:
        return replace(run, diagnostics_truncated=run.diagnostics_truncated or clipped)
    full = (
        len(run.diagnostics) >= MAX_DIAGNOSTICS
        or sum(len(item.encode("utf-8")) for item in (*run.diagnostics, combined))
        > MAX_DIAGNOSTIC_BYTES
    )
    return replace(
        run,
        diagnostics=run.diagnostics if full else (*run.diagnostics, combined),
        diagnostics_truncated=run.diagnostics_truncated or clipped or full,
    )


def retain_unstructured(run: TransferRun, message: str) -> TransferRun:
    """Accept known startup-error prefixes; never persist arbitrary pipe debris.

    Traceback continuation lines or malformed JSON can be bare secrets without
    any label to redact. Omit those rather than treating them as error messages.
    """
    if _PLAIN_ERROR.match(message):
        return retain(run, message)
    return replace(run, diagnostics_truncated=True)
