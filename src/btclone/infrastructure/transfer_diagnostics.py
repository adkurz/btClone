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
from collections.abc import Mapping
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
_FAILURE_SUMMARY = re.compile(
    r"^Failed to ([a-z]+)(?:: | with [0-9]+ errors: last error was: )"
)
_FATAL_LEVELS = ("fatal", "critical", "alert", "emergency")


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


class TransferDiagnostics:
    """Collect sanitized errors for one child under its run lock."""

    def __init__(self) -> None:
        # Group by message before adding the example object's display text.
        self._messages: dict[str, str] = {}

    def retain_log(self, run: TransferRun, entry: Mapping[str, object]) -> TransferRun:
        """Include rclone's command failure summary, which uses NOTICE."""
        message = entry.get("msg")
        if not isinstance(message, str):
            return run
        level = entry.get("level")
        summary = (
            "object" not in entry
            and "stats" not in entry
            and (match := _FAILURE_SUMMARY.match(message)) is not None
            and match[1] == run.profile.kind
        )
        if (
            level == "error"
            or level in _FATAL_LEVELS
            or (level == "notice" and summary)
        ):
            obj = entry.get("object")
            return self.retain(
                run,
                message,
                obj if isinstance(obj, str) else "",
                priority=summary or level in _FATAL_LEVELS,
            )
        return run

    def retain(
        self, run: TransferRun, message: str, obj: str = "", *, priority: bool = False
    ) -> TransferRun:
        """Keep distinct errors and make room for a final or fatal message."""
        message, clipped = sanitize(message)
        obj, obj_clipped = sanitize(obj)
        # Reserve room for the actual error when the object path is long.
        obj_clipped |= len(obj) > 256
        obj = obj[:256]
        combined = f"{obj}: {message}" if obj and message else message or obj
        if not combined:
            return run
        clipped |= obj_clipped or len(combined) > MAX_DIAGNOSTIC_LENGTH
        combined = combined[:MAX_DIAGNOSTIC_LENGTH]
        key = message or combined
        previous = self._messages.get(key)
        truncated = run.diagnostics_truncated or clipped
        if combined in self._messages.values():
            return replace(run, diagnostics_truncated=truncated)
        if previous is not None and not priority:
            return replace(run, diagnostics_truncated=True)

        messages = self._messages.copy()
        if previous is not None:
            del messages[key]
            truncated = True
        size = len(combined.encode("utf-8")) + sum(
            len(item.encode("utf-8")) for item in messages.values()
        )
        while len(messages) >= MAX_DIAGNOSTICS or size > MAX_DIAGNOSTIC_BYTES:
            if not priority:
                return replace(run, diagnostics_truncated=True)
            # Drop the newest example first so early causes remain available.
            _, removed = messages.popitem()
            size -= len(removed.encode("utf-8"))
            truncated = True
        messages[key] = combined
        self._messages = messages
        return replace(
            run,
            diagnostics=tuple(messages.values()),
            diagnostics_truncated=truncated,
        )

    def retain_unstructured(self, run: TransferRun, message: str) -> TransferRun:
        """Accept known startup-error prefixes and omit arbitrary pipe debris.

        Traceback continuations and malformed JSON may contain unlabeled secrets.
        """
        if _PLAIN_ERROR.match(message):
            return self.retain(run, message)
        return replace(run, diagnostics_truncated=True)
