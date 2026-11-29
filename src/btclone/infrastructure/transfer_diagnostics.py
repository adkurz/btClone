"""Keep durable error categories and session-only output separate."""

import re
from collections.abc import Mapping
from dataclasses import replace

from btclone.domain.transfers import (
    MAX_DIAGNOSTICS,
    TransferDiagnostic,
    TransferKind,
    TransferRun,
)
from btclone.domain.transfers import (
    TransferDiagnosticKind as Kind,
)
from btclone.infrastructure.rclone_diagnostics import (
    classify_rclone_failure,
    clean_log_message,
    plain_log_error,
)

_FAILURE_SUMMARY = re.compile(
    r"^Failed to ([a-z]+)(?:: | with [0-9]+ errors: last error was: )"
)
_FATAL_LEVELS = ("fatal", "critical", "alert", "emergency")
_CAUSE_KINDS = {kind.value: kind for kind in Kind}


class TransferErrorOutput:
    """Keep complete messages within the existing per-run diagnostic budget."""

    def __init__(self) -> None:
        self.messages: list[str] = []
        self.incomplete = False

    def add(self, message: str, *, priority: bool = False) -> None:
        if not message or message in self.messages:
            return
        if len(self.messages) < MAX_DIAGNOSTICS:
            self.messages.append(message)
        else:
            self.incomplete = True
            if priority:
                self.messages[-1] = message


def _classify(message: str, kind: TransferKind, summary: bool) -> TransferDiagnostic:
    """Only copy a three-digit status. Categories describe reported errors."""
    # Bisync emits terminal colors even in JSON logs written to a pipe.
    message = clean_log_message(message)
    if kind == TransferKind.BISYNC:
        if message.startswith("Access test failed:") or message == (
            "Bisync critical error: check file check failed"
        ):
            return TransferDiagnostic(Kind.BISYNC_ACCESS)
        if message.startswith(
            ("Must run --resync", "Bisync aborted. Must run --resync")
        ):
            return TransferDiagnostic(Kind.BISYNC_RESYNC)
    failure = classify_rclone_failure(message)
    if failure.provider_status is not None:
        return TransferDiagnostic(Kind.HTTP, failure.provider_status)
    if failure.cause is not None and (
        diagnostic_kind := _CAUSE_KINDS.get(failure.cause.value)
    ):
        return TransferDiagnostic(diagnostic_kind)
    if message.startswith("Failed to create file system"):
        return TransferDiagnostic(Kind.FILESYSTEM)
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


def retain_log(
    run: TransferRun,
    entry: Mapping[str, object],
    output: TransferErrorOutput | None = None,
) -> TransferRun:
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
        if output is not None:
            output.add(message, priority=summary or fatal)
        return _retain(run, message, summary=summary, priority=summary or fatal)
    return run


def retain_unstructured(
    run: TransferRun, line: str, output: TransferErrorOutput | None = None
) -> TransferRun:
    """Accept known startup error prefixes and discard the remaining pipe debris."""
    if (message := plain_log_error(line)) is not None:
        if output is not None:
            output.add(message)
        return _retain(run, message)
    if output is not None:
        output.incomplete = True
    return replace(run, diagnostics_truncated=True)
