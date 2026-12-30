"""Translate complete application messages at the presentation boundary."""

from collections.abc import Callable

from btclone.domain.models import Issue, State


def issue_text(issue: Issue, _: Callable[[str], str]) -> str:
    messages = {
        Issue.QUEUE_CHANGED: _(
            "The job or profile has changed. Check the current selection and try again."
        ),
        Issue.QUEUE_FULL: _(
            "The queue can hold up to 128 manual jobs. Select fewer profiles, remove pending jobs or wait for a job to finish."
        ),
        Issue.WORK_QUEUE_FULL: _(
            "Too many actions are waiting. This action was not queued. Wait for the pending actions to finish, then try again. Previously queued actions are preserved."
        ),
        Issue.SCHEDULE_PREVIEW_ONLY: _(
            "This schedule was paused because it did not allow full transfers. Review the profile and enable the schedule to run transfers without confirmation."
        ),
        Issue.SCHEDULE_CHANGED: _(
            "The schedule's approved remote settings changed or could not be verified. Review the source, destination and backup remote settings, then explicitly enable and save the schedule again. Existing automatic schedules need this approval once after the upgrade."
        ),
        Issue.SCHEDULE_PROFILE_CHANGED: _(
            "The transfer profile changed. Open Schedule, review the current profile, then enable and save the schedule again."
        ),
        Issue.SCHEDULE_CLOCK: _(
            "Windows local time settings could not be read. Check the Windows date and time settings, then try again. No transfer was started."
        ),
        Issue.SCHEDULE_INPUT: _(
            "The schedule has a missing preceding profile or a circular event dependency. Choose an existing preceding profile and remove the cycle, then explicitly enable the schedule again. No transfer was started."
        ),
        Issue.TRANSFER_DEFAULTS: _(
            "The selected rclone did not provide supported transfer defaults. Recheck its installation and compatibility. No replacement defaults were assumed."
        ),
        Issue.TRANSFER_INPUT: _(
            "Check the transfer directories and options. Use supported paths and keep transfer directories separate from mount caches. Review the profile limits."
        ),
        Issue.TRANSFER_BUSY: _(
            "Another transfer is active. Wait for it to finish before starting a transfer or a new mount."
        ),
        Issue.TRANSFER_MOUNTS: _(
            "A mount started before the transfer could launch. Choose Show preview again and confirm the running-mount warning. No transfer was started."
        ),
        Issue.TRANSFER_REVIEW: _(
            "A new transfer preview is required. The preview is no longer available, the settings, configuration or executable changed, or the deletion limit was exceeded. Review the profile and preview again."
        ),
        Issue.TRANSFER_FAILED: _(
            "The transfer failed. Some changes may already be complete. Review the destination and the diagnostic details before creating a new preview and retrying."
        ),
        Issue.HOTKEY_INVALID: _(
            "Enter one key with Ctrl, Alt, Shift or Win, for example CTRL+SHIFT+ALT+C. F12 is reserved. You can also record a shortcut."
        ),
        Issue.HOTKEY_UNAVAILABLE: _(
            "The global shortcut could not be registered. It may be reserved or used by another application. Choose another shortcut in Preferences, or close the other application and choose OK in Preferences to try again."
        ),
        Issue.LOGIN_STARTUP: _(
            "btClone could not verify the Windows sign-in session. Review Activity and try again at your next sign-in."
        ),
        Issue.TRAY: _(
            "The notification icon is unavailable. The window remains accessible; closing it uses the normal safe Exit workflow."
        ),
        Issue.MOUNT_SPACE: _(
            "The VFS cache has insufficient free space. Free space on its volume without deleting retained cache files, then inspect the mount again. Pending writes and the running process are preserved."
        ),
        Issue.ACTIVITY_STORAGE: _(
            "Activity could not be saved completely. Operation results and recovery data remain available. Check free disk space and permissions for the application settings directory. Pending log entries will be retried while the application remains open; some entries may be missing after restart."
        ),
        Issue.MOUNT_INPUT: _(
            "The mount profile or target is invalid. Choose a free drive letter from D: to Z: or a nonexistent folder on local NTFS. Folder mounts require fixed disk mode. Review the numeric VFS settings."
        ),
        Issue.MOUNT_BUSY: _(
            "An active mount or transfer, reserved target or referenced profile blocks this operation. Stop workloads before changing the configuration; remove referencing profiles before removing a remote. No process or cache was removed."
        ),
        Issue.MOUNT_DEPENDENCY: _(
            "WinFsp is unavailable. Install it outside btClone, then use Tools > Installations to check again and retry mounting. Configuration management and non-mount transfers remain available."
        ),
        Issue.MOUNT_START: _(
            "The mount could not be verified. Review mount details and the selected executable, configuration and target. A live process remains owned for safe stopping; caches are preserved."
        ),
        Issue.MOUNT_WRITES: _(
            "Check the write-back status and close files and applications using the mount. This action requires closed files and may require confirmed write-back completion."
        ),
        Issue.MOUNT_UPLOAD_ACTIVE: _(
            "An upload is running. Wait for it to finish, then choose Unmount again."
        ),
        Issue.MOUNT_RECOVERY: _(
            "The previous mount left a VFS cache. Choose Mount to start rclone with that cache."
        ),
        Issue.MOUNT_CACHE_REMOVAL: _(
            "Cache removal could not be completed safely. Close applications using the cache and check its location and permissions. To retry, choose Delete cache in the mount profile's context menu."
        ),
        Issue.MOUNT_IDENTITY: _(
            "A retained mount still needs its original rclone cache. Complete recovery before renaming its remote. If cache locations are missing, changed or unreadable, review mount details and restore the retained cache before retrying. Cache files and the launch record are preserved."
        ),
        Issue.MOUNT_SESSION: _(
            "Mounting requires an unelevated Windows session. Close this elevated application and reopen it normally so drives are visible to your usual Explorer session."
        ),
        Issue.MOUNT_REDIRECTION: _(
            "Windows RedirectionGuard blocks this folder mount. For a new mount, choose Automatic or a free drive letter. An interrupted mount needs access to its original folder and cache; preserve both and resume in a compatible Windows session."
        ),
        Issue.REMOTE_CONTEXT: _(
            "The isolated remote test would change RCLONE_CONFIG_DIR semantics. Review relative configuration references before testing. The original configuration was preserved."
        ),
        Issue.REMOTE_CONNECTION: _(
            "The read-only remote test failed. Review its result, timestamp and configuration revision in Remotes. Provider errors and credentials are excluded from diagnostics."
        ),
        Issue.REMOTE_INPUT: _(
            "A remote name or option is invalid. Review required values, secure transport, choices and ports. No unsafe fallback was used."
        ),
        Issue.REMOTE_NAME_EXISTS: _(
            "This name is already used in the selected configuration. Choose a different name."
        ),
        Issue.REMOTE_CREATE_TRANSFER: _(
            "A transfer is active. Wait for it to finish before adding a remote."
        ),
        Issue.REMOTE_CHANGE_TRANSFER: _(
            "A transfer is active. Wait for it to finish before changing remote settings."
        ),
        Issue.REMOTE_CHANGE_MOUNT: _(
            "A running mount uses a remote that would change, or btClone could not verify which remotes it uses. Stop the affected mount before applying this change."
        ),
        Issue.REMOTE_DELETE_TRANSFER: _(
            "A transfer is active. Wait for it to finish before removing the remote."
        ),
        Issue.REMOTE_DELETE_MOUNT: _(
            "A running mount uses this remote, or btClone could not verify which remotes it uses. Stop the affected mount before removing the remote."
        ),
        Issue.REMOTE_DELETE_PROFILE: _(
            "A saved mount or transfer profile uses this remote. Edit or remove the referencing profile before removing the remote."
        ),
        Issue.REMOTE_METADATA: _(
            "The selected rclone returned unsupported provider metadata. Reload or select a compatible executable; no provider list was invented."
        ),
        Issue.REMOTE_DEPENDENCY: _(
            "This operation is blocked by dependent remotes, a cycle, a missing target or unknown wrapper semantics. Remote tests require verified underlying backends. Remove dependencies before removal; supported renames update references together."
        ),
        Issue.REMOTE_CRYPT_CONFIRM: _(
            "Crypt creation or changes to keys, paths, filename settings or content/integrity protection require confirmation. Review the Crypt configuration warning before continuing."
        ),
        Issue.REMOTE_UNSUPPORTED: _(
            "The selected backend or rclone API does not support this operation safely. External-command setup and unknown dependency semantics remain unavailable. The original configuration was preserved."
        ),
        Issue.REMOTE_SETUP: _(
            "Rclone could not complete backend setup. Review the current definition in Remotes."
        ),
        Issue.REMOTE_STALE: _(
            "The selected remote could not be found in this configuration. Reload Remotes and select an available remote."
        ),
        Issue.CONFIG_CONTEXT: _(
            "This private copy would change configuration-directory references. Use the original in place, or review and explicitly adjust those references in rclone before importing. The source was preserved."
        ),
        Issue.CONFIG_MISSING: _(
            "The configuration file is missing. Preserve its binding and backups; choose another existing file or restore a verified backup. No empty replacement was created."
        ),
        Issue.CONFIG_INVALID: _(
            "The configuration format or rclone validation failed. A failed unlock does not prove plaintext. Preserve the file, check the existing password and selected rclone, or restore a verified backup."
        ),
        Issue.CONFIG_LOCKED: _(
            "The encrypted configuration could not be unlocked. Recover or register its existing password; the file and protection have been preserved."
        ),
        Issue.CONFIG_CONFLICT: _(
            "The configuration, source path or transaction candidate changed. Reload and review it before retrying. Newer bytes have not been rolled back."
        ),
        Issue.CONFIG_ACCESS: _(
            "Configuration access failed or its path is unsafe. Check local file and directory permissions, close independent writers, or choose an optional private copy. Existing permissions were not rewritten."
        ),
        Issue.CONFIG_SPECIAL: _(
            "Rclone reported a memory-only or unsupported configuration location. Choose a persistent existing local file explicitly; shell profiles are never executed for discovery."
        ),
        Issue.CONFIG_RECOVERY: _(
            "This configuration or recovery reference cannot be changed. Review the selected configuration, its saved passwords and backups before trying again."
        ),
        Issue.CREDENTIAL: _(
            "Windows Credential Manager could not complete the requested operation. Repair same-user access and retry or register the existing password. No alternate backend or password file is used; plaintext operation remains available."
        ),
        Issue.RC: _(
            "The authenticated local rclone controller failed. Check the selected compatible executable and configuration, then retry. No unauthenticated fallback was started."
        ),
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
        Issue.COMMAND_TOO_LONG: _(
            "The complete rclone command is too long for Windows. Shorten the paths or reduce the number of filter rules and try again."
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
        Issue.PRIVATE_STORAGE: _(
            "Sensitive application files require a filesystem that supports Windows file permissions. Use a suitable local application data or cache directory. Preserve existing files and pending uploads when changing locations."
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
            "The destination could not be used safely. It was not overwritten. Check the path and directory permissions."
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
            "The operation outcome is unknown. Evidence was retained. Review its details and resolve the interrupted operation before retrying."
        ),
        Issue.CLEANUP: _(
            "Temporary operation files could not be cleaned safely. They were retained. Close other programs using them and review the operation details; do not delete unrelated files."
        ),
        Issue.BACKUP_IN_USE: _(
            "This backup is referenced by an active or previously selected configuration. Choose a different backup to delete."
        ),
        Issue.WORK_FILES_FULL: _(
            "An earlier operation reached the former limit for configuration work files."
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
        "transfer": _(
            "A transfer operation was recorded. Review Transfers for its measured progress, result and history."
        ),
        "login": _(
            "Login automount finished. Review Mounts and Configuration for blocked profiles or recovery."
        ),
        "desktop": _(
            "Desktop integration needs attention. Review Preferences and Activity."
        ),
        "mount": _(
            "A mount operation completed. Review Mounts for measured state and write-back status."
        ),
        "mount_attention": _(
            "A mount needs attention. Review Mounts and mount details for its measured state and recovery options."
        ),
        "mount_restored": _(
            "A mount's status checks succeeded again. Review Mounts for current write-back status."
        ),
        "discovery": _("Dependency check completed."),
        "selection": _("The verified rclone selection was saved."),
        "installation_review": _("The dependency installation offer was reviewed."),
        "installation": _("Dependency installation completed and was verified."),
        "preferences": _(
            "Preferences saved. Language changes apply after you exit and restart the application."
        ),
        "error": _("An operation failed."),
        "catalog": _(
            "A language catalog is missing or damaged. Fallback text is being used. Repair the application resources."
        ),
        "configuration": _(
            "A configuration operation completed. Review Configuration for its current source, protection and recovery status."
        ),
    }[code]
