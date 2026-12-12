# 0011: Bisync in transfer profiles with rclone defaults

### Direct execution and retained listings

Run now and enabled automatic schedules invoke Bisync directly. Choose an
explicit resync mode to initialize or rebuild listings. Preview remains
available independently. Rclone selects listings within the supplied work
directory and decides whether to accept its current state. Existing work
directories are preserved and used when their prior scope can be resolved.
New work directories use the supplied endpoint arguments and profile options.

Date: 2026-11-01. Follow [Testing](../TESTING.md) for verification. Bisync uses rclone defaults
and shares the safety requirements of other transfer kinds.

Reuse TransferService, immutable prepared contexts, TransferProfile/Run JSON
payloads, owned CLI lifecycle, existing secret delivery and schedule authority.
Add a typed BisyncOptions model and a fourth transfer kind. Old payloads decode
with empty Bisync options and no Path1 backup; no destructive schema migration
is needed. Source-backup endpoints participate in trust, overlap, configuration
dependency and remote-reference checks just like the existing endpoints.

Do not copy the one-way combined logger or retry override into Bisync. Bisync's
successful real dry-run and source validation are its review evidence. A bounded
session-only sanitized native text report replaces the directional change catalog;
directional comparisons remain unavailable. Truncation is disclosed and does not
restrict executable work. An interrupted/failed preview never authorizes Start.

Resync is explicit, one-shot TransferRun state. Default mode passes only --resync,
and other preferences also pass --resync-mode. Carry it through refreshed review
and exactly one execution. Never persist it in a profile or schedule. Existing
schedule pause, atomic terminal completion and consumed-deadline rules apply.

Bisync options omit unset values so the selected rclone owns its defaults.
Percent deletion limits are separate from Sync's file-count limit; all conflict
choices and Force remain available. Remove the old small concurrency/deletion
numeric ceilings, retaining the CLI's signed-64-bit representation and minima.

Use private config/profile/scope-specific working directories to prevent shared
baselines and preserve recovery state. Before previews, retire only disposable
dry-list artifacts when no rclone lock is present. When preparing an isolated
preview, verify retained listings during the copy. Actual runs let rclone
validate the current listings. Never clear actual
listings or locks; no universal concurrency guarantee is claimed. Endpoint/filter
scope changes preserve old state and require a deliberate new baseline.
The correction that gives exclusions precedence changes the work scope of
profiles with both include and exclude patterns. Earlier listings remain in
their original directory. The established missing-baseline flow requires an
explicit resync and pauses scheduled runs.
Local data roots and WebDAV locations are captured before backup resolution and
included in the work scope. WebDAV location evidence includes the validated
configured URL, underlying path and configured socket even when the profile
uses a wrapper. A change of WebDAV base URL selects a different scope despite
unchanged profile and remote UUIDs. Overlap checks retain their conservative
host-based comparison. Legacy WebDAV scopes lack location evidence and remain
intact. Explicit resync initializes the location-bound scope before ordinary
manual or scheduled execution can use it. The scope key contains no raw location
data or authentication settings. Changing only backups does not invalidate
comparison state. Routing or account changes behind an unchanged location
still require review of the underlying data.

The separate [Bisync safety specification](../BISYNC.md) covers initialization,
conflicts, deletion guards, interruption recovery, backups and dry-run semantics.

### Concrete profile choice defaults — 2026-11-02

The three profile choices display the actual selected executable's defaults
instead of a synthetic default item. Its Bisync CLI does not register an
`options/info` block, so read `bisync --help` using the existing held-executable,
bounded/cancellable probe on the worker with no configuration or credentials.
Parse only the three named flags' explicit supported defaults; no inferred
values, RC mutations, executable changes or persistent metadata cache. Failed or
ambiguous parsing uses the existing transfer-defaults error. The editor's
existing context recheck also covers this probe. Saved explicit values remain
explicit; unchanged inherited defaults remain omitted. Native labels retain
their existing EN/DE translations. Other inputs and one-time resync are outside
this focused presentation change.

### Visible preview paths — 2026-11-01

Include the same bounded session report in the initially focused summary and
the dedicated report tab, with truncation notices in both. Structured `skipped`
operations use validated relative paths as display data, like the one-way
catalog, rather than applying diagnostic secret heuristics that hide long or
quoted filenames. Only the recognized file/directory operation fields get this
treatment; free-form messages and other objects remain redacted. Invalid path
framing fails the preview through the existing parser failure path. Path rendering
is session-only and leaves durable diagnostic redaction intact. No action
directions or counts are inferred.
Log levels, execution behavior, baseline checks and review authority stay intact.

