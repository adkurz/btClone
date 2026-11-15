# Scheduling and portable upgrades

Select a transfer profile, then **Transfer > Schedule** (also right-click,
Shift+F10 or Menu key). Enable one trigger:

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
pending events. Restart discards pending events. Missed time periods cause at most
one run. Spring clock gaps are skipped; repeated autumn times run once.
Windows supplies the yearly rules, including its setting for disabled daylight
saving time. Changes to the Windows time zone or DST setting recalculate the next
future daily deadline on the next idle dispatch (also after restart), without
launching an overdue deadline from the previous settings. Existing schedules
retain their entered `HH:MM`, profile, state and automatic-execution consent;
the retired zone and UTC deadline are replaced the same way. Interval, login and
success-event triggers keep their existing semantics.

If the Windows clock is corrected backwards and a schedule is enabled/saved
again, its next deadline can match an occurrence already in history. At that
deadline, interval/daily schedules skip the consumed occurrence and persist the
next future deadline from the current dispatch check. No duplicate preview or
transfer starts and history remains intact. The corrected deadline survives
restart. Busy work defers this correction; login/event deduplication is unchanged.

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

Fresh previews and source/path/credential checks happen in the background and
require no user approval. Without the option, a successful preview pauses for
**Review and start**. Only errors, interruptions or invalidated source/profile
settings require intervention for an automatic schedule. Old schedules retain
their trigger and profile, but the former additions-only consent does not enable
the broader option: select it explicitly once in the editor.
An open dialog temporarily defers automatic execution; closing it resumes the
pending validated preview without a new confirmation. Expired or invalidated
previews remain errors rather than permission to use stale data.

Cancelling a manual transfer review releases its internal start authority on the
worker; enabled schedules can then continue without restarting btClone. This
also applies to Escape/window close and declined mount consent. An expired
manual review cannot indefinitely block idle scheduling. A fresh manual review
still defers schedules, and a deferred automatic preview retains its existing
expiry and safety checks. Cancelling grants no transfer start and preserves
preview/history details for reading.

Changed profiles/sources, missing credentials and failures pause the
schedule. Correct the problem, reopen Schedule and explicitly enable it. The
original configuration stays bound; another same-named remote cannot redirect it.
Explicit protection conversion takes effect at next execution. Plaintext needs no
unlock store; encrypted failures require recovery, never a plaintext fallback.

Automatic consent also binds the settings of every source, destination and backup
remote, including nested aliases and other supported wrappers. A changed target,
account grant, key or dependency setting pauses before automatic execution.
Review those remote settings, then explicitly enable and save the schedule again.
Existing automatic schedules need this approval once after the upgrade; their
profiles, rules and history are retained. Disabling still needs no configuration
or credential access.

Saving timing changes to an already enabled automatic plan checks its existing
authority first. If remote settings changed, Save pauses the plan and clears
Enable in the editor. Review the settings, then deliberately enable and save
again; changing an interval alone cannot authorize a changed target.

Only the approved configuration file revision is persisted. Session-only evidence
allows equivalent access-token/expiry renewal under the same refresh grant,
unrelated edits and explicit protection conversion to retain consent. The next
validated dispatch/transition records that equivalent revision. After restart,
an unchanged approved revision can restore this evidence. A changed revision
without prior session evidence requires reapproval, including an external benign
edit that was not checked before exit. Definitions, passwords, token fingerprints
and comparison keys are never copied into the schedule database.

The Schedule column shows enabled/disabled/paused. Open Schedule for next due time
and latest occurrence history. Transfer history retains measured results/errors.
Interrupted/uncertain runs never retry automatically. If storage fails around an
active child, supervision/cancellation retain ownership and dispatch suspends.
Resolve storage and restart after the child stops, then re-enable deliberately.
Terminal history and its required schedule pause are saved in one transaction.
If validation after a successful transfer finds a changed remote or another
problem with future execution, the occurrence keeps its successful result
and can trigger dependent schedules. The original schedule is paused and
its saved status shows the reason. Each dependent schedule still validates
its own profile and configuration before it can run.
A failed write or interruption before that transaction commits retains unfinished
intent, which restart marks interrupted and pauses instead of starting another
unattended run. The original transfer result remains in transfer history.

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

For a live mount, **Mount > VFS queue and capabilities** shows actual uploads,
cache use and supported operations. Unknown is not zero. Queue names stay out of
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
