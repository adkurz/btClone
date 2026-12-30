# Changelog for btClone

## [v0.2] 

- Added: btClone can now perform a maximum of 8 transfers simultaneously; this can be configured in the settings on the "Transfers" tab.

- Added: A queue now exists, which also includes jobs that cannot be executed simultaneously. Jobs that are not yet running can also be postponed, reordered, and removed.

- Added: You can copy mount and transfer profiles using **Duplicate...** (`Ctrl+D`) in the context menu and adjust the settings before saving. Mount profiles keep their settings for mounting at Windows sign-in and automatic drive letter assignment. Copied schedules are disabled by default.

- Added: When setting up mounts, transfers, or Crypt remotes, you can browse and select directories on a remote without mounting it in File Explorer. You can filter the list by folder name and create new folders where the storage provider supports empty directories.

- Improved: The settings dialog is now native and offers improved accessibility.

- Fixed: If rclone briefly stops responding to status checks on a running mount, btClone no longer shows a Windows notification or uses up an automatic recovery attempt. btClone warns you only if another check fails at least ten seconds later.

- Fixed: If multiple mounts were attached during Windows login or in quick succession, btClone now reports each mount individually as a Windows notification, even during safe unmounting and in case of problems.

- Fixed: When the status of the btClone icon in the notification area changes, Assistive technologies now reads only the current status. Previously, they would announce the status at startup before reading the updated status.

- Fixed: Error messages are now focused correctly.

## [v0.1] 2026-12-21

First Version