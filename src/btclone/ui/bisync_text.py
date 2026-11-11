"""Explain Bisync's access-test prerequisites without bypassing its safety check."""

from collections.abc import Callable

from btclone.domain.transfers import (
    TransferDiagnosticKind,
    TransferKind,
    TransferRun,
    TransferState,
)


def access_check_notice(_: Callable[[str], str]) -> str:
    """Persistent keyboard/screen-reader guidance beside the opt-in checkbox."""
    return _(
        "Access checks require existing test files on both sides, also during Initialize / resync. The default filename is RCLONE_TEST; the filename field overrides it. Place the files at matching relative paths in the intended source and destination before starting. Filters must leave them visible. Neither btClone nor rclone creates these files automatically."
    )


def access_check_failure(run: TransferRun, _: Callable[[str], str]) -> str:
    """Explain observed access failures, including previously recorded runs.

    The stored category grants no execution authority. A missing marker alone
    does not establish a broken configuration or an inaccessible backend.
    """
    if (
        run.profile.kind != TransferKind.BISYNC
        or run.state != TransferState.FAILED
        or not run.profile.bisync.check_access
        or not any(
            diagnostic.kind == TransferDiagnosticKind.BISYNC_ACCESS
            for diagnostic in run.diagnostics
        )
    ):
        return ""
    return _(
        "Bisync access check failed. rclone did not find matching visible test files named %(filename)s on both sides. Check that the source and destination are the intended, accessible directories. If the test files have not been set up, create them at matching relative paths on both sides (for example, directly in each sync directory). Check any include/exclude filters. File contents may be empty. Initialize / resync also requires these files and does not create them. After correcting the cause, run Initialize / resync again and review the new dry-run before starting. btClone keeps the access check enabled."
    ) % {"filename": run.profile.bisync.check_filename or "RCLONE_TEST"}
