# 0010: Durable schedules, VFS diagnostics and portable upgrades

### Scheduled jobs in the transfer queue

Represent each due trigger with one transient row. Reconcile against current
schedule state before dispatch. Preserve the order of existing rows and append
new due jobs. Filter these rows out of manual persistence so a withdrawn
schedule cannot survive as a separately authorized manual copy. At launch,
link the real run ID to its occurrence and queue row. Keep cancellation and
completion bound to that ID. On restart recover claims before deriving rows.
Manual jobs retain their relative order. The schedule store determines
whether a trigger still applies, including the existing login, event and
clock-recovery rules.

### Scheduled execution

Enabling a schedule authorizes direct execution when due using the current
definitions from the same selected configuration. Previews are manual.
Durable occurrence claims remain. This supersedes the earlier approved
revision, semantic signature and automatic preview gate below.

Date: 2026-10-27. Current verification: [Testing](../TESTING.md).

## Scheduling authority

Use the existing single application worker, `TransferService` and real adapters.
No second engine, Windows scheduled task or shell is introduced. The application
must run, including in the tray. One schedule per profile supports interval,
daily local Windows wall time, Windows login or newly successful real-transfer
events.
Events never come from scanning old history. Before accepting a success,
compare the completed run with the saved predecessor, ignoring only its
display name. Queued snapshots can outlive profile edits and must never
replace a pending success with one from obsolete settings.
One coalescing event slot per schedule supports bounded fan-out. Cycles
and self-dependencies are rejected.
Pending event slots are discarded on restart. Missed time periods produce one
run, with the next interval measured from dispatch. Daily earliest-UTC
candidates run repeated clock times once; nonexistent spring times are skipped.
Windows provides yearly rules through GetDynamicTimeZoneInformation,
GetTimeZoneInformationForYear and native UTC-to-local conversions. No IANA
mapping or Python/environment TZ cache chooses schedule rules. Disabled dynamic
DST uses the supplied fixed transition dates (zero dates mean no DST). The locked
tzdata dependency remains for validating legacy IANA payloads.

