# Scheduling

Select a transfer profile and choose **Schedule** in its context menu.
The menu opens with right-click, Shift+F10 or the Menu key. Enable one trigger.

- Interval: one minute to one year, measured from actual dispatch.
- Daily: `HH:MM` in the local Windows time zone. There is no separate zone setting.
- Windows login: select **Start btClone automatically when I sign in** in btClone Setup.
  New or re-enabled login schedules first run at the next Windows sign-in.
  Switching to this trigger also takes effect at the next sign-in. Restarting
  btClone in the same session preserves that decision.
- After successful transfer: a new successful run must match the selected
  predecessor's saved settings when it finishes. Renaming that profile alone
  does not affect the trigger. Previews and old history never trigger it.

The editor shows the fields and timing information for the selected trigger.
The warning about unattended execution appears next to **Enable this schedule**.

btClone must stay running, including in the tray. Exit stops scheduling; no Windows
task/service runs jobs afterward. Busy time triggers wait. Event fan-out uses the configured queue capacity,
with one coalescing slot per schedule: the latest pending event replaces earlier
pending events. If a temporary storage error interrupts event delivery, btClone
tries again on its next status check without repeating the completed transfer.
While the queue is paused after a storage error, btClone still records
successful completions. Due schedules wait until **Resume queue** succeeds.
Restart discards pending events. Missed time periods cause at most
one run. Spring clock gaps are skipped; repeated autumn times run once.
Windows supplies the yearly rules, including its setting for disabled daylight
saving time. Changes to the Windows time zone or DST setting recalculate the next
future daily deadline on the next idle dispatch (also after restart), without
launching an overdue deadline from the previous settings. Existing schedules
retain their entered `HH:MM`, profile, and state.
The retired zone and UTC deadline are replaced the same way. Interval, login and
success-event triggers keep their existing semantics.

If the Windows clock is corrected backwards and a schedule is saved again,
its next deadline can match a previously claimed interval or daily occurrence.
btClone skips that occurrence and saves the next future deadline. The protection
survives restarts and history pruning. Busy work defers the check.

Time claims are kept until the transfer profile is removed. When upgrading
an existing database, btClone creates a recovery backup and carries over the
time claims still present in its occurrence history.

Enabling a schedule runs the saved profile unattended when due.
This covers COPY with overwrites, MOVE with removal from the
source, SYNC with deletion of extra destination files, and BISYNC with changes
and deletions on both sides. Bisync initialization/resync is a separate manual
one-time operation; schedules never choose it automatically. See [Bisync](BISYNC.md).
Use the **Profile** tab to review the saved settings. Transfers can run while
mounts are active. Avoid concurrent edits through mounts or other apps.
Profile filters, backups and deletion limits still apply. Existing destination
files are updated normally; automatic jobs no longer use `--ignore-existing`.

At the due time, an enabled schedule runs its saved profile using the
selected configuration's current settings. Editing the file, renewing tokens
or restarting btClone requires no new schedule approval. An open dialog or an
active transfer can defer dispatch. Missing sources, unavailable credentials
and failed runs are recorded in the occurrence history. A paused schedule
retains its saved state until enabled again. Disabling a schedule requires
only access to btClone's schedule database.

If you select the same configuration file another way, open **Schedule**
and check the proposed source, path and working directory. Select **Enable
this schedule with the current configuration source** and confirm with **OK**.
This keeps the trigger settings and history. Cancel leaves the saved schedule
unchanged. A due run pauses if the selected source still differs.

Saving a change to a transfer profile pauses its enabled schedule and clears
pending triggers. The schedule keeps its trigger
settings and run history. To resume, open **Schedule** from the context menu of
the profile you already saved. Review it on the **Profile** tab. On
**Settings**, select **Enable this schedule** and confirm with **OK**.

At startup and before dispatch, btClone also pauses enabled schedules that still
refer to an older version of their profile.

On upgrade, btClone pauses enabled preview-only schedules and older schedules
that allowed only additions. Trigger settings and history are retained. Review
and re-enable these schedules to authorize direct execution. To preview
changes manually, choose **Show preview** on the profile.

The Schedule column shows enabled/disabled/paused. Open Schedule for the next due
time and the latest 200 retained occurrences of that schedule. Transfer history
retains measured results/errors.
Interrupted/uncertain runs never retry automatically. If storage fails around an
active child, supervision/cancellation retain ownership and dispatch suspends.
Resolve storage and restart after the child stops, then re-enable deliberately.
Terminal history and its required schedule pause are saved in one transaction.


**Preferences > Notifications for mounts and transfers** offers errors (default), completion and
errors, or quiet. Quiet keeps status/history without automated failure dialogs
or completion balloons. User-requested errors and confirmations stay actionable.
With **Completion and errors**, btClone sends one notification for each
successful direct transfer and one summary for each completed queue batch.
This includes consecutive direct runs of the same profile. Results remain
in history.

Mount notifications use a separate 30-second limit for each profile
and message type, so mounts that become ready together can each be announced.

Removing a transfer profile also revokes its schedule while preserving occurrence
and transfer history. Interrupted metadata cleanup is reconciled on startup or
the next idle dispatch. Removing an event's preceding profile pauses that event
schedule; choose a new predecessor explicitly. An unavailable former predecessor
is never silently replaced by the first profile in the dropdown. Next due times
in the editor are shown in local Windows time.
Disabling preserves the last saved rules and ignores edited trigger fields, so
invalid draft input or a missing predecessor cannot prevent revoking automation.

## Shared transfer queue

The Trigger column identifies each due schedule. Waiting rows are derived
from enabled schedules, including while other transfers run. Each schedule
can own only one active occurrence. Independent schedules can run together.
Neither observation nor reordering consumes a deadline. An explicit queue
pause keeps triggers pending under the usual coalescing rules. The scheduler
checks the current clock, profile, configuration and durable claim at dispatch.
Disabling a schedule or changing its profile revokes its waiting row.
Clearing manual jobs does not revoke schedules. An ordinary manual restart
pause leaves authorized schedules enabled.

**Show queue**, **Pause queue** and **Resume queue** are also available
from the notification area. The tooltip reports counts without file or
profile names. Queued runs share one summary when the runnable batch ends.
Quiet mode suppresses balloons and automatic dialogs. Errors-only mode
omits successful summaries. Results remain in transfer history.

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
