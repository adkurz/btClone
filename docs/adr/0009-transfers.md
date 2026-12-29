# 0009: Explicitly reviewed rclone directory transfers

### Parallel transfer supervision

The worker remains the sole owner of process creation, polling and persistence.
TransferPool associates each run with its own process, reader state and resolved
access set. Cancellation requests accumulate by ID under a short lock. Apply
all requests before polling, and deliver one terminal result per worker turn
so readback and event retries preserve the exact result. The application exit
guard covers all children. Active runs survive history pruning.

The profile menu, queue and temporary progress area share a default-No
cancellation prompt. A pending manual launch retains its identity until
the worker supplies its run ID. If startup completes during the prompt,
use that ID on confirmation. A later run of the same profile is independent.

Admission shares a live configuration snapshot across candidates and repeats
preflight for the selected job. Keep collision evidence in memory, separate
from profile data, launch arguments and the preview comparison. Compare local
paths before and after resolution, trace supported wrappers and use conservative
namespaces for opaque remotes. Reserve the entire upstream when a wrapper
transforms paths. If resolution is ambiguous or the root count exceeds the
comparison budget, defer until idle. Reserve the roots of skipped jobs for
the remainder of the scan so a later job cannot overtake its producer.
Before claiming a job that would pass earlier eligible jobs, repeat selection
once with a fresh snapshot and no cached blockers. This leaves newly conflicting
jobs waiting without consuming a scheduled occurrence. After the claim, resolve
the skipped profiles again with the selected job's launch snapshot. A conflict
at this point follows the existing preflight failure path without starting a
child or replaying the claim. Restore a blocked manual job to its original
position so that releasing it preserves the order. Preserve the existing
mount-cache checks.

Settings schema 9 backs up older versions before adding the slot and bandwidth
limits and both queue preferences. Fixed allocations avoid running an additional
control endpoint on transfer children. Unused shares remain reserved. A change drains existing
allocations before applying the new limits. TransferService and TransferController
retain their existing module-size exceptions for launch, review and delivery
ownership. Pool management and access comparison remain separate.

### Persistent transfer queue

The worker owns the queue snapshot. Additive tables in `transfers.sqlite3`
store up to 128 validated profile payloads, ordering, the pause state and a
location fingerprint over the approved configuration ID, source, path, working
directory and location context. File revisions, credentials and preview rows
are excluded. Queue edits use a transactional revision check and publish only
after commit. No existing profile or history format changes.

Preferences > Transfers saves pause on failure and automatic resumption in
`settings.sqlite3` with the other preferences. Both default to off. Supply
them before queue recovery so an unprocessed failure can pause dispatch
and an explicit pause survives even with automatic resumption enabled.
Apply saved changes on the worker without advancing the queue revision.
Changing automatic resumption only affects the next start.

Adding a saved profile, a selection or a saved-profile history repeat
authorizes queued execution without another prompt, even while another
process is active. A temporary transfer can persist as a non-executable draft.
Only explicit approval of its matching complete review grants launch authority.
Profile batches use a single revision-checked transaction. History repeats
revalidate the selected ID and immutable payload. A temporary repeat uses a
new draft identity so earlier approvals and consumed previews stay separate.

The scheduler projects due jobs into the same snapshot. Its claim remains
the only source of automatic execution authority. Both paths use the same
worker, exit gate, live configuration, preflight and child supervisor. Claim
the manual job durably before launch, using its UUID as the execution ID. Only the
matching terminal result retires the claim. On restart, reconcile terminal
history or pause with an interrupted entry that cannot be released. A preflight
failure before child ownership can be released explicitly. Active processes
and transfers with uncertain outcomes never re-enter the waiting list.

If a manual launch fails without a supervised child and storage also fails
while resolving its claim, retain the claim, position and error on the worker.
Block further queue dispatch until a poll or queue command can reconcile the
same ID with history and commit the result. Retry only the database work.
Keep the queue paused until Resume. A restart still uses durable evidence
alone to classify an unresolved claim.

### Temporary transfers

File > New > Temporary transfer opens the same settings without a profile
name. OK opens the normal dry-run and review unless saving a draft for
later review in Queue. Refresh reuses the unsaved
settings. Start consumes the matching review and revalidates the live
configuration and endpoints. The same history and process ownership apply.
The settings are retained as part of the run record and do not create a
profile or a schedule.

