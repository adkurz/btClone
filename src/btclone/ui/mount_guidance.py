"""Actionable mount recovery instructions; never infer provider failures from RC."""

from collections.abc import Callable
from http import HTTPStatus

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation, MountStage
from btclone.domain.rclone_diagnostics import RcloneCause
from btclone.ui.messages import issue_text
from btclone.ui.rclone_diagnostics import cause_guidance, cause_text, diagnostic_fields


def mount_issue_text(issue: Issue, _: Callable[[str], str]) -> str:
    """Describe the local control failure separately from backend upload errors."""
    if issue == Issue.RC:
        return _(
            "The mount's local rclone control interface did not return a usable response. rclone may still be writing data or uploading files."
        )
    return issue_text(issue, _)


def mount_failure_text(o: MountObservation, _: Callable[[str], str]) -> str:
    """Attribute a reported cause to its observed operation."""
    failure = o.rclone_failure
    if o.stage == MountStage.CACHE:
        hint = _(
            "Check available space and Windows permissions for the VFS cache directory in Mount details."
        )
        return f"{cause_text(failure.cause, _)} {hint}" if failure.cause else hint
    if failure.cause is None:
        if failure.provider_status == HTTPStatus.INTERNAL_SERVER_ERROR:
            return cause_text(RcloneCause.SERVER_ERROR, _)
        if failure.provider_status is not None:
            return _("Reported provider status: HTTP %(status)s") % {
                "status": failure.provider_status
            }
        return ""
    cause = cause_text(failure.cause, _)
    if o.stage == MountStage.UPLOAD:
        cause = _("Last transfer error reported by rclone: %(cause)s") % {
            "cause": cause
        }
    return cause + " " + cause_guidance(failure.cause, _)


def mount_diagnostic_fields(o: MountObservation, _: Callable[[str], str]) -> str:
    """Keep mountpoint and cache paths in the main dialog, outside the copy action."""
    stage = {
        MountStage.PREPARE: _("Prepare the mount"),
        MountStage.START: _("Start the mount process"),
        MountStage.CACHE: _("Initialize the VFS cache"),
        MountStage.READINESS: _("Verify the mounted filesystem"),
        MountStage.CONTROL: _("Read mount status from local rclone control"),
        MountStage.UPLOAD: _("Check pending writes"),
        MountStage.EXIT: _("Observe the mount process exit"),
        MountStage.STOP: _("Stop the mount"),
        None: _("Review the mount status"),
    }[o.stage]
    lines = diagnostic_fields(
        _("Mount"),
        stage,
        Issue.MOUNT_WRITES.value
        if o.stage == MountStage.UPLOAD
        else o.attention_issue.value,
        _,
        reason=cause_text(o.rclone_failure.cause, _) if o.rclone_failure.cause else "",
        backend=o.backend,
        version=o.rclone_version,
        provider_status=o.rclone_failure.provider_status,
    )
    if o.exit_code is not None:
        lines.append(_("Exit code: %(exit)s") % {"exit": o.exit_code})
    return "\n".join(lines)


