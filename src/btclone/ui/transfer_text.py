"""Readable transfer reviews and history details; identities stay in the models."""

from collections.abc import Callable
from datetime import datetime
from http import HTTPStatus

from babel.dates import format_datetime

from btclone.domain.models import Issue, SizeUnit
from btclone.domain.transfers import (
    TransferDiagnostic,
    TransferFailureStage,
    TransferKind,
    TransferProfile,
    TransferRun,
    TransferState,
)
from btclone.domain.transfers import (
    TransferDiagnosticKind as DiagnosticKind,
)
from btclone.ui.bisync_text import access_check_failure
from btclone.ui.messages import issue_text
from btclone.ui.rclone_diagnostics import cause_guidance, cause_text, diagnostic_fields
from btclone.ui.transfer_metrics import byte_size, megabytes


def state_text(state: TransferState, _: Callable[[str], str]) -> str:
    return {
        TransferState.PREVIEWING: _("Preparing preview"),
        TransferState.REVIEW: _("Ready to transfer"),
        TransferState.RUNNING: _("Running"),
        TransferState.CANCELLING: _("Cancelling"),
        TransferState.SUCCEEDED: _("Completed"),
        TransferState.FAILED: _("Failed / partial results possible"),
        TransferState.CANCELLED: _("Cancelled / partial results possible"),
        TransferState.INTERRUPTED: _("Interrupted / review required"),
    }[state]


def run_state_text(run: TransferRun, _: Callable[[str], str]) -> str:
    """Distinguish read-only preview outcomes from potentially partial transfers."""
    if run.preview:
        if run.state == TransferState.FAILED:
            return _("Preview failed")
        if run.state == TransferState.CANCELLED:
            return _("Preview cancelled")
        if run.state == TransferState.INTERRUPTED:
            return _("New preview required")
    return state_text(run.state, _)


def run_name(run: TransferRun, _: Callable[[str], str]) -> str:
    """Translate the automatic name of a temporary run in the current language."""
    return _("Temporary transfer") if run.temporary else run.profile.name


def run_status_text(run: TransferRun, _: Callable[[str], str]) -> str:
    result = run_state_text(run, _)
    if run.issue != Issue.NONE:
        result += "\n" + _run_issue_text(run, _)
    if run.state == TransferState.FAILED or run.diagnostics:
        result += "\n" + (
            _("Open Run details in Transfer history to review the recorded messages.")
            if run.temporary and run.preview
            else _(
                "Open Run details in the temporary transfer area to review the recorded messages."
            )
            if run.temporary
            else _(
                "Open Transfer details from the profile's context menu to review the recorded error messages."
            )
        )
    return result


def _run_issue_text(run: TransferRun, _: Callable[[str], str]) -> str:
    """A preview failure cannot imply that the authorized transfer has started."""
    if run.preview and run.issue == Issue.TRANSFER_FAILED:
        return _(
            "The preview failed. Review the diagnostic details and create a new preview after correcting the problem."
        )
    return issue_text(run.issue, _)


def operation_text(kind: TransferKind, _: Callable[[str], str]) -> str:
    return {
        TransferKind.COPY: _("Copy"),
        TransferKind.MOVE: _("Move"),
        TransferKind.SYNC: _("One-way sync"),
        TransferKind.BISYNC: _("Bisync"),
    }[kind]


def deletion_limit(value: int | None, _: Callable[[str], str]) -> str:
    if value is None:
        return _("rclone default")
    if value == -1:
        return _("Unlimited")
    if value == 0:
        return _("Blocked (0)")
    return str(value)


