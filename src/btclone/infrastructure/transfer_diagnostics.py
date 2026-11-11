"""Classify untrusted rclone errors without retaining any upstream text."""

import re
from collections.abc import Mapping
from dataclasses import replace
from http import HTTPStatus

from btclone.domain.transfers import (
    MAX_DIAGNOSTICS,
    TransferDiagnostic,
    TransferKind,
    TransferRun,
)
from btclone.domain.transfers import (
    TransferDiagnosticKind as Kind,
)

_PLAIN_ERROR = re.compile(
    r"^(?:\d{4}[-/]\d{2}[-/]\d{2}[T ][0-9:.Z+-]+\s+)?"
    r"(?:(?:ERROR|CRITICAL|FATAL)\s*:\s*|(?=Failed(?:\s|:)))",
    re.IGNORECASE,
)
_FAILURE_SUMMARY = re.compile(
    r"^Failed to ([a-z]+)(?:: | with [0-9]+ errors: last error was: )"
)
_FATAL_LEVELS = ("fatal", "critical", "alert", "emergency")
_SGR = re.compile(r"\x1b\[[0-9;]*m")
_HTTP_ERROR = re.compile(
    r"\bHTTP (?:status(?: code)?[: ]+|error[: ]+)?([45][0-9]{2})\b"
    r"|(?<![\w./-])("
    + "|".join(
        re.escape(f"{status.value} {status.phrase}")
        for status in HTTPStatus
        if 400 <= status <= 599
    )
    + r")\b",
    re.IGNORECASE,
)


def _classify(message: str, kind: TransferKind, summary: bool) -> TransferDiagnostic:
    """Only copy a three-digit status. Categories describe reported errors."""
    # Bisync emits terminal colors even in JSON logs written to a pipe.
    message = _SGR.sub("", message).strip()
    if kind == TransferKind.BISYNC:
        if message.startswith("Access test failed:") or message == (
            "Bisync critical error: check file check failed"
        ):
            return TransferDiagnostic(Kind.BISYNC_ACCESS)
        if message.startswith(
            ("Must run --resync", "Bisync aborted. Must run --resync")
        ):
            return TransferDiagnostic(Kind.BISYNC_RESYNC)
    if match := _HTTP_ERROR.search(message):
        return TransferDiagnostic(Kind.HTTP, int((match[1] or match[2])[:3]))
    if message.startswith("Failed to create file system"):
        return TransferDiagnostic(Kind.FILESYSTEM)
    if "permission denied" in message.lower() or "access is denied" in message.lower():
        return TransferDiagnostic(Kind.PERMISSION)
    return TransferDiagnostic(Kind.COMMAND_FAILED if summary else Kind.ERROR)


def _retain(
    run: TransferRun, message: str, *, summary: bool = False, priority: bool = False
) -> TransferRun:
    """Deduplicate categories and reserve room for the final failure."""
    diagnostic = _classify(message, run.profile.kind, summary)
    if diagnostic in run.diagnostics:
        return run
    if len(run.diagnostics) >= MAX_DIAGNOSTICS:
        return replace(
            run,
            diagnostics=run.diagnostics[:-1] + (diagnostic,)
            if priority
            else run.diagnostics,
            diagnostics_truncated=True,
        )
    return replace(run, diagnostics=run.diagnostics + (diagnostic,))


def retain_log(run: TransferRun, entry: Mapping[str, object]) -> TransferRun:
    """Recognize the active command's final NOTICE alongside error levels."""
    message = entry.get("msg")
    if not isinstance(message, str) or "stats" in entry:
        return run
    level = entry.get("level")
    summary = (
        "object" not in entry
        and (match := _FAILURE_SUMMARY.match(message)) is not None
        and match[1] == run.profile.kind
    )
    fatal = level in _FATAL_LEVELS
    if level == "error" or fatal or (level == "notice" and summary):
        return _retain(run, message, summary=summary, priority=summary or fatal)
    return run


def retain_unstructured(run: TransferRun, line: str) -> TransferRun:
    """Accept known startup error prefixes and discard the remaining pipe debris."""
    if match := _PLAIN_ERROR.match(line):
        return _retain(run, line[match.end() :].partition("\n")[0])
    return replace(run, diagnostics_truncated=True)
