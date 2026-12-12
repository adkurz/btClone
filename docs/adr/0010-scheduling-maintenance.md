# 0010: Durable schedules, VFS diagnostics and portable upgrades

### Scheduled execution

An enabled automatic schedule runs its operation directly using current
definitions from the same selected configuration. Preview-only schedules
still run dry-runs. Durable occurrence claims remain. This supersedes the
earlier approved revision, semantic signature and automatic preview gate
below. A schedule already paused keeps its saved state.

Date: 2026-10-27. Current verification: [Testing](../TESTING.md).

## Scheduling authority

Use the existing single application worker, `TransferService` and real adapters.
No second engine, Windows scheduled task or shell is introduced. The application
must run, including in the tray. One schedule per profile supports interval,
daily local Windows wall time, Windows login or newly successful real-transfer
events.
Events never come from scanning old history. One coalescing event slot per
schedule supports bounded serial fan-out; cycles/self-dependencies are rejected.
Pending event slots are discarded on restart. Missed time periods produce one
fresh preview, with the next interval measured from dispatch. Daily earliest-UTC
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

Nonsecret `schedules.sqlite3` contains exact profile snapshots, public source UUID,
path/cwd/location context, trigger rules, UTC deadlines, safe issues and occurrence
identities. It contains no definitions, passwords or copied credentials. An
IMMEDIATE transaction advances the cursor and inserts a unique occurrence before
even a dry-run child. A partial unique index admits one active occurrence; the
transfer service independently excludes manual overlap. Busy jobs defer time
work. Event slots coalesce bursts rather than creating an unbounded queue.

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
its authority. Scheduled previews also run alongside mounts. A review-only
schedule records the preview in history for inspection.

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

### Automatic execution clarification — 2026-10-27

The user explicitly replaced additions-only consent with **Run transfers
without confirmation**. Enabling that option authorizes the exact saved
COPY/MOVE/SYNC profile, including overwrites, source removals and destination
cleanup, and permits execution alongside live mounts. The native EN/DE checkbox
and concise adjacent note explain the effects and recommend avoiding concurrent
edits. The worker retains real previews, complete catalog validation and final
source/executable/identity/reservation checks in the background. No successful
automatic occurrence requires a new human review. Errors, interruptions and
invalidated profiles/sources pause; uncertain runs never retry automatically.
Without the option, successful previews still pause for manual review.
Modal workflows can defer scheduled dispatch until the dialog closes.

Persist `automatic_run` separately from the retired `automatic_copy` flag.
Reading legacy payloads preserves profile, trigger and history, but grants no
broader authority: the new checkbox starts unchecked. The next deliberate Save
writes the new field through the existing database transaction. Unknown or
invalid legacy flag types remain storage errors. A changed profile resets the
authorization in the editor. Source bindings and credential policies are unchanged.
Automatic execution uses the ordinary execute path with the schedule's explicit
confirmation and mount consent; it does not use `--ignore-existing` or bypass
profile filters, backups or deletion limits. Manual per-start consent is unchanged.

The unused additions-only execution path was removed on 2026-11-08. Launch APIs
no longer accept that mode and argument construction never emits
`--ignore-existing`. The validated `TransferRun.additions_only` field and its
English/German history explanation remain solely to preserve old records,
including interrupted-run recovery. Missing fields still default to false;
reading old history neither rewrites it nor grants execution authority.

### Approved remote dependencies — 2026-10-28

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
still use the existing dialogs. Transfer completion uses status and a native tray balloon.
Mount balloons cover verified readiness, safe unmount and new observed or
operation-reported problems. They leave keyboard focus in place. A blocked
unmount, unexpected process exit or retained recovery state is a problem;
cancellation is skipped. Mounts and Activity retain the measured status and safe
diagnostics. Where the notification icon is installed, each mount message type
uses the same monotonic 30-second cooldown as transfer completion. Repeated
observations and notifications skipped during the cooldown are never queued.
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
