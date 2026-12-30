# Transfers

## Transfer queue

**Queue** lists all active transfers, including direct starts and transfers
started from a review. Direct starts occupy a slot only while running.
They have no pending entry to restore on restart.

Use **Add to queue** or Shift+Enter on a saved profile to authorize one queued run with
a snapshot of its settings. The job can start as soon as the queue permits.
Adding jobs requires no separate confirmation.
Edits and profile removal leave those jobs intact.
The profile list keeps the saved operation in the Operation column. For a
running or finished transfer, State identifies a different operation as
specific to that job or flags other changed settings. Transfer details use
the same comparison against the current profile, ignoring name changes.

Temporary transfers can be queued from a completed review or saved for later
review. A draft cannot launch. While another transfer is active, only the draft
option is available for a new temporary transfer. Review a draft from **Queue**
when no transfers are running. Approval releases the same entry in place.
Bisync requires a profile and never implicitly selects resync.

Select several profiles to add one atomic batch in display order. A stale
profile, a different configuration or insufficient space rejects the entire
batch. **Add to queue again** rechecks the exact retained history row and
the saved profile before admission. Repeating a temporary transfer creates
a new draft ID and requires another review. Exclude previews, active transfers,
legacy additions-only executions and one-time Bisync resync operations.

Due [schedules](SCHEDULING.md) join the queue in their own slots. Explicit
pause prevents both kinds of dispatch. The default restart pause applies
only to restored manual jobs unless a launch outcome is uncertain.
Hold, release, removal, clear and the exit prompt concern manual jobs.
Moving a scheduled row affects its position in this session. Disable the
schedule to withdraw automatic work. A queued manual copy is independent.

By default jobs continue after a failure. A failed manual preflight retains
the job for explicit release. The pause-on-error policy can stop dispatch
for the whole queue. A failed schedule also requires its own reactivation.
The batch summary counts each attempt once, including failures during
preparation or launch. Releasing a blocked job allows a new attempt.
Restarting the application does not repeat earlier notifications.

**Run directly** or Ctrl+Enter starts one profile with a compatible free slot.
It preserves the queue's pause state and does not consume any pending job.
A blocked direct start never falls back to queueing. Previews and explicit
Bisync resyncs stay exclusive.
Closing the application ends supervision and scheduling.

**Preferences > Transfers** controls job concurrency (1–8, default 1) and
the aggregate transfer bandwidth in bytes per second (default 0). Each
rclone process receives the smaller positive limit of its profile and
the global budget divided by the configured slots, rounded down. Fewer
slots are available if the budget is less than one byte per slot. With
no global budget, retain the original profile arguments. Running jobs keep
their launch options. Changing either preference defers new admissions
until all those jobs exit. Mount traffic is separate.

The worker scans in list order for the first compatible job. Two readers
can share a directory. Writers reserve their entire directory trees, including
Move sources, both sides of Bisync and both backup locations. Reading a Union
remote can populate a `:writeback` upstream. Copy and Sync therefore reserve
that upstream's effective directory for writing while allowing shared reads
of the other source directories.

Matching profile IDs always wait. The waiting row names the blocking job. Other jobs can
pass it only if they are independent of earlier waiting jobs as well.
A reader therefore waits for a preceding writer that will produce its input.
Enter and Cancel transfer target the selected run by its ID.

## Transfer profiles and direct runs

For initialization, two-way deletion/conflict rules, recovery and defaults, see
the [Bisync safety and usage guide](BISYNC.md).

Choose **File > New > Transfer profile** (`Ctrl+T`) or open **Add transfer** from
the list context menu in **Transfer profiles**. Right-click, `Shift+F10` or the Menu key
opens the context menu, including when the list is empty. Choose Copy, Move,
One-way sync or Bisync, an absolute local source/destination or an existing named remote,
and directory paths. The contents of the source directory are transferred.
Remote paths are relative to the selected remote. In the editor, `/test` and
`test` both select its `test` directory; `/` or an empty remote directory selects
its root. Stored paths remain relative. An empty backup directory disables
version backups regardless of the backup location selection. Choosing the root
of a remote for backups puts `/` in the field to distinguish it from disabled
backups. For example, selecting the root of an SFTP remote named `archive`
stores each run's versions under `archive:<run-id>`, relative to the user's
home directory. This also applies to both Bisync backup directories.

