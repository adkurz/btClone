# Mount profiles

Windows RedirectionGuard can block access to folder mountpoints created by
unelevated programs. When adding a profile, select a folder target to see
**Folder mount status** if enforcement is active or the policy could not be read.
Choose **Automatic drive letter** or a free drive letter if folders are blocked.
btClone checks the policy again before a folder launch. An interrupted folder
mount retains its original target and cache and requires a compatible session
for recovery. Windows protection is never disabled and no mount target is changed
automatically.

The profile editor shows **Mount automatically when btClone starts with Windows**
and **Automatic recovery** above **Show advanced settings**.

Choose **Duplicate...** (`Ctrl+D`) in the mount list to edit a new profile
based on the selected one. This also works while the original is mounted.
Both checkboxes and **Automatic drive letter** retain their saved values.
For a manual letter the editor suggests a free letter unused by other saved
profiles, if available. A folder target keeps its parent and gets a new
suggested name. A custom cache root is shared, but each profile has its own
cache directory. Saving the copy leaves it unmounted.

Automatic recovery is saved **per profile**. Select **Automatic recovery** when
adding/editing a stopped profile, or choose **Enable automatic recovery** in
the profile's context menu. The menu shows one recovery action based on the
current state for a running mount and the saved setting for an unmounted
profile. Right-click, Shift+F10 or the Menu key opens the
menu, including while the profile is unmounted or awaiting recovery. Review the retained-write warning before enabling it.
The setting survives unmounting and application restarts. Existing profiles
remain disabled until explicitly enabled; old session flags are not migrated.

Each new mount applies the saved choice. Recovery allows up to five attempts for that run, with
increasing delays and jitter. Automatic restarts and healthy samples do not
reset the budget. Details shows the saved preference separately from whether
recovery is active for the current mount, plus desired state, attempts used and
the next UTC retry. **Disable automatic recovery** saves the disabled choice and
cancels retries while preserving the running process and cache. Normal unmount cancels current
retries while preserving the saved preference for the next regular mount.
Saving the setting leaves stopped profiles stopped. Mount and enabled login automount can reuse the existing cache after restart.

For a mount with a reported problem and a running process, choose **Resolve problem**
in the profile's context menu. In the dialog, choose **Recheck and reset attempts**. This clears the health
retry delay and attempt count and checks the running process immediately. It
pauses automatic recovery for the current mount while preserving the saved
profile setting. Use **Enable automatic recovery** in the profile's context menu to reactivate it.
**Check status** refreshes the mount state without resetting the attempt count.
For a stopped profile, choose **Mount** in its context menu.

An owned process crash can be retried with the retained cache and current configuration. Missing credentials, unavailable targets and owned-cache conflicts are reported. A live degraded mount is retained for safe
stopping; health retries never terminate it. Check Details, free disk space without
deleting retained cache files, repair the source/credentials through Configuration,
then check the running mount, mount the stopped profile, or explicitly enable
recovery again. A supported rclone replacement is
validated before new launches; running mounts keep their existing context.

Protection/password changes offer safe stopping of all mounts and an optional
restart after successful conversion. First save and close all mounted files. If
any mount cannot stop safely, the change is deferred and already stopped mounts
remain stopped. Failed/interrupted changes leave profiles stopped for review.
Successful restarts use the newly verified protection mode; automatic recovery
applies each profile's saved choice. Failed/interrupted maintenance leaves
current recovery paused without changing that preference. Active profile/source
changes still require stopped workloads, except for the recovery preference.