def settings_text(
    p: TransferProfile, _: Callable[[str], str], language: str = "en"
) -> str:
    """Show saved settings with explicit empty/default semantics, without IDs."""

    def limit(value: int | None) -> str:
        return str(value) if value is not None else _("rclone default")

    bandwidth = (
        _("rclone default")
        if p.bandwidth is None
        else _("Unlimited")
        if p.bandwidth == 0
        else _("%(rate)s MB/s") % {"rate": megabytes(p.bandwidth, language)}
    )
    backup = _("Disabled")
    if p.backup:
        backup = p.backup.path
        if p.backup.remote_id:
            backup = _("On the destination remote: %(path)s") % {"path": backup or "/"}
    result = _(
        "Included files: %(includes)s\nExcluded files: %(excludes)s\nBandwidth: %(bandwidth)s\nParallel transfers: %(transfers)s; checks: %(checkers)s\nCompare checksums: %(checksum)s\nVersion backups: %(backup)s"
    ) % {
        "includes": "\n".join(p.includes) or _("All files"),
        "excludes": "\n".join(p.excludes) or _("No exclusions"),
        "bandwidth": bandwidth,
        "transfers": limit(p.transfers),
        "checkers": limit(p.checkers),
        "checksum": _("Yes") if p.checksum else _("No"),
        "backup": backup,
    }
    if p.kind == TransferKind.BISYNC:
        result += "\n\n" + _(
            "Bisync overrides: %(options)s\nPath1 version backups: %(backup)s"
        ) % {
            "options": " ".join(p.bisync.arguments()) or _("rclone default"),
            "backup": p.source_backup.path if p.source_backup else _("Disabled"),
        }
    return result


def profile_deletion_limit(p: TransferProfile, _: Callable[[str], str]) -> str:
    if p.kind == TransferKind.BISYNC:
        return _("Bisync deletion limit on either side: %(limit)s") % {
            "limit": _("rclone default")
            if p.bisync.max_delete is None
            else str(p.bisync.max_delete) + "%"
        }
    return _("Sync deletion limit: %(limit)s") % {
        "limit": deletion_limit(p.max_delete, _)
    }


def profile_text(
    p: TransferProfile, _: Callable[[str], str], language: str = "en"
) -> str:
    # An unrun profile has no resolved remote names or configuration path yet.
    return (
        _(
            "Profile: %(name)s\nOperation: %(operation)s\nSource directory: %(source)s\nDestination directory: %(destination)s"
        )
        % {
            "name": p.name,
            "operation": operation_text(p.kind, _),
            "source": p.source.path or "/",
            "destination": p.destination.path or "/",
        }
        + "\n"
        + profile_deletion_limit(p, _)
        + "\n\n"
        + settings_text(p, _, language)
    )


