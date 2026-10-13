"""Translate complete application messages at the presentation boundary."""

from collections.abc import Callable

from rclone_manager.domain.models import Issue, State


def issue_text(issue: Issue, _: Callable[[str], str]) -> str:
    messages = {
        Issue.NONE: _("No error."),
        Issue.MISSING: _(
            "The dependency is missing. Browse for rclone or open the official instructions, then check again."
        ),
        Issue.PATH: _(
            "Choose an absolute local path to an existing executable. Network paths are not supported."
        ),
        Issue.ARCHITECTURE: _(
            "The file is not a Windows x64 executable. Choose the Windows x64 release."
        ),
        Issue.VERSION: _(
            "The program did not report a valid Windows x64 rclone version. Choose another executable."
        ),
        Issue.TIMEOUT: _(
            "The dependency check timed out. Check the executable and try again."
        ),
        Issue.CANCELLED: _(
            "The operation was cancelled. Existing installations and preferences were preserved."
        ),
        Issue.OUTPUT_LIMIT: _(
            "The program produced too much output. Choose a valid rclone executable."
        ),
        Issue.CHANGED: _(
            "The executable changed during verification. Check again before using it."
        ),
        Issue.CHECK_FAILED: _(
            "The dependency could not be checked. Verify file access and installation, then try again."
        ),
        Issue.STATE_STORAGE: _(
            "Settings could not be read or saved safely. Preserve the settings directory and backups; check permissions or restore a known-good copy while the application is closed."
        ),
        Issue.UNEXPECTED: _(
            "The operation failed unexpectedly. Review Activity and try again."
        ),
        Issue.ACTIVATION: _(
            "The running application could not be activated. Check its window or wait for it to finish starting, then try again. A second instance has not been opened."
        ),
        Issue.DOWNLOAD: _(
            "The verified download could not complete. Check your connection or use an existing installation. No installer was started; retry when ready."
        ),
        Issue.HASH: _(
            "The artifact or source manifest failed verification. No installer was started. Preserve the safe error code and obtain a reviewed application update; do not bypass verification."
        ),
        Issue.ARCHIVE: _(
            "The archive contains an invalid or unsafe layout. No executable was installed. Use an existing verified installation or a reviewed application update."
        ),
        Issue.SIGNATURE: _(
            "The installer signature or publisher failed verification. The installer was not started. Use only the reviewed official release."
        ),
        Issue.TRUST_UNAVAILABLE: _(
            "Windows could not establish installer trust or revocation status. The installer was not started. Check network access and Windows certificate services, then retry."
        ),
        Issue.DESTINATION: _(
            "The installation destination already exists or could not be used safely. It was not overwritten. Browse for an existing executable or check directory permissions."
        ),
        Issue.ALREADY_INSTALLED: _(
            "An existing installation or uncertain dependency state prevents assisted installation. Select the existing executable or use its original installer or package manager for repair."
        ),
        Issue.ELEVATION: _(
            "Windows elevation was declined. The installer was not started. Try again only when you want to authorize the official installer."
        ),
        Issue.INSTALLER: _(
            "Windows Installer did not complete successfully. Review its own message and check dependencies again. Existing installations and preferences were not overwritten by the manager."
        ),
        Issue.OUTCOME_UNKNOWN: _(
            "The installation outcome is unknown. Evidence was retained and automatic installation is blocked. Finish the original Windows installer and restart Windows if needed, then check again. Preserve staging and the installation journal for recovery."
        ),
        Issue.CLEANUP: _(
            "Owned staging could not be cleaned safely. It was retained. Close other programs using it, preserve the installation journal, and check again; do not delete unrelated files."
        ),
    }
    return messages[issue]


def state_text(state: State, _: Callable[[str], str]) -> str:
    return {
        State.NOT_CHECKED: _("Not checked"),
        State.MISSING: _("Missing"),
        State.READY: _("Verified for dependency discovery"),
        State.INVALID: _("Invalid"),
        State.FAILED: _("Check failed"),
    }[state]


def activity_text(code: str, _: Callable[[str], str]) -> str:
    return {
        "startup": _("Application started."),
        "discovery": _("Dependency check completed."),
        "selection": _("The verified rclone selection was saved."),
        "installation_review": _("The dependency installation offer was reviewed."),
        "installation": _("Dependency installation completed and was verified."),
        "preferences": _(
            "Preferences saved. Language changes apply after you close and reopen the application."
        ),
        "error": _("An operation failed."),
        "catalog": _(
            "The German catalog is missing or damaged. English is being used. Repair the application resources."
        ),
    }[code]
