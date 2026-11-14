"""Actionable mount recovery instructions; never infer provider failures from RC."""

from collections.abc import Callable

from btclone.domain.models import Issue
from btclone.domain.mounts import MountObservation
from btclone.ui.messages import issue_text


def action_text(o: MountObservation, _: Callable[[str], str]) -> str:
    """Explain concrete menu paths, preserving live ownership and retained writes."""
    configuration = _configuration_action(o, _)
    if configuration is not None:
        return configuration
    match o.issue:
        case Issue.MOUNT_WRITES if o.can_acknowledge_upload_errors:
            return _(
                "Rclone still reports earlier upload errors. If you have fixed the problem and verified the affected files on the remote, choose Acknowledge upload errors in Mount > Resolve problem. Then you can unmount normally once the safety checks pass."
            )
        case Issue.MOUNT_WRITES:
            return _(
                "Save and close files and applications using the mount, restore network access and wait for uploads. Choose Check status to read current counters. Once the queue is clear, check whether Acknowledge upload errors is available. If failed uploads persist, use Remote > Test to investigate. Authorization changes require stopped mounts. If uploads prevent safe unmounting and authorization must be repaired, review Mount > Force stop and its data-loss warning before deciding. Keep the cache shown in Details, authorize the remote again, then review and resume the interrupted mount. Never delete the cache."
            )
        case Issue.MOUNT_SPACE:
            return _(
                "Details shows the VFS cache directory. Free space on that disk using Windows storage settings or Explorer, without deleting retained cache files. Then choose Check status. Existing uploads and the running process are preserved."
            )
        case Issue.MOUNT_RECOVERY | Issue.MOUNT_IDENTITY:
            return _(
                "Close applications using the old mount and check that its original drive or folder is free. Keep the cache directory shown in Details. Choose Mount > Mount to review the current remote and confirm resuming retained uploads. If the cache was moved or is inaccessible, restore its original location and permissions first. If recovery is impossible and the mount has stopped, Force remove profile permanently deletes the profile and its cache. Unuploaded changes will be lost."
            )
        case Issue.MOUNT_CACHE_REMOVAL:
            return issue_text(o.issue, _)
        case Issue.MOUNT_BUSY | Issue.MOUNT_INPUT:
            return _(
                "Close files and safely unmount active profiles before changing their settings. For an inactive profile without retained writes, choose Mount > Edit and select a free drive letter or a nonexistent local NTFS folder; folders require fixed disk mode. If another program owns the target, release it in that program. BtClone does not stop unrelated processes."
            )
        case Issue.MOUNT_SESSION:
            return issue_text(o.issue, _)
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
        case Issue.RC | Issue.TIMEOUT | Issue.MOUNT_START:
            if o.pid:
                return _(
                    "Check network access and the mount target in Explorer. Then open Mount > Resolve problem and choose Recheck and reset attempts. If the problem persists, review Tools > Installations and Tools > Configuration. Unmount safely before changing settings."
                )
            return _(
                "Check network access and whether the mount target is free. Review Tools > Installations and Tools > Configuration, then choose Mount > Mount. If there are retained writes, review the remote and confirm the resume."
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
                "Unmount safely before changing remote settings. On the Remotes tab select this profile's remote, then use Remote > Edit, Test or Authorize again as appropriate. Review dependent remotes too. If change polling is unsupported, edit the inactive mount profile and set its polling interval to zero. Retry only after reviewing the current configuration."
            )
        case Issue.NONE:
            return _("No specific error was reported. Press F5 to refresh the status.")
        case _:
            return (
                issue_text(o.issue, _)
                + "\n"
                + _(
                    "Choose Check status and review Tools > Configuration and Tools > Installations. Preserve retained caches. Stop active mounts safely before changing configuration or remote settings. Choose Mount > Mount to start or resume the stopped profile."
                )
            )


def _configuration_action(o: MountObservation, _: Callable[[str], str]) -> str | None:
    """Keep source/password/transaction recovery guidance together."""
    match o.issue:
        case Issue.CONFIG_CONFLICT if o.pid:
            return _(
                "Automatic configuration refresh could not safely resolve this change. Normal access token renewal is handled automatically when the authorization and mounted settings stay unchanged. The source, authorization, target, keys or other settings may have changed, or rclone could not confirm loading the current file. The running mount keeps its original configuration and remains owned by btClone. Automatic recovery is paused. Save and close files, then choose Unmount. If uploads block unmounting, resolve them first. After a clean stop, open Tools > Configuration, choose Reload and review the file. Check the connection in Remotes. If the source or protection changed, use Review changed file next to the status. Then mount again. Checking status or reloading alone does not apply changed settings to a running mount."
            )
        case Issue.CONFIG_CONFLICT | Issue.CONFIG_CONTEXT | Issue.REMOTE_STALE:
            return _(
                "Open Tools > Configuration, choose Reload and review the source path and protection. Check the connection in Remotes. If a change needs approval, use Review changed file next to the status. Select the configuration belonging to this profile. When the profile is stopped, choose Mount > Mount. Retained writes require a separate resume confirmation."
            )
        case Issue.CONFIG_LOCKED | Issue.CREDENTIAL:
            return _(
                "Open Tools > Configuration. Next to the locked status, choose Save existing password and enter the file's existing password. Then reload and retry the mount. If Windows Credential Manager is unavailable, restore same-user access first. Do not change encryption or reset backend keys to repair an unlock failure."
            )
        case Issue.CONFIG_RECOVERY:
            return _(
                "Open Tools > Configuration and choose Check interrupted change next to the status. If the result cannot be verified, open Backups, select a backup, and choose Restore selected backup. Preserve the settings directory, transaction files and backups. Stop active mounts safely before changing the configuration."
            )
        case Issue.CONFIG_MISSING | Issue.CONFIG_INVALID | Issue.CONFIG_ACCESS:
            return _(
                "Open Tools > Configuration to review the selected path and reload it. For a missing or damaged file, open Backups, select a backup, and choose Restore selected backup; choose an existing configuration only after checking its identity. For access failures, close independent editors and check the file's Windows permissions. Stop active mounts safely before replacing or restoring a file."
            )
    return None
