# 0009: Explicitly reviewed rclone directory transfers

### Direct execution

Run now sends the selected profile to rclone using current definitions.
Review and start still offers a dry-run. A Start from that review resolves
the current file and can run alongside owned mounts. Supersedes earlier
mandatory preview, config revision comparison and parallel-mount consent
rules below. Local checks continue protecting btClone's configuration and storage.

Resolve local paths through Alias, Crypt, Chunker, Hasher, Combine and Union before
saving or launching a transfer, including inline local backends and named
remotes with connection options. Apply the same protected-path and Windows tree
checks to both transfer sides and their backups. Resolve relative local paths
from the selected config's working directory. Rclone receives the original
endpoint arguments and writes the selected config in place. Hasher appends the
selected subdirectory to its upstream using rclone's `JoinRootPath`. Hasher and
aggregate path checks leave legacy Bisync directory keys unchanged.

Use the recorded mount-cache inventory to protect custom cache directories during
profile validation and before each transfer or preview launch. Include older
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
have returned to idle; otherwise Review and start can remain disabled indefinitely.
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

The 2026-10-27 [scheduling clarification](0010-scheduling-maintenance.md#automatic-execution-clarification--2026-10-27)
adds persisted consent for automatic schedules. The per-start interactive review
and mount warning described below continue to apply to manual transfers.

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
configuration/state paths. Drive roots, parent traversal, ADS and special
components remain unavailable through wrappers too.

`transfer_local.local_root` reuses the existing local-drive/component validators
and maps rejection or native inspection failures to the safe TRANSFER_INPUT
issue. Preflight checks configured local targets before joining wrapper paths,
as an absolute wrapper suffix can discard a namespace during a pathlib join.
A configured drive root may supply a subdirectory; the effective transfer root
must remain below the drive root. Check both the joined input and resolved root,
then apply the existing protected-path and overlap checks. The bounded descendant scan repeats
the policy under the executable lease before the final config observation and
Popen. This namespace check neither rewrites configuration values nor accesses
credentials; it adds no scan/launch race guarantee. Ordinary disjoint aliases and both
configuration protection modes retain real transfers. The existing selectable
English/German error needs no new catalog messages.

## Searchable preview catalog — 2026-10-24

Review now offers Summary and Planned changes tabs. A native virtual ListCtrl
puts Name first, then Changes on, Action, Type, Size and Relative path. Side is a typed
Source/Destination field independent of the action; this models current move
source removal without introducing bisync. Visible preceding labels, native
selection, Cancel default, Ctrl+F, Enter and context-menu parity are retained.
Labeled choices provide keyboard sorting without requiring header clicks.
The separate Preview status input and redundant ready/loading start guidance
are removed per user clarification on 2026-10-24. A native text warning appears
only for invalid or expired previews. The existing explicit Start button,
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
profile/config/executable/expiry checks still apply.
Expired catalogs remain readable. Refresh is explicit, runs a new real dry-run
and returns to review without reusing consent or starting automatically.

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
run model. Unstructured stderr contributes categories only for recognized
startup-error prefixes. Unknown lines and overflow are indicated. Oversized
lines are discarded in full, including their unread tail. Unknown
counters remain unknown. A nonzero exit, comparison error or measured transfer
error prevents success. Automatic high-level job retries are disabled: rclone's
combined reports [do not support their duplicate records](https://rclone.org/commands/rclone_sync/#logger-flags), and another job attempt
requires fresh review. Low-level request retries use rclone defaults.
Move additionally disables the whole-directory `DirMove` optimization in preview
and execution, retaining observable per-file operations. This follows the
[selected-version-compatible rclone feature policy](https://rclone.org/docs/#disable-string)
and avoids combined-report limitations for whole-directory server moves.

Every launch requires a real dry-run, then an explicit selectable native review
with Cancel as the default. The session-only review expires after five minutes
and is consumed once. Execution revalidates the entire profile, config identity,
observed generation, executable and endpoint resolution. Source/destination data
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
confirmed start. Equivalent revisions retain review authority and its original
expiry; incompatible changes revoke it and record New preview required rather
than Failed. Readback/access errors remain real validation failures, with a clear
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
Other saves fill unset values from the live defaults. Explicit zero, minus one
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

Concurrency policy (user clarification, 2026-10-22): one transfer at a time.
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
lineage checks reserve the entire backing root when filenames can be transformed.
Local links, overlapping endpoints/backups, volume roots, device/ADS/UNC paths and
application/configuration storage are refused. Avoid simultaneous changes to the
same files through mounts; independent external writers must be stopped;
application locks do not coordinate arbitrary independent rclone processes.

R2 correction (2026-10-23): the protected local locations include both the
approved configuration path and `binding.observation.target`, the physical file
already verified by the configuration service. Transfer endpoints resolve to
physical directories; comparing them only with an approved link path had allowed
copying the active configuration through its actual parent. The same exclusion
applies to source, destination and backup roots through direct paths or wrappers,
at Save, preview/review and final execution. Ancestors of the physical file are
refused while disjoint sibling directories remain usable. Do not rediscover or
silently accept a changed link target: the existing final configuration observation
still rejects identity/target changes. Linked configurations stay in place, with
their source UUID, protection, credentials, bytes and permissions preserved.

R1 correction (2026-10-23): local containment validation also inspects all existing
descendants of resolved source, destination and backup roots. A root/ancestor-only
check had allowed a destination child junction to redirect ordinary writes and a
local backend with `copy_links=true` to copy protected state. Reject every observed
reparse point without following it, including dangling links and subtrees excluded
by transfer filters. Contacted local backends must leave both `copy_links` and
`links` disabled; true or unrecognized Boolean values are refused, including
through alias/Crypt/chunker chains. Other backend settings remain unchanged.

Local tree inspection also checks hardlinks to the application's managed
configuration, backup and work directories. For files with multiple links, the
Windows link names are matched against those directories on the same volume.
This covers a link with a different name outside protected storage at preflight
and at the final process check. Ordinary hardlinks remain usable.

One scan shares a 250,000-entry budget, at most 4,096 pending directories, 256
directory levels and a 30-second deadline across all local roots. Check cancellation
and time between native metadata operations; an individual OS call is not made
interruptible by this deadline. Unreadable/changed/excessive trees fail closed with
the existing localized input error. Missing destination/backup roots remain valid.
No file data, new files, ACL changes, background watcher or persisted scan result
is needed. New profiles, edits to transfer settings, previews, review validation
and execution use these checks. A name-only edit verifies the active configuration
and selected remotes without inspecting the transfer directories. The process
adapter additionally rechecks memory-only resolved roots under the held
executable, before the final configuration observation and Popen. The scan is an observation,
not a filesystem namespace lock or a promise against links planted by independent
writers while rclone runs. Such writers must remain stopped; no automatic retry
or ongoing kill-and-repair policy is added.

Transfer collision checks compare effective storage paths, including the configured
WebDAV URL directory, rather than treating a hash of all backend options as a
resource identity. Host spelling, URL-escaped path components and directory
segments are normalized; credentials, vendor defaults, schemes and ports on the
same host cannot establish disjointness. Alias chains still resolve to their
backing root, and Crypt/chunker or unproven WebDAV filename encodings reserve
the relevant whole root. The same check applies to backups, profile saving,
existing-profile previews and final execution revalidation.

For other backend types, identical terminal settings allow comparison within
that configured filesystem. Differing definitions of the same backend have
unproven root/account semantics and are rejected conservatively; use disjoint
directories under one base remote instead. WebDAV URLs with ambiguous escapes,
queries/fragments or unsupported spelling are rejected, and Unix-socket routing
cannot establish separate namespaces. This is read-only worker validation: it
does not rewrite saved profiles, configurations, credentials or history. Distinct
hostnames and backend types remain conventional namespace boundaries; server-side
aliases, redirects, symlinks and shared exports across those boundaries cannot be
proven disjoint from configuration alone. Stop independent writers and choose
known separate storage; no universal remote alias detection is claimed.

The WebDAV path rules were checked against rclone 1.75.2
[`NewFs`/`filePath`](https://github.com/rclone/rclone/blob/v1.75.2/backend/webdav/webdav.go)
and real loopback WebDAV operations.

The independent nonsecret SQLite database has a validated application ID and
schema version and at most 128 profiles. History reads at most 200 rows per
page using a parameterized rowid cursor. Since the 2026-11-11 clarification,
the same pruning rule applies to every outcome, including failures and runs
with diagnostics. Recording a run prunes history in the same transaction.
Startup recovery also applies the rule to existing histories. Both keep the
newest 200 rows and the last run of each saved profile (2026-10-26 correction).
Startup recovery reads the newest page and the last run of each saved profile,
at most 328 distinct records, so retained reviews lose their session authority.
Profile payloads
are limited to 128 KiB and run payloads to 256 KiB in UTF-8. Encoding
limits are enforced before writes, with run headroom; oversized Unicode filters
cannot poison otherwise readable state. Unpaired surrogates are rejected.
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
codes. The upgrade clears legacy strings across the active history, marks those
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
and expired reviews as interrupted; nothing resumes automatically. Final readback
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
without persisting exception text. Process-start failures retain the original
safe issue and any already-collected diagnostics. Completed results remain
pending for GUI delivery if configuration readback or the history query fails;
later readback cannot consume or replace the original run error. A clean preview
whose readback fails becomes a durable failed result and loses review authority.
If dispatch starts another scheduled preview during the same poll, display
that preview as current and deliver the previous run's notification with its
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
and review. The reported total size stays unknown when unavailable. Actual-run
metrics, stored counters, deletion placement and execution authority are unchanged.

Review and start combines preparation and review in one user action: every
invocation creates a fresh dry-run, displays a native cancellable progress dialog,
and opens the selectable review only after successful final validation and
configuration readback. Per the 2026-10-24 clarification, unknown comparison totals
use persistent status text and selectable observed counts without a gauge or
animation timer; no reliable total exists for measured percentage progress.
Updates preserve focus. Escape, Cancel
and window close request the same cancellation and wait for observed completion.
Cancelling either dialog or a failed preview cannot execute a job. There is no
separate Preview / retry menu action. Existing session expiry, single-use review,
profile/configuration/executable revalidation and explicit Start remain required.

Startup recovery distinguishes preview expiry/interruption from an uncertain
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
