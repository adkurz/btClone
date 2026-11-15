# Transfers

For initialization, two-way deletion/conflict rules, recovery and defaults, see
the [Bisync safety and usage guide](BISYNC.md).

Open **Transfer profiles** and choose **Add transfer**. Choose Copy, Move or
One-way sync or Bisync, an absolute local source/destination or an existing named remote,
and directory paths. The contents of the source directory are transferred.
Remote paths are relative to the selected remote. In the editor, `/test` and
`test` both select its `test` directory; `/` or an empty remote directory selects
its root. Stored paths remain relative. An empty backup directory disables
version backups regardless of the backup location selection. A local folder picker is
shown only when the corresponding source, destination or backup location is
**Local folder**. Selecting a remote hides that picker; switching back shows it
again without changing the directory text. Profiles remain bound to their
configuration UUID and remote UUIDs across restart; selecting another config
cannot redirect them.

Local source, destination and backup trees must contain no junctions or other
reparse points, including dangling links and links inside excluded subdirectories.
btClone also blocks hardlinks to its own configuration files, backups and work
files. Hardlinks between ordinary transfer files are supported.
Local backends reached through a named remote or wrapper must have `copy_links`
and `links` disabled. The application refuses unsafe settings rather than changing
your configuration. Correct the directory/settings and prepare a fresh preview.
Inspection is read-only and limited to 250,000 entries, 4,096 pending directories,
256 directory levels and a 30-second budget checked between metadata operations.
If a tree cannot be checked within those bounds, choose smaller directory trees
or correct access permissions. Source/destination/backup roots are checked again
before launching rclone. Stop independent writers throughout the operation: these
checks do not lock out another program that creates links during a running job.

Move previews include source removals for files already identical at the
destination. Previewing preserves those files; only an explicitly confirmed
Move removes the sources. Failed or ambiguous comparison/deletion reports still
block approval or a successful result. Metadata updates to the filesystem root
have no relative-path row; reported child-directory updates remain visible.

WinFsp is not required for transfers. Existing mounts may keep running while
profiles are saved and previews are prepared. After you confirm the transfer
review, a running mount triggers an additional **Yes/No** warning, with **No**
as the default. **Yes** permits only this start; **No**, Escape or closing the
warning starts no transfer. Stopped/retained profiles do not trigger the warning.
Parallel access can conflict with open files or pending mount uploads;
overwrites, moves and deletions can lose data, and mount listings may update
with a delay. Avoid changing the same files through the mount during a transfer.
The mount and its cache remain untouched. Configuration/source/protection changes
remain guarded, and a second transfer or new mount cannot start during a transfer.

If configuration-dependent actions are disabled, btClone automatically checks
the configuration when either transfer tab is active, even without a selected
profile. Related errors during preparation or profile editing also trigger a
check after the current dialog closes. Checks wait until no transfer or modal
input is active.
A worker reads and validates the same selected source; successful readback
restores Add/Edit/Review and start as applicable. The separate **Check configuration**
menu action and button have been removed. F5 / Ctrl+R deliberately retries a
blocked configuration. Automatic recovery tries once per blocked episode, so
closing an unresolved recovery dialog does not repeatedly reopen it.
No job starts and no previous review authority is restored. If the source is
missing, locked, changed to a different location/protection mode or otherwise
unavailable, Configuration opens with its existing recovery/selection actions.
If rclone itself is unavailable, Installations opens. Saved profiles and history
are retained. Review and explicitly accept any source/protection change; the
manager never silently follows another default configuration.

**OK** closes the editor only after validation and saving succeed. If an error
appears, dismiss its separate selectable dialog to return to the same editor
with all inputs preserved. Invalid directory paths and non-numeric input restore
focus to the affected field; an incompatible backup location restores its location choice.
There is no validation text field in the editor.
Correct the fields and try **OK** again, or choose **Cancel** to discard the draft.
A failed or cancelled edit preserves the previously saved profile. While saving,
inputs, OK, Cancel, Escape and window close are temporarily blocked.

Save the profile, select it and choose **Review and start** from the Transfer menu
or its matching context action. This runs a fresh rclone `--dry-run` and shows a
native progress dialog with observed comparison counts. The total comparison
work is unknown, so the indicator is indeterminate. Cancel, Escape and window
close request cancellation and keep the dialog open until completion is observed.
After a successful, validated preview the selectable review opens automatically;
no transfer starts yet. Read the selectable source,
destination, config file, operation, comparison counts and deletion limit. Start
requires explicit confirmation; Cancel is the default. A preview expires after
five minutes or when settings, configuration or executable identity change.
Cancelling either dialog never starts a transfer. Choosing **Review and start**
again always creates a fresh preview, including after cancellation or failure.