The main window shows a native temporary transfer area below the tabs after
Start. It follows the worker's existing run snapshots, including preparation,
cancellation and the terminal result. Only measured counters determine the
percentage, and only process completion determines the result. Run details
targets the displayed run independently of the history page or selection.
After launch, its cancel request also targets that run's ID on the worker.
Alt+M focuses the native measurements list. Each row has a fixed label in the
Field column. Updates replace cells in the Value column in place, including in
the focused row, and preserve the selected tab, selection and keyboard focus.
Hide area appears once the run ends. It returns focus to the notebook when
focus was in the group. A subsequent temporary transfer opens the area again.

Once an execution is recorded, history hides earlier ready or expired previews
for the same temporary draft, including previews replaced by Refresh. This also
applies to existing history. Failed and cancelled previews remain visible.

Temporary transfers support Copy, Move and one-way Sync. Bisync uses a
transfer profile with retained comparison state.

### Direct execution

Run directly (Ctrl+Enter) and Add to queue (Shift+Enter) are separate,
fixed commands. Direct execution requires a compatible free slot regardless
of queue pause state. It never creates or releases a waiting job.
It shares the pool, limits and live collision checks with queue dispatch.
When another transfer is active and a slot appears free, check only the
selected profile on the worker before offering the command. Repeat preflight
at launch. A stale menu cannot authorize deferred execution. A parallel
direct launch has its own cancellation signal during preparation.

Queue joins active non-preview runs to queue entries by run ID for display.
An unmatched run is a direct start and has no persistent queue authority.
Keep queue order, pause, recovery and batch notifications tied to actual
claims. Include direct runs in the visible active count and tray summary.

Show preview offers a dry-run. A direct start from that review resolves
the current file and can run alongside owned mounts. Queue approval consumes
the matching review and validates the saved profile against the reviewed
snapshot. The job retains the preview's configuration source identity and
receives a new queue ID. One-time Bisync resyncs cannot be queued.
Both execution paths respect the shutdown gate. This supersedes earlier
mandatory preview, config revision comparison and parallel-mount consent
rules below. Local checks continue protecting mount caches.

Resolve local paths through Alias, Crypt, Chunker, Hasher, Combine and Union before
saving or launching a transfer, including inline local backends and named
remotes with connection options. Apply cache overlap checks to both transfer sides
and their backups. Resolve relative local paths from the selected config's working
directory. Rclone receives the original
endpoint arguments and writes the selected config in place. Hasher appends the
selected subdirectory to its upstream using rclone's `JoinRootPath`.
Check every effective Local root for ambiguous filename encoding before
comparing Windows paths. This includes named Local remotes, bare paths behind
aliases and inline connection options. Bisync work directory selection is
independent of these checks.

Protect the default mount-cache directory and use the recorded inventory to
protect custom caches during profile validation and before each transfer or
preview launch. Include older
profile and retained-run records and previous cache locations recorded at launch.
Apply containment checks in both directions and compare resolved local paths.
Keep unplugged cache paths in the inventory without requiring their drives for
unrelated transfers. Read the inventory without creating or migrating mount state.

Date: 2026-10-22. Use [Testing](../TESTING.md) for verification.

## Focus after asynchronous launch checks — 2026-11-09

After preview or review dismissal, restore profile-list focus only if it is
visible, enabled and belongs to the active main frame. If Windows is still
reactivating the frame, check once more on the next GUI dispatch and move focus
only from a window or notebook fallback. A start from the main
menu on another page keeps the native focus on that page. Do not assign focus
again when the subsequent mount check finishes: users can navigate to history
or another main-window page while that worker runs. Focusing the hidden list at
delivery can leave keyboard focus outside the visible page. The callback updates
action availability without overriding the user's newer focus. Real native
regressions start from both Profiles and Activity, hold the check, and complete
the transfer in both protection modes with the correct visible focus.

## Preview failure presentation — 2026-11-08

Use the retained run's preview flag when presenting failed/cancelled states and
generic transfer-failure guidance. A failed preview has not started the transfer;
partial-result warnings belong to actual runs. Share this distinction across
profile status, history and selectable error details in English/German. Preserve
other issue guidance, safe diagnostics and all execution/review guards.

## Configuration recovery entry — 2026-11-07

Keep the bounded read-only check for transfer profiles. Unresolved prerequisites
stay visible with an explicit action for Configuration or Installations.
Automatic checks leave the dialogs closed and retain the existing rules for
configuration identity, review and transfer start.

## Action readiness after background work — 2026-11-04

Selection events can disable actions while an unrelated background batch owns
the worker. Refresh availability after result delivery and queued continuations
have returned to idle so Show preview becomes available again.
Do not enable actions during a new foreground operation or closing, change focus,
or relax profile/configuration/process checks. Native regressions control the
selection/completion order in plaintext and encrypted cases.