The folder button opens the Windows picker for **Local folder** and
the [remote directory picker](manual-en.md#choose-a-directory-on-a-remote)
for an available remote. This includes temporary transfers and both Bisync
backup directories. Changing the location or cancelling the picker preserves
the directory text. Profiles remain bound to their
configuration UUID and remote UUIDs across restart; selecting another config
cannot redirect them.

Choose **Duplicate...** (`Ctrl+D`) from the profile list to start with the
selected profile's settings. The proposed name is selected for replacement.
**OK** validates the edited copy as a new profile. Its history and Bisync
comparison state start empty. Initialize Bisync separately for the copy.
Any schedule keeps its trigger settings and starts disabled. The original
profile and its schedule are unchanged.

Rclone handles junctions, symbolic links and hardlinks. Its local backend
skips source junctions and symbolic links by default. Configured link options
can change that behavior. A transfer can copy the active rclone configuration if
it falls within the selected source and filters. See
[rclone's local filesystem documentation](https://rclone.org/local/#symlinks--junction-points).

Local transfer directories must be separate from mount caches, including current
and previously recorded custom cache directories. A directory inside a cache or
containing one is refused, even when the mount is stopped. Other directories
beside the cache remain usable.
Cache checks apply through Alias, Crypt, Chunker, Hasher, Combine and Union,
including inline `:local:` paths and connection-string options. Hasher checks
the effective upstream directory, including the selected subdirectory. Combine
checks the selected branch, or all branches when the transfer uses its root. When
rclone filename encoding can change the selected subdirectory, btClone checks
the entire affected branch. Union checks the effective directory in every
upstream, including read-only, no-create and writeback entries. btClone rejects
ambiguous local roots when filename encoding could redirect a transfer.
Check both the configured path and the selected subdirectory, including for
named Local remotes, nested aliases and backup directories.
btClone rechecks cache overlap immediately before launching rclone.

Move previews include source removals for files already identical at the
destination. The source files are removed during the actual Move. A failed or
incomplete preview cannot authorize a start from the review. Metadata updates
to the filesystem root have no relative-path row. Reported child-directory
updates remain visible.

WinFsp is not required for transfers. Transfers, previews and profile edits
can run alongside mounts. Parallel access can conflict with open files or
pending uploads, and changes may appear in the mount with a delay. Avoid changing
the same files through the mount during a transfer. btClone coordinates changes to the selected config source and its protection
with active workloads.

The profile tab and the temporary transfer area show a native progress bar
while a transfer runs. The bar uses measured rclone byte counts and stays
indeterminate when a percentage is unavailable. The profile bar identifies
the running profile by name. If there are several running profiles, it follows
the focused running row. The bar disappears when the run ends. Its result
remains available in the profile list or the temporary transfer measurements.

If configuration-dependent actions are disabled, btClone automatically checks
the configuration when either transfer tab is active, even without a selected
profile. Related errors during preparation or profile editing also trigger a
check after the current dialog closes. Checks wait until no transfer or modal
input is active.
A worker reads and validates the same selected source; successful readback
restores the available profile commands. Automatic recovery tries once
per blocked episode. If the source remains unavailable, open **Configuration**
from the profile list context menu or **Tools** to reload or resolve the
problem. If rclone is unavailable, choose **Installations** from either menu.
Saved profiles and history are retained.
Review and confirm any change to the resolved configuration source.

**OK** closes the editor only after validation and saving succeed. If an error
appears, dismiss its separate selectable dialog to return to the same editor
with all inputs preserved. Invalid directory paths and non-numeric input restore
focus to the affected field; an incompatible backup location restores its location choice.
There is no validation text field in the editor.
Correct the fields and try **OK** again, or choose **Cancel** to discard the draft.
A failed or cancelled edit preserves the previously saved profile. While saving,
inputs, OK, Cancel, Escape and window close are temporarily blocked.

Save and select the profile. Choose **Run directly** to start it immediately
or **Add to queue** to save a job with the profile's settings. Both use the
current configuration at launch.

To preview the changes first, choose **Show preview** in the profile's
context menu or press Ctrl+Shift+Enter. This runs a fresh rclone `--dry-run` and shows a
native progress dialog with observed comparison counts. The total comparison
work is unknown, so the indicator is indeterminate. Cancel, Escape and window
close request cancellation and keep the dialog open until completion is observed.
After a successful, validated preview the selectable review opens automatically;
no transfer starts yet. Read the selectable source,
destination, config file, operation, comparison counts and deletion limit.
**Run directly** and **Add to queue** require the same validated preview.
Queueing rechecks the saved profile and retains its reviewed settings and
configuration source in a new job. **Cancel** is the default.
Cancelling either dialog never starts a transfer. Choosing **Show preview**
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

Starting or queueing from a preview more than five minutes old warns that the
preview may no longer be accurate. **Refresh preview**, the default, runs a new
dry-run and opens a fresh review. **Run transfer anyway** proceeds through the
usual start checks. For queue requests, **Add to queue anyway** continues
with queue admission. **Cancel transfer** closes the prompt and the review.
Incomplete or ambiguous reports and unreadable lists block both actions. An incomplete
preview with collected results can be inspected without granting execution
authority. File rows require matching structured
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
show the failure. Review any configuration warning and choose **Show preview**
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
unlimited). The editor displays live defaults for unset limits in older profiles.
Renaming alone preserves inheritance. When duplicating, only a change to the
limit itself makes an inherited value explicit. Other edits to the original
profile save the displayed values. History stays unchanged. New profiles leave filters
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
reopen the same run's error dialog. Open **Transfer details** in the profile's context menu to read it again.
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

Choose **Cancel transfer** and confirm with **Yes** to request cancellation.
The default is **No**. The UI waits for the owned
process to exit before reporting Cancelled. Already copied, overwritten, moved
or deleted data cannot be undone by cancellation. Inspect both endpoints before
retrying. **Add to queue** queues a new invocation. **Show preview** offers a
fresh preview. Exit remains blocked until the transfer has stopped. Hiding to
the notification area keeps supervision active.

Actual runs use rclone's retry and directory move behavior. The preview uses
the combined comparison report and a single attempt. Actual status comes from
rclone's exit code and measured JSON stats. Available status, history and
context actions are labelled native controls.

Rclone resolves remote backends and decides whether source,
destination and backup paths overlap. Missing encrypted credentials require
recovery in Configuration. See [Scheduling](SCHEDULING.md) for automated runs.

Dry-runs do not perform transfer writes. After restart an interrupted or
previously open preview shows **New preview required**. Select
the profile and choose **Show preview** after checking configuration readiness.
Actual interrupted transfers retain their unknown-outcome warning and require
inspection of both endpoints before a fresh preview. Existing history is retained.