def action_text(o: MountObservation, _: Callable[[str], str]) -> str:
    """Explain concrete menu paths, preserving live ownership and retained writes."""
    configuration = _configuration_action(o, _)
    if configuration is not None:
        return configuration
    match o.issue:
        case (
            Issue.COMMAND_TOO_LONG
            | Issue.MOUNT_UPLOAD_ACTIVE
            | Issue.MOUNT_CACHE_REMOVAL
            | Issue.MOUNT_SESSION
        ):
            return issue_text(o.issue, _)
        case Issue.MOUNT_WRITES:
            return _(
                "Choose Check status to read the current upload counters. If upload errors persist, choose Test in the remote's context menu. To repair authorization, save and close files, wait for running uploads and unmount. Then authorize the remote again and mount to resume any retained uploads."
            )
        case Issue.MOUNT_SPACE:
            return _(
                "Details shows the VFS cache directory. Free space on that disk using Windows storage settings or Explorer, without deleting retained cache files. Then choose Check status. Existing uploads and the running process are preserved."
            )
        case Issue.MOUNT_RECOVERY | Issue.MOUNT_IDENTITY:
            return _(
                "Close applications using the old mount and check that its original drive or folder is free. Keep the cache directory shown in Details. Choose Mount in the profile's context menu to resume retained uploads with the current configuration. If the cache was moved or is inaccessible, restore its original location and permissions first. If recovery is impossible and the mount has stopped, Force remove profile permanently deletes the profile and its cache. Unuploaded changes will be lost."
            )
        case Issue.MOUNT_BUSY | Issue.MOUNT_INPUT:
            return _(
                "Close files and safely unmount active profiles before changing their settings. For an inactive profile without retained writes, choose Edit in its context menu and select a free drive letter or a nonexistent local NTFS folder; folders require fixed disk mode. If another program owns the target, release it in that program. btClone does not stop unrelated processes."
            )
        case Issue.RC:
            return (
                mount_issue_text(o.issue, _)
                + "\n\n"
                + _("Choose Check status to try to read the mount status again.")
            )
        case (
            Issue.MOUNT_DEPENDENCY
            | Issue.MISSING
            | Issue.CHECK_FAILED
            | Issue.PATH
            | Issue.ARCHITECTURE
            | Issue.VERSION
            | Issue.CHANGED
        ):
            return _(
                "Open Tools > Installations and review WinFsp and the saved rclone selection. Choose rclone.exe if you already have an executable elsewhere. After installing or repairing a dependency outside btClone, choose Search again. Then retry the mount."
            )
        case Issue.TIMEOUT | Issue.MOUNT_START:
            if o.pid:
                return _(
                    "Check network access and the mount target in Explorer. Then choose Resolve problem in the mount profile's context menu and choose Recheck and reset attempts. If the problem persists, review Tools > Installations and Tools > Configuration. Unmount safely before changing settings."
                )
            return _(
                "Check network access and whether the mount target is free. Review Tools > Installations and Tools > Configuration, then choose Mount in the profile's context menu."
            )
        case Issue.STATE_STORAGE | Issue.ACTIVITY_STORAGE:
            return _(
                "Check free space and Windows permissions for the btClone settings directory. Preserve the database files, backups and VFS cache; do not replace them with empty files. Then choose Check status. If the database is damaged, restore a verified backup only after safely stopping mounts and closing btClone."
            )
        case (
            Issue.REMOTE_UNSUPPORTED
            | Issue.REMOTE_INPUT
            | Issue.REMOTE_DEPENDENCY
            | Issue.REMOTE_CONNECTION
            | Issue.REMOTE_METADATA
        ):
            return _(
                "On the Remotes tab, use Edit, Test or Authorize again for this remote. Mount or remount to use the current settings."
            )
        case Issue.NONE:
            return _("No specific error was reported.")
        case _:
            return (
                issue_text(o.issue, _)
                + "\n"
                + _(
                    "Choose Check status and review Tools > Configuration and Tools > Installations. Preserve retained caches. Choose Mount in the profile's context menu to start or resume it."
                )
            )


def _configuration_action(o: MountObservation, _: Callable[[str], str]) -> str | None:
    """Keep source and password recovery guidance together."""
    match o.issue:
        case Issue.CONFIG_CONFLICT if o.pid:
            return _(
                "Rclone could not read the selected configuration. Check the file in Tools > Configuration. Use Remount to start with the current settings."
            )
        case Issue.CONFIG_CONFLICT | Issue.CONFIG_CONTEXT | Issue.REMOTE_STALE:
            return _(
                "Open Tools > Configuration, choose Reload and review the source path and protection. Check the connection in Remotes. If a change needs approval, use Review changed file next to the status. Select the configuration belonging to this profile. When the profile is stopped, choose Mount in its context menu."
            )
        case Issue.CONFIG_LOCKED | Issue.CREDENTIAL:
            return _(
                "Open Tools > Configuration. Next to the locked status, choose Save existing password and enter the file's existing password. Then reload and retry the mount. If Windows Credential Manager is unavailable, restore same-user access first. Do not change encryption or reset backend keys to repair an unlock failure."
            )
        case Issue.CONFIG_RECOVERY:
            return _(
                "Open Tools > Configuration and reload the selected file. If it is locked, register its current password. If it is missing or damaged, open Backups and restore a verified copy. Stop active mounts safely before changing the configuration."
            )
        case Issue.CONFIG_MISSING | Issue.CONFIG_INVALID | Issue.CONFIG_ACCESS:
            return _(
                "Open Tools > Configuration to review the selected path and reload it. For a missing or damaged file, open Backups, select a backup, and choose Restore selected backup; choose an existing configuration only after checking its identity. For access failures, close independent editors and check the file's Windows permissions. Stop active mounts safely before replacing or restoring a file."
            )
    return None