def detail_text(
    run: TransferRun,
    _: Callable[[str], str],
    language: str = "en",
    size_unit: SizeUnit = SizeUnit.AUTOMATIC,
    *,
    show_exit_code: bool = True,
) -> str:
    """Keep history diagnostics while allowing review to omit process exit codes."""
    unknown = _("Unknown")
    m, p = run.metrics, run.profile

    def value(v: int | float | None) -> str:
        return str(v) if v is not None else unknown

    def amount(v: int | float | None) -> str:
        return byte_size(v, language, size_unit) if v is not None else unknown

    sections = [
        (
            _("%(profile)s · %(operation)s\nState: %(state)s")
            if run.temporary
            else _("Profile: %(profile)s · %(operation)s\nState: %(state)s")
        )
        % {
            "profile": run_name(run, _),
            "operation": operation_text(p.kind, _),
            "state": run_state_text(run, _),
        }
    ]
    if run.preview and p.kind == TransferKind.BISYNC:
        sections.append(
            _(
                "Bisync can copy, overwrite, rename and delete on both sides. Source is Path1; destination is Path2. Review the rclone dry-run report. Directional file counts are unavailable. Dry-runs can show apparent deletions because skipped copies did not take place."
            )
        )
    if run.bisync_resync:
        sections.append(
            _(
                "One-time resync: %(mode)s. This rebuilds the baseline, can restore deleted files and is never repeated by schedules."
            )
            % {
                "mode": _("rclone default")
                if run.bisync_resync == "default"
                else run.bisync_resync
            }
        )
    if run.preview:
        sections.append(_("Preview only — no files have been changed."))
        deletions = _("Reported deletions (preview): %(deletes)s") % {
            "deletes": value(m.deletes)
        }
    else:
        deletions = _("Actual deletions: %(deletes)s") % {"deletes": value(m.deletes)}
    if run.additions_only:
        sections.append(
            _(
                "Scheduled copy skips observed existing files. Exclusive destination access is required; files created by concurrent writers can still be overwritten."
            )
        )
    if run.preview and p.kind != TransferKind.BISYNC:
        sections.append(
            _(
                "Expected changes\nNew files: %(added)s\nPossible overwrites: %(changed)s\nFiles only at destination: %(removed)s; expected deletions: %(deletes)s\nFiles to remove from source: %(source)s\nComparison errors: %(errors)s"
            )
            % {
                "added": run.added,
                "changed": run.changed,
                "removed": run.removed,
                "deletes": run.removed if p.kind == TransferKind.SYNC else 0,
                "source": run.source_removals,
                "errors": run.report_errors,
            }
            + "\n"
            + deletions
        )
    sections.append(profile_deletion_limit(p, _))
    if run.preview and p.kind == TransferKind.BISYNC:
        sections.append(deletions)
    if run.issue != Issue.NONE:
        sections.append(_run_issue_text(run, _))
    if guidance := access_check_failure(run, _):
        sections.append(guidance)
    sections.append(
        _("Source: %(source)s\nDestination: %(destination)s")
        % {
            "source": run.source or p.source.path or "/",
            "destination": run.destination or p.destination.path or "/",
        }
    )
    if run.preview:
        sections.append(
            _(
                "To transfer: %(total)s\nFiles to transfer: %(files)s\nCompared files: %(checks)s; errors: %(errors)s"
            )
            % {
                "total": amount(m.total),
                "files": value(m.transfers)
                if p.kind == TransferKind.BISYNC
                else run.added + run.changed,
                "checks": value(m.checks),
                "errors": value(m.errors),
            }
        )
    else:
        sections.append(
            _(
                "Transferred: %(bytes)s of %(total)s\nSpeed: %(speed)s; remaining time: %(eta)s seconds\nCompleted files: %(files)s; checks: %(checks)s; errors: %(errors)s"
            )
            % {
                "bytes": amount(m.bytes),
                "total": amount(m.total),
                "speed": _("%(size)s/s") % {"size": amount(m.speed)}
                if m.speed is not None
                else unknown,
                "eta": value(m.eta),
                "files": value(m.transfers),
                "checks": value(m.checks),
                "errors": value(m.errors),
            }
            + "\n"
            + deletions
        )
    sections.append(settings_text(p, _, language))
    sections.extend(_completion_sections(run, _, language, show_exit_code))
    return "\n\n".join(sections)


def diagnostic_text(diagnostic: TransferDiagnostic, _: Callable[[str], str]) -> str:
    """Render only application-owned text and the reported status code."""
    if (
        diagnostic.kind == DiagnosticKind.HTTP
        and diagnostic.status != HTTPStatus.INTERNAL_SERVER_ERROR
    ):
        status = _("Reported HTTP status: %(status)s") % {"status": diagnostic.status}
        return (
            f"{cause_text(diagnostic.cause, _)} {status}"
            if diagnostic.cause
            else status
        )
    if diagnostic.cause is not None:
        return cause_text(diagnostic.cause, _)
    return {
        DiagnosticKind.ERROR: _("rclone reported an error."),
        DiagnosticKind.COMMAND_FAILED: _("rclone reported that the command failed."),
        DiagnosticKind.FILESYSTEM: _("rclone could not open a transfer endpoint."),
        DiagnosticKind.BISYNC_ACCESS: _(
            "rclone reported a Bisync access check failure."
        ),
        DiagnosticKind.BISYNC_RESYNC: _("rclone requires a Bisync resync."),
    }[diagnostic.kind]