Bisync filters free-form report text while holding the transfer lock shared by
status and cancellation. Each filter scans a log line in linear time, including
long runs without a matching delimiter and strings with escaped quotes. The
filter checks the complete first line before clipping the displayed text so the
display limit cannot expose a partial sensitive value.

### Deletions with copy evidence — 2026-11-10

Match retained structured skipped deletions and copies by exact relative file
path, or by a descendant copy path for directory removals. Put each matched
deletion in a separate review section at the top of both report views, inside
the existing shared budget for rclone text. Keep the original sanitized entry.
Index validated copy paths before applying the text budget. A per-run private
SQLite file with a small page cache coalesces duplicate paths. Look up only
retained deletions with case-sensitive indexed equality and descendant range
queries. Matching applies in either log order. Remove the file after matching
or on close. Startup uses the existing transfer preview cleanup.
The same evidence can represent a dry-run artifact or a genuine deletion during
conflict resolution. Do not infer side, suppress deletion entries, parse
free-form queue messages or change execution authority.

### Directional dry-run evidence — 2026-11-10

Compare rclone 1.76.0 dry runs at NOTICE (the btClone setting) and INFO with
actual runs on disposable local trees exposed as two aliases. Initialize a
baseline for each case and verify both trees and the retained listings are
unchanged after the previews. Compare paths and file contents on both sides
after execution.

| Case | Dry-run evidence | Observed execution |
| --- | --- | --- |
| Delete the same baseline file on opposite sides | Identical structured delete events after excluding timestamps | The file is deleted on the opposite side in each run |
| Conflict loser deleted, with each side chosen as winner | A delete and copy for the same path, with no side in either event | The losing side receives the winning contents |
| Default conflict renames | Two skipped renames for the original path, with no structured copies for the renamed files | Both renamed versions appear on both sides |
| Resync with either side preferred | Copy events without a destination; INFO describes the two passes | Unique files copy in both directions, and the preferred version replaces the other |
| Empty-directory removal, mirrored | Removal messages without a side for both a genuinely empty directory and a directory that would receive a skipped copy | The first directory is removed, and the latter remains and receives the file |

INFO logs can name a side in a queue message. A queued action can still differ
from the effect of the actual run, and the logs use free-form text, sometimes
with full endpoint paths. The [operation logger](https://raw.githubusercontent.com/rclone/rclone/v1.76.0/fs/operations/operations.go)
records skipped operations against a single subject, while
[Resync](https://raw.githubusercontent.com/rclone/rclone/v1.76.0/cmd/bisync/resync.go)
can copy in two passes. Keep the selectable report and flag its coverage and
direction limits in both views. A directional change list needs structured
evidence for the affected side and the operation.

### Recovery preview correction — 2026-11-01

For an explicitly enabled recovery preview, mirror retained `.lst-old` backups
to disposable `.lst-dry-old` leaves after retiring stale dry files. Rclone 1.75.2
switches to the dry listing names before looking for its recovery pair, but
copies only current listings automatically. Leave validation and restoration to
rclone; never populate actual `.lst` files or substitute resync to pass review.
Pin the retained baseline before copying and recheck it before launch and Start,
so newer backup data cannot silently become approved. Copies are exclusive,
private, chunked and cancellable, with a held source identity. Partial copies
cannot launch a child and are retired by the next preview. Existing session
locks prevent dry-state retirement/seeding as before; locks are never removed.

### Check-only preview isolation — 2026-11-01

Rclone 1.75.2 handles `--check-sync=only` before switching to `.lst-dry` names;
an unsuccessful check can therefore rename real listings even with `--dry-run`.
For this preview mode alone, copy the pinned retained files under their real
names to a private run-specific `bisync-previews` directory and pass that copy
as `--workdir`. Never seed dry recovery names or retire dry files in the original
directory for a check-only preview. Ordinary/recovery previews keep their
existing naming behavior. Actual check-only execution still uses the original
working directory after explicit approval.

Use exclusive copies, held source identities, chunked cancellable I/O and hash
checks against the pinned revision. Recheck the original after copying and keep
it as the review/Start evidence; a changed original must never be approved merely
because the copy passed. Retire copies only before launch or after observed child
exit, including failure/cancellation. Startup retires abandoned private preview
directories. Cleanup uses held native leaf deletion, refuses links/hard links and
unexpected nested directories, and never recursively removes durable state.
No UI, gettext, credential or configuration-persistence contract changes.

The existing TransferController retains a documented module-size exception for
this bounded extension (444 nonblank lines). It remains the single GUI owner of
the shared modal progress/review lifecycle, cancellation and deferred worker
callbacks; splitting that ownership during this feature would expand the
verification boundary. New Bisync widgets, options, state/report handling and
domain validation live in dedicated companion modules. No I/O or transfer engine
logic is added to the controller.
