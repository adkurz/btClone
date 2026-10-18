# Mount profiles

Use **Mount > Add mount** (`Ctrl+M`) from a selected remote, or the Mounts page.
Choose a name, remote, optional remote directory, and target. Automatic letters
are reserved from Z: down to D:. Explicit letters must be free. A folder target
must not exist; its local NTFS parent must exist and permit directory creation.
Folder mounts use fixed disk mode. Drive letters support fixed and network modes.
Run btClone normally, without administrator elevation, so drives appear in the
same session as Explorer. WinFsp and rclone must be installed separately.

Profiles are saved independently of rclone's configuration. They refer to exact
configuration and remote UUIDs. Switching sources does not redirect a profile;
return to its original binding or explicitly edit the stopped profile. Deleting a
remote requires removal of its referencing profiles. Both unencrypted and encrypted
configurations work in place. Only encrypted configurations use the unlock helper.

VFS presets replace all visible VFS settings, including cache mode, read-only,
limits, intervals, buffer and read ahead. **General purpose**, selected for new
profiles, uses **full** to cache reads as well as writes. Conservative retains
**writes** and Read-only retains **off**. Existing profiles keep their saved
cache mode; an older General purpose profile using writes displays **Custom**
until its settings match a current preset. Save records these actual values;
reopening recognizes a preset only when every saved VFS value matches it.
Other combinations display **Custom** and retain their individual values.
This also works for previously saved profiles without a database migration.
Manual VFS edits mark the form **Custom**; choosing **Custom** itself preserves
the current values. Cancel discards form changes. Saved changes apply on the
next launch. Full cache supports read ahead; other modes reject a nonzero read-ahead
value. Units are MiB and seconds. Cache limits are soft: open files and pending
uploads may exceed them. The root must satisfy the app's private local NTFS storage
policy; an empty value chooses application storage. Each configuration/profile has
its own cache hierarchy. Nonzero remote polling requires actual backend feature
support; unsupported or unknown support is refused. Use directory-cache duration
and **Refresh root directory** when polling is unavailable. This refresh is shallow.
VFS caching does not provide an offline synchronization engine.

The list and Details show measured state, queue status, observation time and safe
diagnostic codes. `Mounted` requires filesystem identity and an owned live process.
An unknown queue is not empty. RC failure leaves the mount owned and degrades the
status. Details contain no raw backend responses. **Open in Explorer** rechecks
readiness before opening the path. Enter opens Details; Delete confirms profile
deletion. Right-click, Shift+F10 and the Menu key expose the same actions.

The context menu shows runtime actions only when they are available: **Mount**
for a stopped profile, **Cancel start** during startup, and stop/remount actions
for an active owned process. Explorer and directory refresh also require their
existing readiness/control checks. **Edit**, **Delete** and **Details** remain
visible with their usual restrictions; editing/deleting active or uncertain
profiles stays disabled. Unavailable runtime actions remain disabled in the
main menu and buttons.

Before **Unmount**, close all applications and files using the mount. Keep them
closed while stopping. Rclone's APIs cannot atomically freeze external writers;
confirming that they are closed is part of this operation. Pending, failed or
unknown write-back blocks normal stop. Wait for uploads, close files, review Details
and refresh status, then retry. A timeout leaves the process owned; do not assume a
local file close or process exit means the cloud received every write.

After the last clean unmount, btClone validates rclone's final configuration
and updates the visible remote list before another action continues. This
includes saved OAuth token changes; the same remote stays selected and Details
uses the current revision. If validation finds a changed source/protection mode,
missing credentials or an unreadable configuration, remote actions remain
unavailable until configuration recovery/reload succeeds. Previously opened
editors still require their original revision and cannot overwrite newer changes.

Open native cache handles also block normal stop, including delayed Windows close
processing before an upload becomes visible. Cache content is not read by this
check. Unreadable/reparse storage or more than 8,192 cache entries yields unknown
status and requires recovery review or separately confirmed force stop.

Upload counters remain visible while handles are in use. **Cache still in use**
means a sharing probe detected an open handle, which can belong to rclone or
Windows after the application closed its file; it does not establish that the
user still has a document open. The status automatically clears when subsequent
checks observe released handles. **Cache handle check unavailable** means the
scan could not determine the state. Neither message is evidence of an upload
failure. Review the separate failed-upload counter and Details. Do not force-stop
or delete a cache merely to dismiss a temporary waiting status.
After an apparently clear native probe, btClone rereads the upload counters so
an upload enqueued during handle release cannot be hidden by earlier zero counts.

**Force stop** requires separate confirmation and can lose open/pending writes.
It preserves all cache files and marks the launch uncertain. Failed/crashed/forced
runs cannot automatically reuse their cache, edit or delete the affected profile.
Select the preserved profile and choose **Mount** to resume after an interruption.
btClone reloads the original configuration and asks you to review its current
remote and cloud location. Accept only if those still match the interrupted
operation. Retained cached writes may upload again and overwrite cloud changes;
an interrupted write may be incomplete. Cancelling preserves the blocked profile.
The original mountpoint must be free, including the previous letter for automatic
drive selection. The exact retained cache must exist and pass both the exclusive
manager reservation and native open-handle checks. Missing, occupied or uncertain
locations remain blocked; no alternate target/cache is substituted. A failed
resume retains the original launch record. Only a verified normal stop clears it.

Recovery also requires the original contacted remote definitions (including
underlying wrappers, unknown fields and credentials), saved profile, selected
rclone executable, configuration path and location context. Changes to unrelated
remotes or descriptions do not affect this check. Token changes are conservatively
treated as unverified account changes. Restore the original reviewed settings
before retrying; never substitute another account or destination for pending writes.
The original inner data/metadata directories reported by rclone must still exist.
Their identity is checked again before zero counters can authorize normal stop.
Renaming an affected remote or an underlying remote is blocked until recovery
completes cleanly. An unrelated remote can still be renamed.

Older schema-v1 launch records have no historical identity. Upgrade preserves
their profile, exact target/cache and recovery marker, but cannot safely certify
automatic cache replay. These records require a separate manual recovery using
the preserved files and independently verified original backend/settings. Do not
edit SQLite, erase the cache, or remove a recovery marker to force a clean state.
The application does not offer a bypass or move retained files into a new namespace.
Previously orphaned files whose marker was already cleared by the older bug also
require manual investigation; this correction cannot reconstruct missing history.
See [verification and limitations](MOUNT_RECOVERY_IDENTITY_VALIDATION.md).

Preserve `mounts.sqlite3`, the original configuration and the cache. Do not delete
the database or cache as a repair. This explicitly requested, manual resume is a
focused follow-up to Phase 6; automatic restart, process adoption, retry policy
and broader reboot reconciliation remain Phase 7 work. See
[restart verification](MOUNT_RESTART_VALIDATION.md).

Exit asks before stopping active mounts. Cancelling keeps them running; blocked
write-back keeps btClone open. Configuration changes require stopping mounts first,
since they may update tokens. After the last clean stop, btClone reloads and
validates the final configuration, preserving refreshed tokens and stable UUIDs
for the next startup. Source/protection changes and missing credentials retain
their existing recovery requirements. Login startup, automount, tray and automatic
retry/reboot reconciliation belong to later phases and are not enabled here.