The review contains **Summary** and **Planned changes** tabs. **Ctrl+F** opens
the name/path search on Planned changes. The first column is **Name**; **Changes
on** explicitly identifies **Source** or **Destination**, followed by Action,
Type, Size and Relative path. Size follows the General size display preference
(Standard, Bytes, KB, MB or GB) and selected language. It shows the incoming file
size for creation/overwrite and the removed file size for deletion. Missing or
conflicting observations stay Unknown; directory size cells are empty and do
not claim recursive totals. Sizes are preview observations and may change before
execution. Moving with overwrite backups can report Unknown when rclone's old
and new file-size events cannot be distinguished. A move can have two rows for
the same file: creation or
overwrite at Destination and removal after success at Source. Copy does not
classify destination-only items as deletions. Filter by action, files/directories
and affected side; use the labeled Sort by/Sort order choices with the keyboard.
The item count includes directory grouping rows and separate actions.
Use the standard list navigation keys, Enter or **Item details** for selectable
endpoint/relative-path details. Shift+F10/Menu key and right-click expose the same
item-details action. Searching and loading preserve focus.

**Contains changes** directory rows group affected descendants. They do not claim
that the directory itself will be created or deleted. Explicit directory actions
come from rclone's structured dry-run operations, including empty destination
directory removal where supported. Existing empty-directory transfer settings
remain unchanged; this feature does not enable creation of empty source directories.

After five minutes the current list remains readable, but Start is unavailable.
Choose **Refresh preview** to run a new dry-run and review its results explicitly.
Refreshing does not start a transfer. Incomplete/ambiguous reports or unreadable
lists also block Start. An incomplete preview with collected results can be inspected
without granting execution authority. File rows require matching structured
rclone operation evidence; unusual control/format characters and unsupported
reporting fail safely instead of displaying altered filenames.

The catalog is temporary private application state, separate from history and
diagnostics. Collection is limited to 1,000,000 entries, 256 MiB of SQLite pages,
32 KiB per UTF-8 path and 256 path levels. It loads 256 rows at a time with at
most eight cached pages and eight pending page requests; queries have a five-second
execution budget. A limit is an incomplete preview, never a silently shortened
complete list. The next preview, actual start or normal application exit deletes
its catalog; startup removes recognized abandoned catalogs under the instance guard.

The review and history details use compact English/German summaries without
internal UUIDs. Deletion counts close the corresponding file-count section.
After successful preview validation the state is **Ready to transfer**; starting
still requires your confirmation. The review window omits the process exit code;
errors remain visible, and history details retain the code for diagnosis.
Preview deletions are estimates; no files have
been changed by the preview. Preview summaries show **To transfer** and
**Files to transfer**; new and differing files determine the planned file count.
Speed and remaining time are omitted from preview details. Comparison counts and
errors describe the checks already performed; source removals use future wording.
Actual transfer details retain measured speed, progress and completed files, plus
actual observed deletions, including an explicit unknown value when unavailable.
Source/destination paths, settings, limits, backup location, results and safe
error messages remain selectable. Dates and decimal size/rate values use the selected
language. The settings show Unlimited, Blocked (0), Disabled or All files where
appropriate instead of empty fields or unexplained numeric conventions.

A successful rclone exit alone does not make a preview ready. If final validation
detects a changed configuration (for example after OAuth token renewal), the
preview is recorded as failed with its observed counters and exit code retained.
The same configuration is reloaded on the worker, and the native status/history
show the failure. Review any configuration warning and choose **Review and start**
again. The rejected preview cannot authorize execution.

Copy can overwrite files. Move removes files from the source after copying.
One-way sync can delete destination-only files. New profiles show actual default
values read from the selected rclone installation. Rclone currently defaults to
unlimited deletions. Set **0** to block deletions,
**-1** to explicitly allow unlimited deletions or a positive number (up to
1,000,000) to cap them. Existing profiles keep their saved limit.
After changing the limit, save and preview again. Rclone enforces any finite
limit during execution, using rclone's default deletion timing. Local and
remote content can change after preview, so the report is not a snapshot or a
transaction. Stop independent writers before starting. Do not use production data
to learn destructive behavior.

Optional include/exclude patterns use rclone syntax, one per line. Empty include
patterns leave all files eligible for inclusion. Exclusions take precedence
over matching inclusions. When include patterns are present, files matching
none of them are also left out. Previews and actual runs apply the same rules,
including scheduled jobs.
Before opening the profile editor, a worker reads public defaults through
the selected executable's authenticated loopback `options/info` API. Numeric
bandwidth, concurrent file-transfer/checker and sync deletion inputs are filled;
checksum comparison also starts with the upstream default in new profiles. There
is no hardcoded 4/8 fallback or default cache. Later rclone changes therefore apply
to newly created profiles. Save stores the shown values, so existing profiles,
including former 2/4 settings, retain their values across restart and rclone updates.
Numeric inputs cannot be left empty. Bandwidth is bytes per second (zero is
unlimited). Old unset fields are filled from live defaults when editing and become
explicit only on Save; old history stays unchanged. New profiles leave filters
and backup empty, matching rclone's default behavior. If metadata is unavailable
or outside supported numeric ranges, or if rclone supplies an unrepresentable
bandwidth timetable, the editor reports the problem instead of guessing values.
The optional backup directory
must be separate from source and destination on the destination filesystem.
Each actual run adds a unique UUID directory there to preserve previous versions
when the provider supports the requested operation. No backup directory means no
version backup; no guarantee is made for unsupported server semantics.