## Order-independent workload guards — 2026-11-01

Code-review problem 3 replaces constructor-installed callback chains with one
worker-owned `WorkloadGuards` instance per `ConfigBindingService`. It holds fixed,
typed mount and transfer owner slots. Each service attaches only its own slot
after initialization; either construction order preserves the peer. The existing
configuration workload/reference queries delegate to this same instance.

Activity is the union of owned mount processes and transfer preparation/process
ownership. Running-mount consent uses actual process evidence; durable mount and
all four transfer endpoint references remain protected while idle. Retained mount
runs separately protect remote renames. Failed queries propagate their safe issue
rather than prove absence. Mount starts also query the shared transfer owner;
the composition root no longer installs a separate transfer callback.

There is one current service of each kind. Idle reconstruction replaces only
its own slot, retaining the peer without accumulating historical closures. An
active same-kind owner rejects reconstruction before database recovery or preview
cleanup, preserving its process/history ownership. Initialization failures leave
the previous slot intact. All registration and queries use the existing serialized
worker/startup composition; no additional worker, persistence or framework is added.
After idle replacement, the previous service cannot launch again: mount Start and
transfer idle/preflight require the current owner, so a stale reference cannot
create work invisible to the registered guards.

## Bounded foreground delivery — 2026-11-01

Keep up to eight foreground requests received during background work in a
GUI-owned FIFO beside Controller's existing worker/result lifecycle. Do not use
a maxlen deque, which would silently evict an accepted request. Reject only the
new request at capacity, invoke its failure continuation on the GUI thread and
show the safe translated `work_queue_full` issue. No queued work, captured input
or raw exception text is logged or persisted by admission/rejection.

The same single worker executes accepted requests. Run a completion's explicit
follow-up before taking another waiting request, and leave remaining entries
untouched while busy. Tag requests with their result-delivery depth: a modal
completion must be able to run its own Save queued behind a status check while
older outer requests wait. At each eligible depth, keep FIFO order. Count nested
delivery so an outer workflow cannot start inside the current completion/error
dialog. When delivery owners have returned, queued work precedes supervision,
Activity retry and desktop polling.
Existing fair mount/transfer rotation remains in place after the FIFO drains.
Exit releases queued references without executing them. Busy foreground actions
retain their existing disabled-action behavior; this does not grant new launch
authority or change service-side revalidation.

The existing Controller module-size exception also covers this bounded queue
correction: queue admission, nested completion ownership and single-worker
delivery remain together, with no additional executor or queue framework.

## Fair supervisor dispatch — 2026-11-01

The GUI timer offers the existing single worker to mount and transfer supervision
in alternating order after a supervisor actually submits work. Keep this small
coordination rule beside the worker/result lifecycle in Controller; do not add a
second executor or parallelize configuration/process access. Idle, absent and
not-yet-due supervisors are skipped without consuming the other's opportunity.
Both supervisors can exceed their dispatch intervals, so fixed priority in either
direction would starve process observation, cancellation or idle scheduling.
Failures still yield to the other supervisor. Existing desktop/login handling,
Activity retry, queued foreground delivery, modal guards and safe Exit retain
their established ordering and ownership. No forced preemption of a running
batch is introduced; transfer cancellation waits for the current bounded batch.

