# Bisync transfer profiles

Choose **Bisync (bidirectional synchronization)** in a transfer profile. Source
means rclone Path1; destination means Path2. Both sides can receive copies,
overwrites, renames and deletions. The same source/configuration UUID, remote
UUID, transport trust, local-tree protection and encrypted/plaintext launch rules
as other transfers apply. WinFsp is not required.

For the first run, choose **Transfer > Initialize / resync Bisync** (also in the
profile context menu, including Shift+F10/Menu). The context action appears only
for Bisync profiles, immediately after **Review and start**. Choose the version
preference, then read the summary and **Dry-run report** before explicitly starting. The
default preference delegates to rclone; currently resync prefers Path1. Resync
merges the trees and rebuilds the baseline; it can resurrect deleted files.
It is a one-time property of that reviewed run, never a saved recurring option.
Cancel starts nothing. Refreshing a resync preview preserves its selected mode.

Use ordinary **Review and start** for subsequent runs. Schedules support ordinary
Bisync with the existing explicit automatic-execution consent. They never run
an initialization/resync automatically. Missing state, errors or interruption
pause the schedule; review the error, recover deliberately and re-enable it.

## Defaults and overrides

The profile's Conflict winner, Conflict loser and Final listing check lists
preselect concrete defaults read from the selected executable's `bisync --help`
on the worker whenever the editor opens. Bisync does not expose these through
the structured `options/info` API. The bounded help parser accepts only explicit
supported defaults for those flags; missing, duplicate or unsupported values
show the existing defaults-unavailable error instead of guessing. No defaults
are hard-coded. The native choices use the existing English/German labels.
Saved overrides remain selected, even when they equal today's default.
An unchanged inherited selection remains unset in storage/CLI arguments, so
opening and saving a profile does not pin it to the current rclone version.
Other empty inputs and the separate one-time resync preference keep their
existing delegation behavior.

Empty Bisync options are omitted from the command. btClone does not add a
recommended Bisync preset or turn on Force, recovery, access tests, empty
directories or automatic conflict resolution. Comparison, conflict handling,
listing checks, deletion protection, lock expiry and retries use the selected
rclone's defaults. In the tested rclone 1.75.2 these include size/modtime
comparison, preservation of both conflicting versions, final listing checks,
a 50-percent deletion guard and locks that never expire automatically.
These are rclone defaults, not hard-coded btClone fallback values.

The Bisync percentage input is separate from one-way sync's file-count limit.
Leave it empty for the rclone default or explicitly select 0 through 100 percent.
Force is available when you deliberately want to override rclone's deletion and
all-files-changed checks. All supported conflict winners, loser actions, suffixes,
comparison modes, listing-check modes, recovery/access/hash/empty-directory
switches and lock expiry are exposed as typed options. Invalid combinations or
durations are reported by rclone, not silently corrected by btClone.
The former small transfer/checker concurrency ceilings are removed; positive
signed-64-bit values are accepted, retaining native numeric validation.
Bisync has no additional btClone whole-job duration limit; rclone's request
timeouts and explicit user cancellation still apply.

The existing version-backup directory is Path2's `--backup-dir2`. Bisync also
offers a separate Path1 directory using `--backup-dir1`. Each must use its side's
filesystem and remain disjoint from both transfer trees and the other backup.
Actual runs place versions below their run UUID; backups are off by default.
Different remote selections can refer to the same filesystem through aliases;
rclone validates backup filesystem compatibility rather than btClone requiring
equal endpoint UUIDs. The existing overlap and protected-path checks still run.

### Access-check files must already exist

**Check access using the test file on both sides** enables rclone's optional
`--check-access` safety check. It does not create test files. Before enabling it,
verify that both endpoints are the intended, accessible directories and place
a file named `RCLONE_TEST` at the same relative location on each side (for example,
directly in both sync roots). Empty files are sufficient. If **Access-check
filename** is set, use that name instead. Include/exclude filters must leave the
files visible. Multiple markers must have matching relative paths on both sides.

This prerequisite also applies to **Initialize / resync** and its dry-run.
`Access test failed: Path1 count 0, Path2 count 0 - RCLONE_TEST` means that neither
listing contained the expected visible marker; it does not by itself establish
an authentication or configuration failure. Check endpoint availability, marker
placement and filters. After correcting the cause, explicitly run **Initialize /
resync**, review the new dry-run and start only after reviewing its proposed
changes. Repeating resync without correcting the markers will fail again.

The profile editor explains this prerequisite, and failed-run details provide
English/German correction guidance when the recorded error category identifies
a Bisync access check failure. btClone never creates markers or
disables the check automatically: either could hide an unavailable or incorrect
endpoint. Configurations and existing comparison/recovery files are preserved.

## Comparison state and recovery

