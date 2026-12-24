# Changelog for btClone

## [Unreleased]

- Fixed: If rclone briefly stops responding to status checks on a running mount, btClone no longer shows a Windows notification or uses up an automatic recovery attempt. btClone warns you only if another check fails at least ten seconds later.

- Fixed: If multiple mounts were attached during Windows login or in quick succession, btClone now reports each mount individually as a Windows notification, even during safe unmounting and in case of problems.

- Fixed: When the status of the btClone icon in the notification area changes, Assistive technologies now reads only the current status. Previously, they would announce the status at startup before reading the updated status.

## [v0.1] 2026-12-21

First Version