[Enabled schedules](0010-scheduling-maintenance.md#scheduled-execution) run
their saved profile directly. Manual previews remain available separately.

## File property changes in preview — 2026-10-26

Structured `update modification time` and `set metadata` dry-run events create
file-typed destination Update properties rows. A combined `= path` means equal
content and can still accompany a property change. Metadata rows therefore do
not increment the added/overwritten/deleted content counters. Directory property
rows retain their directory type, while ancestor rows remain Contains changes.
The shared English/German action caption now covers both item types; selectable
details explain the reported file or directory property change explicitly.

File property evidence uses its own size aggregate, independent of transfer and
removal/backup sizes. Finalization joins only that aggregate to property rows;
missing, invalid or conflicting sizes stay unknown. Each evidence path may now
have at most three aggregates under the unchanged catalog page/work limits.
Before executable review, require both a corresponding destination file row for
every property-evidence path and property evidence for every file property row.
Missing rows, wrong side/type and unrelated copy evidence cannot authorize Start.
Duplicate events coalesce per path/action/type. Stream ordering does not matter.

All records remain private, disposable preview data. No durable run counter,
history schema, credential/configuration policy or automatic execution changes.

## Ordinary local namespaces through wrappers — 2026-10-26

The effective local roots of direct endpoints and configured alias/Crypt/chunker
chains must pass the same ordinary local-drive and component policy. Windows
extended (`\\?\`), device (`\\.\`) and UNC paths are refused before filesystem
inspection, including alternate separator spellings. Do not remove a namespace
prefix to make a path acceptable: it can change Windows path semantics, and a
prefixed spelling had bypassed lexical containment against protected ordinary
mount cache paths. Drive roots, parent traversal, ADS and special
components remain unavailable through wrappers too.

`transfer_local.local_root` reuses the existing local-drive/component validators
and maps rejection or native inspection failures to the safe TRANSFER_INPUT
issue. Preflight checks configured local targets before joining wrapper paths,
as an absolute wrapper suffix can discard a namespace during a pathlib join.
A configured drive root may supply a subdirectory; the effective transfer root
must remain below the drive root. Check both the joined input and resolved root,
then compare them with the mount cache paths. Keep the configured rclone
arguments for the actual launch.

## Searchable preview catalog — 2026-10-24

Review now offers Summary and Planned changes tabs. A native virtual ListCtrl
puts Name first, then Changes on, Action, Type, Size and Relative path. Side is a typed
Source/Destination field independent of the action; this models current move
source removal without introducing bisync. Visible preceding labels, native
selection, Cancel default, Ctrl+F, Enter and context-menu parity are retained.
Labeled choices provide keyboard sorting without requiring header clicks.
The separate Preview status input and redundant ready/loading start guidance
are removed per user clarification on 2026-10-24. A native text warning appears
for invalid previews. The existing explicit Start button,
Cancel default and validity/loading guards remain in force.

The Size column uses the saved size unit and selected display language. The
structured `size` field is a byte count in rclone 1.75.2
[`SkipDestructive`](https://github.com/rclone/rclone/blob/v1.75.2/fs/operations/operations.go).
Only nonnegative signed-64-bit integers are accepted. Per-path transfer and
removal observations stay separate, so an overwrite uses incoming content size
even when the old destination moves into backup. Conflicting observations remain
unknown. Missing sizes are Unknown; directories have an empty size cell without
an inferred recursive total. Copy/sync backup `move` events cannot supply incoming
sizes. For Move with overwrite backups, rclone can emit indistinguishable `move`
events for old and new content: conflicting sizes therefore remain Unknown.
At most three indexed size aggregates per evidence
path share the catalog's existing disk cap and batch limits. Finalization joins
sizes on the worker; native callbacks only format cached values. No durable
settings/history migration or additional remote listing is required.

Preview-only validated path records are collected in a private per-run SQLite
catalog under transfer-previews, never in the durable TransferRun payload,
Activity, diagnostics or exports. Restrictive ACL-capable file creation and leaf checks reuse
the existing storage policy. Application startup holds SingleInstance before
removing recognized abandoned catalogs. Normal exit, a new preview or execution
disposes the current catalog. Read connections close after each worker query;
finalized catalogs hold no database handle. No credential/backend probing is added.

Typed comparison prefixes determine new/changed/destination-only files, with
operation-aware deletion semantics. Each displayed file action requires matching
structured JSON dry-run evidence; distinct operation counts must agree with the
comparison counters. Duplicate/ambiguous framing and unrepresentable control or
format characters cannot authorize a start. Structured skipped directory actions
provide explicit creation/removal/property evidence. Ancestor rows are only
Contains changes groups, never inferred directory creation/deletion. Existing
empty-directory behavior remains unchanged. Filesystem-root property records
identified by rclone's `objectType` ending in `.Fs` have no relative-path row;
file/child-directory validation and directory creation/removal guards remain.

Identical-file Move correction (2026-11-04): rclone 1.75.2 emits both `=` and `!`
for an identical source, even when its removal succeeds or is skipped by dry-run.
Its [checker](https://github.com/rclone/rclone/blob/v1.75.2/fs/sync/sync.go#L452-L455)
passes `TransferError` to the report logger even for a nil deletion error. Resolve
only exact one-match/one-error pairs after both pipes drain, with exit zero,
explicit zero measured errors and no retained/truncated error diagnostics.
Previews also require one structured skipped delete for that exact relative path;
actual runs require sufficient measured deletions. Missing, duplicate, mismatched
or otherwise unexplained errors remain blocking, as do failed/cancelled processes.
The existing source-removal rows/counts, structured evidence checks and explicit
start authority remain required.

Correlate paths in a batched table within the existing private preview SQLite
page/entry limits, separately from structured file evidence. Actual Move runs
create the same temporary store only for correlation and remove it on completion;
startup cleanup handles interrupted stores. No report paths enter durable history,
Activity or diagnostics. No persistent configuration, metadata-schema or
credential change is needed.

Collection uses batches of 256, at most 1,000,000 distinct change/evidence records,
256 MiB of database pages, 32 KiB UTF-8 paths and 256 levels. Fixed parameterized
queries, matching indexes and a five-second query budget retain bounded reads
without a full in-memory sort. The GUI caches at most eight 256-row pages and
queues at most eight page requests; no widget callback performs disk I/O. Query
generations discard stale responses. A failed/unreadable/incomplete catalog cannot
authorize execution. Filling a missing focused row emits one native
name-change event for that row without moving focus or announcing every item.
A complete catalog does not replace explicit consent; existing
profile/config/executable checks still apply. Refresh is explicit, runs a new
real dry-run and returns to review for fresh confirmation.

Profiles bind a configuration UUID and named-remote UUIDs, never a remote name
alone. Local endpoints are absolute directories. Remote paths are relative to a
selected existing definition. The editor accepts one leading slash as relative
notation (`/test` becomes `test`, `/` becomes the empty remote-root path); domain
models and persisted paths retain their strict relative-path validation. This
does not expose server-absolute paths. Empty backup input disables backups before
checking location compatibility. Inline backend expressions and raw CLI options are
unavailable. The existing rclone snapshot, provider registry, wrapper graph,
transport/SSH trust, configuration observation, executable lease and mode-aware
password helper apply before preview and execution. Plaintext never uses keyring.
No runtime dependency update, configuration copy or protection conversion is
introduced. The development-only virtualenv security update is recorded in the
validation report.

One supervised CLI process executes `copy`, `move` or one-way `sync`. This keeps
per-job statistics isolated without another privileged RC API. Processes start
suspended, enter an owned kill-on-close Windows Job and run hidden/unelevated.
Two bounded drainers retain validated numeric statistics, combined-report counts
and up to 12 distinct transfer diagnostics. Classify rclone error messages as
application-owned categories or recognized HTTP error status codes. Raw error
text, object names, arbitrary JSON fields and response bodies never enter the
run model. A separate in-memory buffer keeps complete error messages under the
existing diagnostic budget. The transfer service retains them by run ID until
history prunes that row or the session ends. The native details show the output
and mark unavailable records when the budget was exceeded. The Copy details
action still uses the typed run. Unstructured stderr contributes evidence
only for recognized startup-error prefixes. Unknown lines and overflow are indicated. Oversized
lines are discarded in full, including their unread tail. Unknown
counters remain unknown. A nonzero exit, comparison error or measured transfer
error prevents success. Automatic high-level job retries are disabled: rclone's
combined reports [do not support their duplicate records](https://rclone.org/commands/rclone_sync/#logger-flags), and another job attempt
requires fresh review. Low-level request retries use rclone defaults.
Move additionally disables the whole-directory `DirMove` optimization in preview
and execution, retaining observable per-file operations. This follows the
[selected-version-compatible rclone feature policy](https://rclone.org/docs/#disable-string)
and avoids combined-report limitations for whole-directory server moves.

The optional dry-run opens an explicit selectable native review with Cancel as
the default. Start consumes the session-only review once. If it is more than
five minutes old, Start first opens a native warning about possible changes.
Refresh runs a new dry-run and is the default. Run transfer anyway accepts the
current review. Cancel closes both dialogs.
Execution revalidates the profile, config identity, observed generation,
executable and endpoint resolution. Source/destination data
can change after review: a preview is an estimate, not a transaction. Per the user
clarification on 2026-10-22, new profiles start with numeric values read from the
selected rclone and persist those values on Save. This supersedes empty-input
delegation and the earlier application presets; rclone owns the initial values.
Rclone currently defaults to unlimited deletions. Zero still blocks deletions;
positive limits up to 1,000,000 remain enforced in review and by rclone even if
data changes after preview. Saved limits are preserved. Deletion timing uses
rclone defaults, and filters never enable delete-excluded.

Profiles with both include and exclude patterns send one ordered set of rclone
`--filter` rules. Excludes come first, followed by includes and the `- /**`
fallback used by rclone's include mode. Preview and actual execution use the
same ordering for manual and scheduled runs. Profiles with only one kind of
pattern continue to use that kind's rclone option.

Final preview validation always produces a durable terminal result. Keep actual
counters, timestamps and the child's exit code. A file revision change alone is
not a failed rclone run: a session-only keyed MAC pins the full dependency chains
of source, destination and backup. Fresh same-source rclone readback may accept
ordinary access-token/expiry renewal under the same refresh grant, unchanged
transfer settings and edits to unrelated remotes. Never persist raw definitions,
tokens or reusable semantic fingerprints. Source identity, physical config target,
protection/access, credentials, executable, resolved endpoints and all other
dependency options (including crypt keys and refresh grants) stay pinned.

Repeat this read-only validation both after the dry-run and before the explicit
confirmed start. Equivalent revisions retain review authority and the timestamp
used for the age warning. Incompatible changes revoke authority and record New
preview required. Readback/access errors remain real validation failures, with a clear
distinction from rclone errors when the child exited successfully. Publish fresh
public configuration metadata after completion. No configuration rollback,
automatic transfer, repeat preview or retry is introduced; the final held-executable
and local-tree/config observation checks still apply immediately before launch.

Move may remove already copied source files. Copy may overwrite destination files.
Cancellation cannot undo completed changes. Retry always prepares a new preview.

Every editor opening reads public `Default` values from authenticated
[`options/info` with `blocks=main`](https://rclone.org/rc/#options-info) on the worker.
No GUI-thread I/O, help-text scraping, disk persistence of schemas or default cache
is introduced. New profiles also initialize checksum comparison from that metadata.
Validated numeric values fill native inputs; empty numeric inputs are invalid.
The empty upstream `BwTimetable` means unlimited bandwidth and is represented by
zero. Unsupported nonempty timetables or out-of-range defaults fail visibly,
without application replacement values. Saved settings remain authoritative;
upstream changes affect subsequent new profiles. Nullable profile fields remain
supported for earlier records. A name-only edit preserves inherited values.
When duplicating a profile, compare each validated limit with its initial
displayed value. An unchanged limit retains its original inheritance or
explicit value even when other settings change. Other saves fill unset
values from the live defaults. Explicit zero, minus one
and legacy 2/4 concurrency values retain their meaning.
No low-level retry, timeout or backlog override is supplied. Saved checksum false
is explicit (`--checksum=false`) so future upstream changes cannot alter an
existing profile's Boolean choice. Empty filters and absent backups omit their
options. Required
reporting, reviewed job-attempt policy and the move-report safeguard above remain
explicit technical exceptions to rclone defaults.

The optional backup root must use the destination filesystem and be disjoint
from both endpoints. Rclone receives a unique run-UUID child directory, retaining
overwritten/deleted versions when supported. Default rclone integrity checking
remains enabled. Optional checksum comparison uses rclone's documented fallback
to size when no common hash exists; no universal checksum/atomicity claim is made.

The original serial execution policy is superseded by parallel supervision above.
Profile saving/removal and dry-runs are allowed while mounts run. After explicit
transfer review, the worker checks owned mount process liveness. A running mount
requires a native Yes/No warning with No as the default before execution; Yes
applies only to that launch and is never persisted. Dead processes and retained
mount profiles do not trigger the warning. Execution rechecks liveness and refuses
a newly appeared mount without consent. The warning explains pending uploads,
open-file conflicts, overwrite/move/delete data loss and delayed mount visibility.
Consent does not coordinate these accesses or promise conflict protection.
Existing mount processes, caches and pending writes are preserved. New mounts
and automatic mount recovery still refuse an active transfer.
Source/protection/definition mutations observe the composed workload guard;
referenced remote removal remains blocked by saved transfer profiles. Wrapper
lineage checks can reserve the entire backing root for cache overlap when rclone
filename encoding can reinterpret a selected directory. Rclone handles link
semantics, transfer directory contents and source, destination and backup
collisions. The selected rclone configuration can be included in a transfer
according to the selected source and filters. Configuration binding checks
still identify the live file passed to rclone.

The independent nonsecret SQLite database has a validated application ID and
schema version and at most 128 profiles. History reads at most 200 rows per
page using a parameterized rowid cursor. Since the 2026-11-11 clarification,
the same pruning rule applies to every outcome, including failures and runs
with diagnostics. Recording a run prunes history in the same transaction.
Startup recovery also applies the rule to existing histories. Both keep the
newest 200 rows and the last run of each saved profile (2026-10-26 correction).
Startup recovery reads the newest page and the last run of each saved profile,
at most 328 distinct records, so retained reviews lose their session authority.
Saved profiles, schedules and runs have total UTF-8 JSON budgets of
640 KiB, 768 KiB and 1,536 KiB respectively. The budgets cover all endpoints
together, with extra space in history for resolved arguments. Data outside
the remote paths retains a 128 KiB budget for profiles and 256 KiB for
schedules and runs. Reads bound JSON size before parsing. Writes reject
oversized Unicode filters and unpaired surrogates. No remote endpoint has
a fixed character limit. Before spawning a process, check the full Windows
command including quoting, executable, paths, filters and configuration
arguments. Record only the issue code for an oversized command.
It stores profile snapshots, safe endpoint/config paths, timestamps, counters and
safe result codes.

Schema v2 adds an expression index on the profile UUID inside each history
payload. The latest-result query performs one indexed reverse-rowid seek per
saved profile and returns at most 128 rows. Rowid remains launch order; polling
updates and clock changes never reorder runs. History paging stays independent.
Profile rows, status/details and preference-driven size reformatting use these
worker-loaded results. Missing indexes, malformed results and mismatched IDs
fail closed, with completed results retained for retry delivery.
The v1 index upgrade keeps a SQLite recovery backup before adding the index.
Backup and index construction each have ten-second work budgets. Index failures
roll back the schema change and retain the backup. Five retained attempts
require explicit inspection. Results pruned before this upgrade cannot be
reconstructed; the English/German empty status says No recorded run.
Schema v3 stores validated diagnostic categories and optional HTTP error status
codes. New runs also record the validated rclone version from the launch
context and identify failures during preparation or process start. Older rows
can omit this evidence. The shared classifier recognizes
network, authentication, permissions, trust, path and space errors in addition
to HTTP statuses. Bisync access and resync markers retain their existing
meaning. Failed previews, failed transfers and run details can copy only the
operation, phase, diagnostic categories and codes, version and exit code.
The copy action excludes profile names, configuration and endpoint paths. The upgrade clears legacy strings across the active history, marks those
details unavailable and preserves row IDs and other fields. SQLite secure deletion
is enabled for the update. On a v1 upgrade the scrub commits before the existing
index migration copies the database. Existing backup files are left in place.
Startup recovery preserves typed diagnostics. The rclone CLI
[emits its final command failure at NOTICE](https://github.com/rclone/rclone/blob/v1.76.0/cmd/cmd.go#L307-L321).
Recognize that summary for the active command without admitting other notices.
A new final diagnostic can evict the newest earlier entry at capacity. The
process exit and measured errors determine the result.
There are no unlock secrets, backend credentials, raw report paths or PIDs for
adoption. Durable intent precedes process creation. Startup marks unfinished runs
and previously open reviews as interrupted. Final readback
reloads the actual same-mode configuration so token updates invalidate stale UI.
Exit waits for an active transfer to be explicitly cancelled and observed stopped;
closing to the tray keeps it supervised.

The main window has adjacent native Transfer profiles and Transfer history
tabs. Transfer profiles shows the list and status. Create a profile through
File > New > Transfer profile or Add transfer in the list context menu,
including when the list is empty. Each list's context menu contains actions
for the selected profile or run. After saving, the profile is selected by its stable ID and
scrolled into view. Transfer details uses the selected profile and its
latest result. Run details uses the selected history entry and is available
from the history button, the history list context menu and Enter.
Right-click, Shift+F10 and the Menu key use the same handlers.
Polling preserves selection/focus and changes
only observed values; failures stay reviewable with one modal notification per
newly completed failed run and no repeated polling alerts.
English/German labels, numeric display and selectable review/details are included.
Measured sizes automatically use decimal KB/MB/GB (1,000/1,000,000/1,000,000,000
bytes) in the list, review and history details, per the 2026-10-24 clarification.
Units follow each number; column captions contain no unit. Decimal conversion
rounds half up to exactly two fractional digits, with Babel formatting in the
selected language. Rounded 1,000 KB/MB is promoted to the next unit. KB is the
minimum and GB the maximum displayed unit; throughput uses the same units per
second. Unknown metrics stay unknown without an invented unit. This is a display
conversion only: stored byte metrics and precise saved bandwidth settings remain
unchanged.
Failure status points to Transfer details in the profile's context menu. The existing selectable, read-only
native details dialog includes localized error categories and indicates when
diagnostic details are unavailable, including for older runs. Per the 2026-10-24
clarification, the same safe details now appear automatically in a selectable
native error dialog on failure, after ending preview progress. Mark notification
ownership before entering the nested modal loop; repeated polls cannot reopen
the same failure. Restore focus afterward. Failure dialogs do not grant review
authority or retry transfers. Native Older runs / Newest runs buttons keep
retained results reachable with bounded reads.

Preparation failures retain a profile snapshot, safe issue and finish timestamp
without persisting exception text. Keep the requested one-time Bisync resync
mode in the failure record so history cannot offer it as an ordinary queued
run after restart. Process-start failures retain the original
safe issue in history while the worker stops an already-created child and drains
its pipes. The final result keeps that issue and includes observed exit and
diagnostic evidence. Completed results remain
pending for GUI delivery if configuration readback or the history query fails;
later readback cannot consume or replace the original run error. A clean preview
whose readback fails becomes a durable failed result and loses review authority.
If dispatch starts another scheduled transfer during the same poll, display
that transfer as current and deliver the previous run's notification with its
original result. If history or profile readback then fails, keep that completed
result pending for delivery on the next poll.

General preferences now offers Standard (automatic), Bytes, KB, MB and GB.
The default retains the automatic behavior above. Fixed units use the same
decimal conversion and two-place half-up rounding without promotion, including
Bytes. Successful OK/Apply updates measured list metrics immediately and subsequent
preview/review/history details use the same saved preference. This presentation
setting does not revoke review authority or change execution; stored byte counters
and precise saved bandwidth limits remain unchanged.

Scheduling, unattended authorization and bidirectional sync belong to later work.

Per the user clarification on 2026-10-23, transfer review/history summaries omit
internal UUIDs; identity binding and persisted records remain unchanged. Per the
follow-up clarification, deletion counts close the corresponding file-count
section, and a validated preview displays Ready to transfer. Explicit start
confirmation remains mandatory. Preview counts are explicitly
identified as estimates without completed file changes, including the difference
between destination-only files and expected sync deletions. Compact EN/DE text
retains resolved source/destination paths, configuration path, settings, counters,
limits, timestamps and bounded typed diagnostics. Exit codes remain in history
details and internal failure detection, while review omits that technical line.
Errors remain visible in review. Backup paths on
remotes explicitly use the destination remote. Unknown values remain unknown.
Native selection, keyboard/focus behavior and conservative confirmation defaults
remain required; the presentation does not grant execution authority.

Preview work uses future wording for size, file transfers and source removals.
The planned file count is new plus differing comparison records; observed
comparisons/errors remain evidence of the dry-run itself. Runtime transferred
bytes, completed-transfer counts, speed and ETA are omitted from preview details
and review. For every preview, the profile list shows only the planned total
when available. Transferred size, speed and ETA remain unknown until an actual
run reports them. Actual-run metrics, stored counters, deletion placement and
execution authority are unchanged.

Each invocation of Show preview creates a fresh dry-run, displays a native
cancellable progress dialog,
and opens the selectable review only after successful final validation and
configuration readback. Per the 2026-10-24 clarification, unknown comparison totals
use persistent status text and selectable observed counts without a gauge or
animation timer; no reliable total exists for measured percentage progress.
Updates preserve focus. Escape, Cancel
and window close request the same cancellation and wait for observed completion.
Cancelling either dialog or a failed preview cannot execute a job. There is no
separate retry action. Single-use review, revalidation and an explicit
choice of direct execution or queue admission remain required.

Startup recovery distinguishes an interrupted preview from an uncertain
actual transfer. Existing interrupted preview records with OUTCOME_UNKNOWN are
reclassified to TRANSFER_REVIEW without discarding metrics or changing an existing
completion timestamp. State remains INTERRUPTED; its native caption is New
preview required. Actual interrupted writes retain OUTCOME_UNKNOWN. Neither
history nor a successful configuration recheck can grant execution authority.

Per the user clarification on 2026-10-23, transfers automatically check a blocked
configuration when either transfer tab is visible, independent of profile
selection.
Configuration-related failures in preparation or profile editing also request a
check, even before the GUI has marked the source unavailable. There is no Check
configuration menu/context action or button. Wait for startup discovery, loaded
rows, idle worker/process state and dismissed modal inputs; do not interrupt a
Configuration dialog, hidden/minimized window or another page. Attempt once per
blocked episode; failed readback cannot schedule itself, and dismissing recovery
does not reopen it every timer tick. A new operation failure can request
another attempt. Successful recovery resets the episode guard.
The worker revokes review authority and uses the existing same-source reload,
publishing its exact ConfigView before refreshing transfer actions. Changed
default paths, location context or protection still require existing source
confirmation. When the source or rclone is unavailable, the transfer page offers
Configuration or Installations in the profile list context menu. Both commands
are available from Tools. Recovery does not restart jobs,
modify config bytes, clear caches, change credentials or bypass
workload/executable/endpoint checks.
