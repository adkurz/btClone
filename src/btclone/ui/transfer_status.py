"""Localized transfer states and job-specific differences from saved profiles."""

from collections.abc import Callable

from btclone.domain.transfers import (
    TransferKind,
    TransferProfile,
    TransferRun,
    TransferState,
)


def operation_text(kind: TransferKind, _: Callable[[str], str]) -> str:
    return {
        TransferKind.COPY: _("Copy"),
        TransferKind.MOVE: _("Move"),
        TransferKind.SYNC: _("One-way sync"),
        TransferKind.BISYNC: _("Bisync"),
    }[kind]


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


def settings_differ(run: TransferRun, saved_profile: TransferProfile | None) -> bool:
    """Compare a real profile run with its current settings, ignoring renames."""
    return (
        saved_profile is not None
        and not run.preview
        and not run.temporary
        and run.profile.profile_id == saved_profile.profile_id
        and run.profile != saved_profile
        and not run.profile.same_transfer_as(saved_profile)
    )


def run_state_text(
    run: TransferRun,
    _: Callable[[str], str],
    *,
    saved_profile: TransferProfile | None = None,
) -> str:
    """Identify job-specific overrides where the operation column shows the profile."""
    if run.preview:
        if run.state == TransferState.FAILED:
            return _("Preview failed")
        if run.state == TransferState.CANCELLED:
            return _("Preview cancelled")
        if run.state == TransferState.INTERRUPTED:
            return _("New preview required")
    state = state_text(run.state, _)
    if saved_profile is None or not settings_differ(run, saved_profile):
        return state
    if run.profile.kind != saved_profile.kind:
        return _("%(state)s – %(operation)s (this job only)") % {
            "state": state,
            "operation": operation_text(run.profile.kind, _),
        }
    if run.state == TransferState.RUNNING:
        return _("Running with different settings")
    return _("%(state)s – different settings (this job only)") % {"state": state}