Rclone's normal post-copy checks remain enabled. Checksum comparison additionally
selects `--checksum`; a saved disabled comparison sends `--checksum=false`, so a
future upstream default change cannot alter that saved setting. Where no common checksum exists, rclone falls back to size
only, as the option explains. A backend may not provide a total, rate or ETA:
the UI displays **Unknown**, with no invented percentage. Measured bytes, totals,
throughput and ETA appear in the profile row. btClone keeps the newest 200
history entries across previews and transfers, including failures and
interrupted runs. It also keeps the last result of each saved profile, even
if that result is older. **Older runs** opens those older results, and
**Newest runs** returns to the latest page.

Sizes automatically use decimal KB, MB or GB (1 KB = 1,000
bytes, 1 MB = 1,000,000 bytes, 1 GB = 1,000,000,000 bytes). Values have exactly two
localized decimal places, rounded half up, and include their unit directly after
the number; column headings contain no unit. A rounded 1,000 KB/MB advances to the
next unit. KB is the smallest and GB the largest displayed unit, so very small
files can show 0.00 KB. Speed uses the same format per second. Stored byte counts
and precise saved bandwidth limits remain unchanged.

Under **Tools > Preferences > General**, **Size display unit** offers
**Standard (automatic)**, **Bytes**, **KB**, **MB** and **GB**. The default retains
automatic selection. A fixed unit always uses that unit, even for very small or
large values; all modes round to two decimal places. Successful **OK** or **Apply**
updates measured sizes/rates immediately and subsequent preview/review/history
details use the same selection. The saved choice survives restart. **Cancel**
discards changes since the last successful save; a failed save retains the draft
and previous display. Existing settings are preserved through a backed-up database
upgrade. Bandwidth settings continue to show their precise saved limit.

Failed previews and transfers automatically open one error dialog with selectable
details. Closing it, refreshing, retrying, deleting a profile or restarting does
not remove the recorded error. Preparation and process-start failures also retain
their safe error category. A failed configuration readback cannot consume the
original completed result or authorize an old preview. Repeated polling does not
reopen the same run's error dialog. Open **Transfer > Details** to read it again.
The native read-only text is selectable and remains available after restart.
The guidance and diagnostic categories are localized. The history records up
to 12 distinct categories or recognized HTTP error status codes. It stores no
rclone error text, provider response bodies or diagnostic filenames. When
rclone emits a final failure summary, its category or status can displace a
later entry. Details indicate when diagnostic information is unavailable.
The upgrade removes previous free-form diagnostics from the active database
while keeping the runs, exit codes and counters.
Equal observed byte counts alone do not prove success: rclone's exit code,
comparison errors and measured transfer errors still determine the result.

Use **Cancel transfer** to request cancellation. The UI waits for the owned
process to exit before reporting Cancelled. Already copied, overwritten, moved
or deleted data cannot be undone by cancellation. Inspect both endpoints before
retrying. **Review and start** always creates a fresh preview; there is no automatic
job replay: `--retries 1` keeps combined reports free of retry duplicates and
requires a fresh review before another attempt. Rclone's low-level request
retries use its defaults. Exit remains blocked until the transfer has stopped; hiding
to the notification area keeps supervision active.

Each run has a 24-hour supervisor deadline. A run exceeding that deadline fails
with its partial-result history preserved and requires a fresh preview. Split
very large jobs into smaller scopes if necessary. Connection/idle timeouts and
backlog size use rclone defaults. Required instrumentation (private JSON stats
and combined reports) and the `DirMove` exclusion for observable per-file move
reports remain application safety requirements, not editable tuning presets.

After a crash/restart, interrupted runs retain partial metrics and require review.
They never restart automatically. Removing a profile preserves local/cloud content
and history. Missing encrypted credentials require recovery in Configuration;
plaintext profiles do not need a dummy password or Windows credential entry.
Overlapping/link-based directories and application/configuration storage are
refused. Crypt/chunker paths reserve their entire backing root for collision
checks. All menus work with the keyboard, including the focused row's Shift+F10
or Menu key. See [Scheduling](SCHEDULING.md) for automated transfers.

For WebDAV, the overlap check includes the directory in the configured server
URL as well as the profile directory. Different credentials, vendor settings,
schemes or ports on the same host do not make overlapping paths safe. Backups
must also be separate from both endpoints. Ambiguous URL paths are rejected.
For backend types whose root mapping is not understood, different definitions
of the same backend are conservatively unavailable for a direct transfer;
use separate directories under one base remote for a shared filesystem, or
explicit separate jobs through a local staging directory for distinct accounts.
This does not change saved profiles. Server-side aliases, redirects and shared
exports across different hostnames or backend types remain outside automatic
collision detection.

Dry-runs do not perform transfer writes. After restart an expired/interrupted
preview shows **New preview required**, with no uncertain-write warning. Select
the profile and choose **Review and start** after checking configuration readiness.
Actual interrupted transfers retain their unknown-outcome warning and require
inspection of both endpoints before a fresh preview. Existing history is retained.
