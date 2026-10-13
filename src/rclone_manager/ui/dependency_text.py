"""Localized summaries and selectable evidence for external installations."""

from collections.abc import Callable

from rclone_manager.domain.models import Assessment, Issue, State
from rclone_manager.ui.messages import issue_text, state_text


def rclone_details(assessment: Assessment | None, _: Callable[[str], str]) -> str:
    if assessment is None:
        return _(
            "No rclone has been selected. Choose a verified candidate or browse for an executable. Configuration management remains unavailable until rclone is selected."
        )
    return _(
        "Path: %(path)s\nVersion: %(version)s\nState: %(state)s\nArchitecture: %(architecture)s\nChecked: %(checked)s\nSHA-256 (change detection only): %(hash)s\nOwnership: %(ownership)s\nOnly dependency discovery has been verified; configuration and mounting capabilities have not been tested."
    ) % {
        "path": assessment.path,
        "version": assessment.version,
        "state": state_text(assessment.state, _),
        "architecture": assessment.architecture,
        "checked": assessment.checked_at,
        "hash": assessment.sha256,
        "ownership": _("Application-assisted external installation")
        if assessment.ownership == "app_assisted"
        else _("External installation"),
    } + _issue(assessment, _)


def rclone_summary(assessment: Assessment | None, _: Callable[[str], str]) -> str:
    if assessment is None:
        return _("No rclone selected.")
    return _("Rclone: %(version)s — %(state)s") % {
        "version": assessment.version or _("Unknown"),
        "state": state_text(assessment.state, _),
    } + _issue(assessment, _)


def winfsp_details(assessment: Assessment, _: Callable[[str], str]) -> str:
    return _("%(state)s; version: %(version)s; path: %(path)s") % {
        "state": _winfsp_state(assessment, _),
        "version": assessment.version or _("Unknown"),
        "path": assessment.path,
    } + _issue(assessment, _)


def winfsp_summary(assessment: Assessment, _: Callable[[str], str]) -> str:
    return _("WinFsp: %(state)s; %(version)s") % {
        "state": _winfsp_state(assessment, _),
        "version": assessment.version or _("Unknown"),
    } + _issue(assessment, _)


def _winfsp_state(assessment: Assessment, _: Callable[[str], str]) -> str:
    return (
        _("Installed (mounting not tested)")
        if assessment.state == State.READY
        else state_text(assessment.state, _)
    )


def _issue(assessment: Assessment, _: Callable[[str], str]) -> str:
    return (
        "\n" + issue_text(assessment.issue, _) if assessment.issue != Issue.NONE else ""
    )