btClone stores rclone's durable comparison files in private application state,
isolated by configuration/profile UUID and endpoint/filter/comparison scope.
This `--workdir` routing prevents distinct profiles/configurations from sharing
baselines and protects listing filenames; it does not alter Bisync algorithms.
Existing standalone rclone work directories are not imported or modified.
State survives restart, cancellation and profile deletion. Changed endpoint
paths or filters get a distinct scope. The scope includes effective local roots
and the configured WebDAV location on either side, including behind wrappers.
Changing a WebDAV URL, including its port or base directory, therefore selects
a distinct scope even when the remote name and profile stay the same. A scope
without a baseline requires deliberate resync. Listings in earlier scopes are
preserved. Changes to server routing or account access behind an unchanged
location still require reviewing the underlying data and refreshing the baseline
when the data tree changed.

Profiles with WebDAV on either side need one fresh baseline on upgrade from a
version that did not record the WebDAV location in the work scope. This also
applies to profiles with both kinds of filter when upgrading from a version that
could let an include pattern override an exclude pattern. Use **Initialize /
resync Bisync**, review the dry-run and explicitly start the resync. If the
schedule paused, enable it again after resync succeeds.

Before ordinary previews, only disposable `*.lst-dry*` files from previous previews
are retired, and not when a session lock is present. This avoids a real rclone
edge case: a resync preview can leave dry listings that make a later ordinary
preview appear initialized despite absent actual listings. Real `.lst` files,
recovery files and locks are never cleared as a repair. The worker fingerprints
retained state before preview and refuses Start if it changed during review.
This is a preflight check, not a lock against every independent writer.

The **Check only** final-listing option uses an isolated private copy for its preview.
Rclone can rename comparison listings when that check fails, even with dry-run
enabled; only the disposable copy may be changed. Original listings, backups,
locks and existing dry files remain untouched. Copies are removed after the
preview exits, including failure/cancellation, or at startup after an interrupted
application. Start still requires unchanged original state and explicit approval;
actual check-only execution uses the original state. Other comparison and
recovery options retain their existing behavior.

When **Recover** is explicitly enabled, a preview also creates private disposable
dry-run copies of the retained `.lst-old` backups. This supplies rclone's dry-run
recovery names without restoring or changing the actual comparison baseline.
A valid pair can therefore be reviewed even when one or both current listings
are missing. Missing/corrupt backups still fail; cancelling or refreshing does
not authorize recovery. A changed retained backup revokes Start, and only the
confirmed actual run performs recovery without resync. These copies follow the
same session-lock and stale-dry-file policy above.

Cancellation terminates only the owned process tree and waits for observed exit;
completed changes cannot be undone. Rclone can retain a lock after forced
termination. Inspect the recorded error and verify no other session is running
before deliberately using rclone's lock-expiry option (for example `2m`).
Recovery/resilient flags remain opt-in. btClone never deletes a lock, automatically
selects resync, blindly restarts uncertain work or discards recovery evidence.

## Review and accessibility

Rclone Bisync has no `--combined` logger. Its native selectable **Dry-run report**
therefore replaces the directional Planned changes table. It also appears in
the initially focused **Summary**, so proposed files are available without
switching tabs. Both views explain that rclone can omit changes or leave their
direction unclear. They also indicate when the displayed report was shortened.
The report uses actual rclone JSON message/object fields. Recognized structured
dry-run operations retain their complete relative file/directory paths, including
long and quoted names, using the same path-framing validation as other transfer
previews. Unsafe control characters or traversal cannot authorize a start.
Free-form messages and other object fields retain sensitive-value redaction;
upstream English messages retain their original language. No artificial zero
counts or inferred action directions are displayed. A successful rclone dry-run,
fresh source/executable/profile validation and explicit manual consent authorize
Start; an unrelated one-way catalog is never used as Bisync evidence.

Both views put deletion messages with matching copy evidence at the top for
review. The match uses structured dry-run operations for the same relative file
path or for a copy into a subpath of the directory to be removed. A skipped copy
can leave a directory empty during the preview that would be filled by the real
transfer. A conflict resolution can also genuinely delete one version before
copying the other. Review both sides. The match alone does not identify the
affected side or guarantee what will happen.

In local tests with rclone 1.76.0, the same structured delete event described a
deletion on either side. Conflict renames could omit the copies that would follow
them, and Resync copy events did not identify their destination. See
[the dry-run comparison](adr/0011-bisync.md#directional-dry-run-evidence--2026-11-10)
for the tested cases.

A preview remains an estimate. Stop other writers to the same trees. Measured
statistics stay scoped to the owned job. The session-only report shows at most
2 MiB of rclone text. Matching retains validated copy paths in memory for the
preview, including paths whose messages are omitted from the display.
Error history keeps bounded diagnostic categories and recognized HTTP error status codes.
Summary, keyboard actions, default Cancel and focus restoration remain native.
All btClone labels and explanations are available in English and German.

Upstream contracts: [Bisync manual](https://rclone.org/bisync/),
[command options](https://rclone.org/commands/rclone_bisync/),
[selected-version defaults](https://github.com/rclone/rclone/blob/v1.75.2/cmd/bisync/cmd.go),
[dry listing handling](https://github.com/rclone/rclone/blob/v1.75.2/cmd/bisync/operations.go).