def transfer_diagnostic_fields(run: TransferRun, _: Callable[[str], str]) -> str:
    """Copy measured run facts and typed errors without paths or profile names."""
    if run.failure_stage == TransferFailureStage.PREPARE:
        step = _("Prepare the transfer")
    elif run.failure_stage == TransferFailureStage.START:
        step = _("Start rclone")
    elif run.preview and run.exit_code == 0 and run.state == TransferState.FAILED:
        step = _("Validate the preview result")
    else:
        step = _("Run the preview") if run.preview else _("Run the transfer")
    lines = diagnostic_fields(
        operation_text(run.profile.kind, _),
        step,
        run.issue.value,
        _,
        version=run.rclone_version,
    )
    if run.exit_code is not None:
        lines.append(_("Exit code: %(exit)s") % {"exit": run.exit_code})
    for diagnostic in run.diagnostics:
        lines.append(diagnostic_text(diagnostic, _))
    if run.diagnostics_truncated:
        lines.append(_("Some diagnostic details are unavailable."))
    return "\n".join(lines)


def _completion_sections(
    run: TransferRun,
    _: Callable[[str], str],
    language: str,
    show_exit_code: bool,
) -> list[str]:
    """Keep timestamps and retained diagnostics identical in history and review."""
    unknown = _("Unknown")
    sections: list[str] = []

    def timestamp(stamp: str) -> str:
        return (
            format_datetime(
                datetime.fromisoformat(stamp).astimezone(),
                format="medium",
                locale=language,
            )
            if stamp
            else unknown
        )

    timing = _(
        "Started: %(start)s\nFinished: %(end)s\nConfiguration file: %(path)s"
    ) % {
        "start": timestamp(run.started_at),
        "end": timestamp(run.finished_at),
        "path": run.config_path or unknown,
    }
    if show_exit_code:
        timing += "\n" + _("Exit code: %(exit)s") % {
            "exit": str(run.exit_code) if run.exit_code is not None else unknown
        }
    sections.append(timing)
    if run.diagnostics:
        sections.append(
            _("rclone error details")
            + "\n"
            + "\n".join(
                diagnostic_text(diagnostic, _) for diagnostic in run.diagnostics
            )
        )
        if run.state == TransferState.FAILED:
            hints = dict.fromkeys(
                cause_guidance(diagnostic.cause, _)
                for diagnostic in run.diagnostics
                if diagnostic.cause is not None
            )
            sections.extend(hints)
    elif run.state == TransferState.FAILED:
        sections.append(
            _(
                "rclone completed successfully. btClone could not validate the result. Review the message above."
            )
            if run.exit_code == 0
            else _("No detailed rclone error was recorded for this run.")
        )
    if run.diagnostics_truncated:
        sections.append(_("Some diagnostic details are unavailable."))
    return sections


def review_text(
    run: TransferRun,
    _: Callable[[str], str],
    language: str = "en",
    size_unit: SizeUnit = SizeUnit.AUTOMATIC,
) -> str:
    if run.profile.kind == TransferKind.BISYNC:
        return (
            detail_text(run, _, language, size_unit, show_exit_code=False)
            + "\n\n"
            + _(
                "Start this Bisync operation? Changes and deletions propagate in both directions. Rclone's conflict and deletion rules apply unless overridden in this profile. Stop other writers. Cancellation cannot undo completed changes. Missing listings or errors never trigger an automatic resync."
            )
        )
    return (
        detail_text(run, _, language, size_unit, show_exit_code=False)
        + "\n\n"
        + _(
            "Start this operation? Existing destination files may be overwritten. Move removes transferred source files; sync deletes destination-only files up to the configured limit. A preview is an estimate: files may change before starting. Stop other writers. Cancelling cannot undo completed changes. Failed transfers are not retried automatically."
        )
    )
