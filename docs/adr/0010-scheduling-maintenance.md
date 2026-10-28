# 0010: Durable schedules and side-by-side dependency maintenance

Date: 2026-10-27. Evidence: [Phase 10](../PHASE10_VALIDATION.md).

The user accepted the preceding phase and authorized Phase 10. Individual earlier
deferred release scenarios are not inferred to have passed. The candidate is
1.0.0rc1; the first accepted 1.0 release requires current final-build acceptance.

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
Only `--login` enables this trigger. The existing
primary-instance guard excludes a second supervisor; a login launch while one is
already running conservatively skips login work until the next login.

Private `schedules.sqlite3` contains exact profile snapshots, public source UUID,
path/cwd/location context, trigger rules, UTC deadlines, safe issues and occurrence
identities. It contains no definitions, passwords or copied credentials. An
IMMEDIATE transaction advances the cursor and inserts a unique occurrence before
even a dry-run child. A partial unique index admits one active occurrence; the
transfer service independently excludes manual overlap. Busy jobs defer time
work. Event slots coalesce bursts rather than creating an unbounded queue.

The 2026-10-28 manual-review correction releases a discarded run's authority on
the serialized worker before re-enabling manual actions. Match the run UUID so a
delayed dismissal cannot revoke a newer review. Preview catalogs and durable
history stay readable; dismissal grants no execution. Cancel/Escape/close,
abandoned progress and declined/failed start checks release their own authority.
Before idle dispatch, expire stale manual authority. An unexpired manual review
continues to defer scheduling; an occurrence-owned automatic preview is guarded
by the current claim and keeps its original expiry and intervention policy.

No expiring lease replays uncertain work. Startup marks unfinished intent
Interrupted and pauses its schedule. Failures, source/profile changes
and missing credentials also pause. Explicit re-enablement prepares a new deadline.
The 2026-10-28 atomic-completion correction records terminal history, releases
the active claim and persists every required pause in one IMMEDIATE transaction.
Every non-success result pauses; a suspended supervisor also pauses successful
completion with the existing storage issue. Read the current schedule within the
transaction to preserve refreshed remote approval and its current rules. A write,
history-prune or commit failure rolls back the complete transition, retaining
active intent for startup recovery. If failure persistence also fails, suspend
dispatch without discarding the in-memory occurrence or live process ownership.
If storage fails around a live child, retain process ownership and suspend dispatch.
Observe/cancel the child, resolve storage and restart. Successful/review history
is bounded; unresolved failures and login deduplication records are retained.
History reads are limited to 200 rows and schedules to 128.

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
If a modal workflow temporarily blocks dispatch, keep the completed real preview
in memory and poll it again after the dialog closes, retaining its original
expiry. Deferral alone neither pauses the schedule nor requests user approval.

Persist `automatic_run` separately from the retired `automatic_copy` flag.
Reading legacy payloads preserves profile, trigger and history, but grants no
broader authority: the new checkbox starts unchecked. The next deliberate Save
writes the new field through the existing restricted transaction. Unknown or
invalid legacy flag types remain storage errors. A changed profile resets the
authorization in the editor. Source bindings and credential policies are unchanged.
Automatic execution uses the ordinary execute path with the schedule's explicit
confirmation and mount consent; it does not use `--ignore-existing` or bypass
profile filters, backups or deletion limits. Manual per-start consent is unchanged.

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
its own restricted transaction, including with an active occurrence; this grants
no rule, state, cursor or consent change. This focused correction does not change
the separately audited terminal-result/pause transaction behavior.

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

Native Transfer menu and row context menu expose Schedule, with persistent labels,
validation, pending-save exclusion, cancellation without writes and selectable
history. The table exposes schedule state without modals. Mount menus expose VFS
diagnosis/forget; Tools exposes dependency detection and existing-rclone selection. Notification preferences are
errors (default), completion and errors, or quiet (status/history only). Quiet
suppresses automated transfer modals, never explicit validation/consent. Completion
uses status and the native tray balloon where available, limited by a monotonic
30-second deadline without a notification queue. All results stay in history.
English/German texts ship
together. Automated native tests do not establish physical screen-reader acceptance.

## Maintenance and portable upgrades

Dependency installation, updates, repair and maintenance/rollback were removed
from product scope on 2026-10-27; see ADR 0002. Only detection, rechecking and
explicit existing-executable selection remain. Existing binaries, journals and
staging are preserved; installation work is never resumed. Historical both-mode
maintenance results in Phase 10 validation describe the previous implementation.

Portable upgrade uses a new folder and existing state/config/cache locations,
preserving stable identities. Only preferences migrate: a private original backup
precedes additive v1–v4 to v5 notification schema changes. Config/remote/mount/
transfer stores are not rewritten. Re-register login explicitly after moving the
portable executable. Never overlay a running package or restore stale databases
over independently newer config/cloud activity. Keep passwords needed by recovery.