Use **File > New > Mount** (`Ctrl+M`) or **Add mount** from the mount list
context menu.
Choose a name, remote, optional remote directory, and target. Use **Choose
remote folder...** to [browse the remote](manual-en.md#choose-a-directory-on-a-remote)
before mounting it. This selection is independent of the local parent folder
for a folder mount. Automatic letters
are reserved from Z: down to D:. Explicit letters must be free. For a folder
target, enter or choose the existing **Parent folder** on a local NTFS drive,
then enter the **New folder name**. The parent must permit directory creation
and the target folder must not exist. **Tools > Preferences > Mounts** can
prefill the editable parent for new profiles. Existing profiles keep their
saved targets.
Folder mounts use fixed disk mode. Drive letters support fixed and network modes.
Run btClone normally, without administrator elevation, so drives appear in the
same session as Explorer. WinFsp and rclone must be installed separately.

Explorer uses the profile name when the drive is next mounted. Windows-incompatible
characters such as colons and slashes become spaces. The label fits within
32 UTF-8 bytes and falls back to `btClone` if the name has no usable text.
Explorer also shows the profile's WinFsp server name for network drives.

Profiles are saved independently of rclone's configuration. They refer to exact
configuration and remote UUIDs. Switching sources does not redirect a profile;
return to its original binding or explicitly edit the stopped profile. Deleting a
remote requires removal of its referencing profiles. Both unencrypted and encrypted
configurations work in place. Only encrypted configurations use the unlock helper.

VFS presets replace all visible VFS settings, including cache mode, read-only,
limits, intervals, buffer and read ahead. New profiles use **General purpose**.
When the selected rclone reports the default cache mode as **off**, the preset
that inherits rclone defaults appears as **No cache (not recommended)**.
The inherited cache-mode choice shows the reported default. Advanced settings
show the individual tuning values.
**General purpose** uses **full** to cache reads as well as writes, with a
soft size limit of 10,240 MiB (10 GiB). Enter `-1` for an unlimited maximum
cache size or for no minimum free-space reserve. Clear a numeric field to
restore the selected rclone's default. Inherited fields are empty when the
defaults cannot be read.
Conservative retains **writes** and Read-only retains **off**. Existing profiles
keep their saved cache mode. An older General purpose profile using writes
displays **Custom** until its settings match a current preset. On reopening,
the editor recognizes a preset when every saved VFS value matches it.
Other combinations display **Custom** and retain their individual values.
This also works for previously saved profiles without a database migration.
Manual VFS edits mark the form **Custom**; choosing **Custom** itself preserves
the current values. Cancel discards form changes. Saved changes apply on the
next launch. Full cache supports read ahead; other modes reject a nonzero read-ahead
value. Units are MiB and seconds. Cache limits are soft: open files and pending
uploads may exceed them. The root must satisfy the app's private local ACL-capable storage
policy; an empty value chooses application storage. Each configuration/profile has
its own cache hierarchy. Nonzero remote polling requires actual backend feature
support; unsupported or unknown support is refused. Use directory-cache duration
and **Refresh root directory** when polling is unavailable. This refresh is shallow.
VFS caching does not provide an offline synchronization engine.

The list and Details show measured state, aggregate upload counters, observation
time and safe diagnostic codes. With the VFS cache off, the upload count comes
from direct uploads reported by rclone. The write-back queue count is zero.
**Status** shows **Waiting to retry upload** or
**Retrying upload** when rclone's VFS queue confirms the retry and no other mount
fault takes precedence. **Upload progress**, to the right of
**Write-back**, shows a byte-weighted percentage since the last observed idle
state. It includes queued, running and successfully completed uploads. Adding
files can lower the percentage. The field shows **None** for unmounted profiles
and when rclone reports zero pending and running uploads. A new upload then
starts a new period. The percentage is accompanied by the combined current rate
of active uploads when available. Queued files contribute zero until uploading.
Unknown sizes or incomplete RC data can leave the percentage **Unknown** while
the rate is still available. The write-back counters remain available when a
large backlog exceeds the per-file queue response limit.
`Mounted` requires filesystem identity and an owned live process.
An unknown queue is not empty. RC failure leaves the mount owned and degrades the
status. Details contain no raw backend responses. **Open in Explorer** rechecks
readiness before opening the path. Enter opens Details; Delete confirms profile
deletion. Right-click, Shift+F10 and the Menu key expose the same actions.

The mount list context menu starts with **Add mount**. It shows **Cancel start**
and **Cancel unmount** only during the corresponding operation, until
cancellation is requested. **Mount** is available for a stopped profile when
the launch or resume prerequisites are met. **Unmount** requires an active owned
process. The row menu shows **Mount again**, **Refresh root directory**,
**VFS queue and capabilities**, **Forget directory metadata**, **Open in
Explorer**, and **Force stop** only when the latest observation confirms mount
readiness. Refresh and both VFS commands require RC access. Editing and ordinary
removal require a stopped profile without a retained run. **Resolve problem**
is enabled for a measured issue and during a status check for an owned mount.
For an ongoing check or a failed local rclone response, the dialog explains
the status and that rclone may still be writing or uploading data. Without a
selection, **Add mount** and any applicable cancellation command remain
available when their prerequisites are met.

Before **Unmount**, save and close files and applications using the mount.
btClone checks rclone for running uploads. Wait for them to finish, then retry.
Pending or failed uploads and unknown status appear in the mount details.
When pending or uncertain writes remain, btClone can unmount and retain the
cache and recovery record. **Mount again** opens the recovery review in this case.
**Force stop** is available for every mount process owned by btClone, including
during status checks, startup and unmount. Use the notification area or, once
readiness is confirmed, the row menu. After separate data-loss confirmation,
btClone stops that launch through Windows without waiting for the local rclone
interface or the application worker. Profiles appear before the login automount batch starts
its processes. The cache and recovery record are kept for a forced running
mount. **Details** and **Resolve problem** can show the last observation while a
check is in progress.

After the last clean unmount, btClone validates rclone's final configuration
and updates the visible remote list before another action continues. This
includes saved OAuth token changes; the same remote stays selected and Details
uses the current observation. A missing source, unavailable credential or unreadable configuration needs attention.

Rclone or Windows can hold cache files after an application closes them.
**Cache still in use** reports an open handle. **Cache handles could not be
checked** reports an uncertain probe. Status checks have a scan budget.
Unmount reads aggregate rclone counters without walking the cache or fetching
the per-file queue. Choose **Cancel unmount** before btClone sends the stop
request. For a batch stop, mounts already stopped stay stopped.

Mount details show the last measured counters after a stop. A successful stop
can leave writes waiting for recovery. Errors from earlier attempts can remain
in the failed count after a retry succeeds or a file is deleted during upload.
The count alone requires no user action. Metadata forgetting
still requires a verified clear write-back status. Rclone reads retained data when the mount starts.

**Force stop** terminates the owned mount process and can lose open or unuploaded
writes. It preserves all cache files and marks the launch uncertain. The profile
and retained run stay available for recovery.
Select the preserved profile and choose **Mount** to resume after an interruption.
btClone starts rclone with the selected configuration and the existing VFS cache.
This also applies to **Remount** and enabled login automount. The drive letter or
folder and cache are reserved for the owned process. Rclone decides how to upload
pending writes, which can overwrite changes at the storage location.

Select an unmounted profile and choose **Delete cache** in its context menu. Confirming permanently deletes all known local cache
files for the profile, including unuploaded changes. After successful deletion,
choose **Mount** to start the same profile with an empty cache. If a file is
locked, close the application using it and retry **Delete cache**. Cloud data
is preserved.

If recovery is impossible, select the inactive profile and choose **Resolve problem** in
its context menu, then **Force remove profile** in the dialog. The warning names the profile and
explains that unuploaded changes will be lost. Confirming permanently deletes
the profile's local cache files, including known previous locations, and
removes the profile and its recovery record. Cloud data is preserved. If
cleanup is interrupted or files are locked or unsafe to remove, the profile
remains available to retry removal. Once cleanup begins, the mount cannot be
resumed. If Windows still shows an occupied target, resolve that separately in
Windows or the program that owns it.

Recovery uses the reviewed current configuration. Rclone handles backend options,
credentials and token changes; btClone does not compare historical definitions,
tokens or executable fingerprints. A supported rclone update can be revalidated
and used with the existing profile and retained cache. A version/path/hash change
alone is no reason to reject recovery or ask you to rebuild a profile.

Older schema-v1/v2 launch records use the same launch path. Their
profile, target and cache are preserved; missing optional cache observations are
learned from rclone on resume. No manual database edits or missing-history
recovery procedure is required.

Where actual inner cache paths were observed, they must still refer to the
retained directories. A different namespace with zero counters cannot establish
that older writes completed. Actual missing/unreadable cache data, upload errors and unknown handle
state still need attention. No cache is deleted or moved as a shortcut. Previously
orphaned files whose marker was already cleared by the older bug require separate
investigation; missing payload cannot be reconstructed from a database record.

Preserve `mounts.sqlite3`, the original configuration and the cache. Do not delete
the database or cache as a repair. Automatic recovery uses the bounded, explicitly
enabled policy described above; unknown processes are never adopted.

Exit asks before stopping active mounts. Cancelling keeps them running. A running
upload keeps btClone open. Configuration changes require stopping mounts first,
since they may update tokens. After the last graceful stop, btClone reloads and
validates the final configuration, preserving refreshed tokens and stable UUIDs
for the next startup. Source/protection changes and missing credentials retain
their existing recovery requirements. See [desktop integration](adr/0008-desktop-integration.md)
for login startup, automount and tray behavior.