The 2026-10-27 local-time clarification removes the zone input. Persist a hash
of the Windows rule snapshot beside UTC deadlines. At idle dispatch, a changed
snapshot rebases each enabled daily schedule to its next future local occurrence,
including after restart. Legacy zone payloads retain HH:MM/profile/state/consent
but discard the retired zone and deadline; the next idle dispatch writes the new
format. No stale deadline is dispatched during rebasing. History and durable UTC
claim identities remain intact. Interval/login/event semantics are unchanged.
Native API failures prevent dispatch with a localized clock-settings error; there
is no UTC fallback. All rule reads occur on the worker.
API contracts: [yearly rules](https://learn.microsoft.com/en-us/windows/win32/api/timezoneapi/nf-timezoneapi-gettimezoneinformationforyear),
[dynamic settings and disabled DST](https://learn.microsoft.com/en-us/windows/win32/api/timezoneapi/ns-timezoneapi-dynamic_time_zone_information).

Login pairs the Windows token AuthenticationId with measured WMI boot identity:
a token LUID may repeat after reboot. Logoff/login changes the pair, application
restart does not. Missing evidence disables only login scheduling, records an
actionable Activity issue and keeps the normal supervisor available.
Only `--login` enables this trigger. The optional per-user shortcut created
by Setup passes this argument. The existing
primary-instance guard excludes a second supervisor; a login launch while one is
already running conservatively skips login work until the next login.

On activation, persist the current logon identity in the optional
`deferred_login` field with the schedule. A normal launch reads that identity
on the worker only when enabling a login trigger. This read grants no dispatch
authority. If it fails, leave the previous schedule intact. An unchanged
enabled login trigger keeps its stored identity so a busy worker can still
dispatch pending work. A profile edit, disable or trigger change ends that
eligibility. Re-enabling records the session again. A matching identity skips
dispatch before claiming an occurrence, even on a second `--login` launch.
Older schedules without this field retain their existing login eligibility.
The occurrence key still prevents duplicate runs after dispatch.

Nonsecret `schedules.sqlite3` contains exact profile snapshots, public source UUID,
path/cwd/location context, trigger rules, UTC deadlines, safe issues and occurrence
identities. It contains no definitions, passwords or copied credentials. An
IMMEDIATE transaction advances the cursor and inserts a unique occurrence before
starting the transfer. Schema 3 replaces the global active index with a
per-schedule unique index after backing up the old database. The claim
transaction also bounds the active count. The worker checks capacity and
conflicts against manual and scheduled jobs before claiming. Each run ID
retires its own occurrence. Recovery pauses every interrupted schedule.
A success arriving while its dependent schedule runs can update the single
pending event slot without changing the existing launch authority.

Profile duplication inserts a new UUID and its optional disabled schedule
in one SQLite transaction. The worker attaches the verified transfer database
to the schedule connection and checks the source profile against the editor's
snapshot. The new schedule uses the validated binding and edited profile.
Only trigger settings carry over. Approval, occurrence claims, deadlines,
pending events and history remain scoped to the original UUID.

The IMMEDIATE claim transaction first verifies the unchanged enabled schedule
and excludes overlapping occurrences. It then records each new time claim with
the active occurrence and next deadline. The exact UTC key survives history
pruning in `time_claims` for the life of the schedule. Profile removal deletes
its keys and preserves occurrence history. The v1 migration backs up the database
and collects the time keys still present for existing schedules.

If a backwards clock correction and explicit Save regenerate a consumed
interval or daily key, the transaction advances only `next_at`. It validates
the terminal identity if history is present and requires the old deadline to be
due and the new deadline to be in the future. A rejected write or commit rolls
back the transaction, allowing the next idle tick to retry.

The 2026-10-28 manual-review correction releases a discarded run's authority on
the serialized worker before re-enabling manual actions. Match the run UUID so a
delayed dismissal cannot revoke a newer review. Preview catalogs and durable
history stay readable; dismissal grants no execution. Cancel/Escape/close,
abandoned progress and declined/failed start checks release their own authority.
An open manual review defers scheduling in the UI. Dismissing the review releases
its authority.

An edit revokes the enabled schedule's authority before the profile write,
using the schedule database's existing idle-claim check. If the pause cannot be
saved, the profile write is blocked. If the profile write fails after a
successful pause, the schedule remains paused. Startup and idle dispatch
reconcile older mismatched profiles, and dispatch rechecks the saved profile
after claiming before it can launch.

No expiring lease replays uncertain work. Startup marks unfinished intent
Interrupted and pauses its schedule. Failures, source/profile changes
and missing credentials also pause. Explicit re-enablement prepares a new deadline.
The 2026-10-28 atomic-completion correction records terminal history, releases
the active claim and persists every required pause in one IMMEDIATE transaction.
Every non-success result pauses; a suspended supervisor also pauses successful
completion with the existing storage issue. Read the current schedule within the
transaction to preserve refreshed remote approval and its current rules.
If post-run approval validation reports an issue after a measured success,
commit the successful occurrence and pause its schedule in that transaction.
The issue belongs to the schedule and the successful run still provides its
ordinary event to dependent schedules, which validate their own authority.
A write, history-prune or commit failure rolls back the complete transition,
retaining active intent for startup recovery. If writing a success fails,
suspend dispatch and keep that intent. If failure persistence also fails,
suspend dispatch without discarding the in-memory occurrence or live process ownership.
If storage fails around a live child, retain process ownership and suspend dispatch.
Observe/cancel the child, resolve storage and restart. Successful/review history
is bounded; unresolved failures and login deduplication records are retained.
History reads are limited to 200 rows and schedules to 128.

If starting a child fails after it came under transfer supervision, retain the
exact run ID in the active occurrence. Wait for observed process exit and pipe
drain before recording the failure and pausing that schedule. Once the terminal
transaction releases the claim, unrelated schedules can run. A storage failure
still suspends dispatch.

If writing a completed run's success event fails, the transfer worker retains
the result for the next poll. A partial fan-out can resume because each schedule
deduplicates by run ID before saving the event and claiming execution. A new
transfer cannot replace the pending result while delivery is outstanding.

Removing a profile revokes/removes its idle trigger metadata, retaining occurrence
history. Startup/idle/Save reconciliation removes orphan triggers after partial
cross-database deletion, preventing execution and lifetime quota exhaustion. An
unreadable profile store raises instead of being treated as empty. A deleted
event predecessor pauses dependent schedules; the editor requires a new explicit
selection rather than choosing another predecessor silently.

Every start verifies the bound UUID/path/cwd/location inputs and exact profile,
then uses existing executable, remote UUID/graph, physical-link/overlap/trust,
revision, native reservation and local-root checks. Changed defaults never redirect
jobs. Current verified protection/credentials are resolved at execution, allowing
explicit conversions without pinning an obsolete generation. Plaintext remains
credential-free. Serialization excludes configuration transactions; native modal
workflows defer dispatch. All I/O stays on the worker.

### Enabling a schedule — 2026-12-17

The single **Enable this schedule** checkbox authorizes the saved transfer.
The adjacent warning explains overwrites, moves, deletions and execution
alongside mounts. Dispatch always uses the ordinary direct start path.
Profile filters, backups and deletion limits apply. Bisync initialization
and resync remain manual.

For an existing schedule, offer a changed source, working directory or
location context only for the same configuration UUID and path, using the
same case comparison as configuration identity lookup. The editor uses the
ready, adopted configuration shown in the main window. An inspection preview
cannot supply a replacement. Present the proposed source and paths in the
selectable status and leave the checkbox clear even for an enabled schedule.
Cancel preserves the original schedule. Disabling retains its saved binding.
Enabling checks the proposed binding against the freshly verified active
selection on the worker, resets pending triggers and defers login work until
the next sign-in. Dispatch only checks the saved binding and pauses on mismatch.

The on-disk boolean `automatic_run` mirrors the enabled state. It is no longer
an independent setting. When reading older enabled schedules, require explicit
full-transfer consent. A false or absent flag or a legacy `automatic_copy`
field pauses the schedule and clears pending triggers. Startup persists the
pause during recovery. Keep trigger settings, history and existing inactive
states. Invalid flag types remain storage errors. Explicit re-enablement
sets a fresh deadline. Legacy preview and review history stays readable.

The unused additions-only execution path was removed on 2026-11-08. Launch APIs
no longer accept that mode and argument construction never emits
`--ignore-existing`. The validated `TransferRun.additions_only` field and its
English/German history explanation remain solely to preserve old records,
including interrupted-run recovery. Missing fields still default to false;
reading old history neither rewrites it nor grants execution authority.

### Approved remote dependencies — 2026-10-28 (superseded)

Persist an additive `approval_revision` containing the already-public
configuration observation SHA-256. Deliberate automatic Save performs the real
transfer preflight and captures its complete selected source/destination/backup
dependency chains using the existing randomly keyed, session-only
`LiveConfiguration` comparison. Publish this new evidence only after Save commits.
No definitions, passwords, token/definition fingerprints or comparison keys are
persisted; the existing configuration and plaintext/keyring policies remain.
Saving timing-only edits to an enabled automatic plan first checks its existing
authority. A mismatch pauses and returns the actionable issue rather than
recapturing changed definitions. The editor clears Enable on that issue, requiring
deliberate re-enablement before a new approval can be saved.

Before a scheduled preview, before automatic execution and after a successful
actual run, require compatible selected dependencies. Keep access-token/expiry
renewal under the same refresh grant and unrelated edits compatible. Reuse the
current verified binding/protection. CAS-update only the equivalent revision in
its own database transaction, including with an active occurrence; this grants
no rule, state, cursor or consent change. A post-run approval issue pauses future
execution while the measured successful occurrence remains successful.

An unchanged approved file revision can bootstrap fresh in-memory evidence after
restart. A changed revision without that earlier evidence cannot prove unchanged
semantics: pause and require explicit reapproval, even for an unobserved benign
external edit. Existing automatic schedules without revision evidence pause on
reconciliation and need one explicit enable/Save. Preserve their rules, profile,
consent checkbox and history. Revocation remains configuration/credential-free.
Prune session evidence with schedule reconciliation; at most 128 entries remain.
The EN/DE selectable issue explains remote review and deliberate re-enablement.

## VFS and notifications

Read authenticated `rc/list`, `vfs/queue`, `vfs/stats` and `operations/fsinfo` from
the owned mount through its bounded client. Validate names/counters/rates and
whitelist public capabilities. Missing data, including cache-off's empty object,
is Unknown, never a synthesized empty queue. Queue names appear only in requested
selectable details; they are ephemeral, unlogged and absent from SQLite/exports.

Supported `vfs/forget` forgets directory metadata only, after explicit closed-writer
consent and fresh verified ready/clear writes. It never deletes disk-cache contents,
uploads or backend files. Existing nonrecursive root refresh remains. Unknown,
failed or pending writes block forgetting. No purge or arbitrary RC is exposed.
API contract reference: [official rclone RC documentation](https://rclone.org/rc/).

The transfer profile context menu exposes Schedule, with persistent labels,
validation, pending-save exclusion, cancellation without writes and selectable
history. The table exposes schedule state without modals. The mount context menu exposes VFS
diagnosis/forget; Tools exposes dependency detection and existing-rclone selection.
Mounts and transfers share the saved notification preference. Choose errors
(default), completion and errors, or quiet (status/history only). Quiet suppresses
automated transfer modals and mount balloons. Explicit validation and consent
still use the existing dialogs. With completion notifications enabled, send
one native tray balloon per successful direct run and one summary per queue
batch. Track recent run IDs to ignore repeated polls, including those from
nested dialogs. Use changes in queue result totals to identify new summaries.
Neither kind of notification starts a cooldown for subsequent results.

Mount balloons cover verified readiness, safe unmount and new observed or
operation-reported problems. They leave keyboard focus in place. A blocked
unmount, unexpected process exit or retained recovery state is a problem;
cancellation is skipped. Mounts and Activity retain the measured status and safe
diagnostics. Where the notification icon is installed, apply the monotonic
30-second cooldown separately for each mount profile UUID and message type.
This keeps simultaneous login mounts and rapid manual starts independent.
Messages without a single profile, such as a failed status read, have their own
cooldown per type. Repeated observations and notifications skipped during the
cooldown are never queued by btClone.
English and German texts ship together.

## Maintenance and portable upgrades

Dependency installation, updates, repair and maintenance/rollback were removed
from product scope on 2026-10-27; see ADR 0002. Only detection, rechecking and
explicit existing-executable selection remain. Existing binaries, journals and
staging are preserved; installation work is never resumed.

Setup upgrades update the existing installation after the user fully exits
btClone. Uninstall removes the installed files and shortcuts and keeps user
data by default. After an explicit affirmative answer, the packaged helper
removes owned current-user data before removing the program. It deletes offline
VFS caches even when they contain retained uploads. Existing profile/run records
and new persistent custom cache locations identify individual profile leaves
after edits and removals. The helper validates Windows directory handles and
preserves external configurations and unrelated paths. The installer stops if
cleanup fails and keeps the program available for another attempt.

Portable upgrade uses a new folder. Both deployment modes use existing
state/config/cache locations and preserve stable identities. Only preferences
migrate: an original recovery backup
precedes additive v1–v4 to v5 notification schema changes. Config/remote/mount/
transfer stores are not rewritten. Never overlay a running package or restore
stale databases over independently newer config/cloud activity. Keep passwords
needed by recovery.
