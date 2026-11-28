# Scheduling and portable upgrades

Select a transfer profile and choose **Schedule** in its context menu.
The menu opens with right-click, Shift+F10 or the Menu key. Enable one trigger.

- Interval: one minute to one year, measured from actual dispatch.
- Daily: `HH:MM` in the local Windows time zone. There is no separate zone setting.
- Windows login: select **Start btClone automatically when I sign in** in btClone Setup.
- After successful transfer: another saved profile; only newly completed real
  transfers trigger it, never previews or old history.

The editor's **Schedule information** field explains only the selected trigger.
Changing the trigger or automatic-execution checkbox updates the selectable
English/German text immediately without moving keyboard focus. Common runtime
and recovery guidance remains available for every trigger.

btClone must stay running, including in the tray. Exit stops scheduling; no Windows
task/service runs jobs afterward. Busy time triggers wait. Event fan-out is serial,
with one coalescing slot per schedule: the latest pending event replaces earlier
pending events. If a temporary storage error interrupts event delivery, btClone
tries again on its next status check without repeating the completed transfer.
Restart discards pending events. Missed time periods cause at most
one run. Spring clock gaps are skipped; repeated autumn times run once.
Windows supplies the yearly rules, including its setting for disabled daylight
saving time. Changes to the Windows time zone or DST setting recalculate the next
future daily deadline on the next idle dispatch (also after restart), without
launching an overdue deadline from the previous settings. Existing schedules
retain their entered `HH:MM`, profile, state and automatic-execution consent;
the retired zone and UTC deadline are replaced the same way. Interval, login and
success-event triggers keep their existing semantics.

If the Windows clock is corrected backwards and a schedule is saved again,
its next deadline can match a previously claimed interval or daily occurrence.
btClone skips that occurrence and saves the next future deadline. The protection
survives restarts and history pruning. Busy work defers the check.

Time claims are kept until the transfer profile is removed. When upgrading
an existing database, btClone creates a recovery backup and carries over the
time claims still present in its occurrence history.

Enable **Run transfers automatically without confirmation** to run the saved
profile unattended. This covers COPY with overwrites, MOVE with removal from the
source, SYNC with deletion of extra destination files, and BISYNC with changes
and deletions on both sides. Bisync initialization/resync is a separate manual
one-time operation; schedules never choose it automatically. See [Bisync](BISYNC.md).
The editor shows the
saved profile and a short explanation of these effects. The option also permits
execution while mounts run; avoid concurrent edits through mounts or other apps.
Profile filters, backups and deletion limits still apply. Existing destination
files are updated normally; automatic jobs no longer use `--ignore-existing`.

At the due time, an automatic schedule runs its saved profile using the
selected configuration's current settings. Editing the file, renewing tokens
or restarting btClone requires no new schedule approval. An open dialog or an
active transfer can defer dispatch. Missing sources, unavailable credentials
and failed runs are recorded in the occurrence history. A paused schedule
retains its saved state until enabled again. Disabling a schedule requires
only access to btClone's schedule database.

Saving a change to a transfer profile pauses its enabled schedule and clears
automatic execution and pending triggers. The schedule keeps its trigger
settings and run history. To resume, open **Schedule** from the context menu of
the profile you already saved. Review it on the **Profile** tab. On
**Settings**, select **Enable this schedule** and confirm with **OK**. For
unattended runs, also select **Run transfers automatically without
confirmation** before confirming.

At startup and before dispatch, btClone also pauses enabled schedules that still
refer to an older version of their profile.

Without automatic execution, the scheduler runs a dry-run. Use Transfer
history to inspect the report. To perform the transfer, select the profile
and choose **Run now** or **Review and start**.

The Schedule column shows enabled/disabled/paused. Open Schedule for next due time
and latest occurrence history. Transfer history retains measured results/errors.
Interrupted/uncertain runs never retry automatically. If storage fails around an
active child, supervision/cancellation retain ownership and dispatch suspends.
Resolve storage and restart after the child stops, then re-enable deliberately.
Terminal history and its required schedule pause are saved in one transaction.


**Preferences > Notifications for mounts and transfers** offers errors (default), completion and
errors, or quiet. Quiet keeps status/history without automated failure dialogs
or completion balloons. User-requested errors and confirmations stay actionable.
Completion balloons are limited to one per 30 seconds; results remain in history.

Removing a transfer profile also revokes its schedule while preserving occurrence
and transfer history. Interrupted metadata cleanup is reconciled on startup or
the next idle dispatch. Removing an event's preceding profile pauses that event
schedule; choose a new predecessor explicitly. An unavailable former predecessor
is never silently replaced by the first profile in the dropdown. Next due times
in the editor are shown in local Windows time.
Disabling preserves the last saved rules and ignores edited trigger fields, so
invalid draft input or a missing predecessor cannot prevent revoking automation.

## VFS diagnosis

For a live mount, **VFS queue and capabilities** in the profile's context menu
shows actual uploads, cache use and supported operations. Unknown is not zero. Queue names stay out of
Activity. **Forget directory metadata** forgets listings, after closed-writer
consent and fresh clear-write evidence. Pending/failed/unknown writes block it.
File contents, disk cache and uploads remain. Existing **Refresh root directory**
performs a nonrecursive refresh. Neither action provides offline synchronization.

## External dependency detection

Dependency installation and maintenance were removed on 2026-10-27.
**Tools > Installations** only detects dependencies, selects a detected rclone,
browses for an existing executable and checks again. Install/update/repair rclone
and WinFsp outside btClone, then recheck. Existing binaries, configurations,
credentials, caches and old installation/maintenance journals are preserved;
legacy runs are never resumed. To use a previous existing rclone, select its
executable through the ordinary validated selection flow after stopping workloads.

## Upgrading an existing portable copy

Portable ZIP builds are temporarily disabled. These steps apply when you
already have a newer portable archive.

1. Cancel/finish transfers and safely unmount. Retain interrupted-write caches,
   backups and the existing portable folder. Exit btClone.
2. Check the new ZIP's SHA-256 and extract into a **new** directory. Keep all of
   `btClone`, including `_internal`. Never overlay a running copy.
3. Start as the same unelevated Windows user. Existing state, source paths,
   profiles and credential references remain in their established locations.
   Settings migration first creates a private original-state database backup.
4. Review configuration, profiles and recovery.
5. Keep the old folder and backups for rollback. Application downgrade needs
   schema review and a consistent complete backup after stopping writers. Never
   replace newer independent config/cloud state with stale database metadata;
   retain password generations and caches needed for recovery.

Another Windows user/computer must register the existing encrypted password in
their local vault. Plaintext needs no unlock credential. The ZIP contains no
rclone/WinFsp, user databases/configs or saved credentials.
