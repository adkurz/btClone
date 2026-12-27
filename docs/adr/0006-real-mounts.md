# 0006: Real mounts, scoped ownership and conservative stopping

### Current launch policy

Manual Mount, Remount and enabled login automount use the same launch path.
Use current definitions and the profile's retained cache, reserving the
target and the cache for the owned process. Rclone decides how to resume cached
uploads. The separate retained-write review and historical cache compatibility
checks described below are superseded. The existing status observations and
explicit cache deletion remain applicable. Unset tuning options use rclone
defaults, including for new profiles.

Date: 2026-10-16. See [Testing](../TESTING.md) for verification.

The VFS cache mode displays localized labels and stores the canonical rclone
mode. The available modes and profile validation are defined by btClone.

Recovery-identity invariant, corrected on 2026-10-18 in both protection modes:
retaining only the
outer target/cache paths does not preserve rclone's effective VFS cache identity
after a remote rename. Resume can open a new inner namespace, report no pending
writes and clear the run record while the old dirty payload remains unuploaded.
The correction below supersedes the original outer-path-only recovery contract.
No automatic cache migration or deletion is authorized.

Exceptional starts use an optional failure continuation in the existing serialized
worker-result delivery. The exact pending configuration view still arrives first;
mount cleanup then clears the start flag and marks rows for the next idle
worker inspection before the original sanitized error is displayed. Native
actions remain unavailable until measured rows arrive, even if no process remains.
No cleanup terminates a process, changes a retained run or clears cache data.

Background observation batches now pass through a worker-owned `MountActivity`
reporter. It logs safe issue codes once per profile/fault transition and records
verified healthy checks after a fault. Failed log writes retain a bounded
200-event retry queue and a truthful storage error; they never suppress the
measured mount result or alter recovery intent/cache data. GUI delivery uses the
existing serialized result queue, without modal errors or repeated announcements.

The existing `Controller` and `MountController` UI coordination modules have
a narrow size exception for this focused correction: splitting native
menu/operation lifecycle ownership would expand its behavioral scope. New fault
classification, coalescing and persistence retry logic lives in the separate,
small `mount_activity` infrastructure module rather than enlarging those duties.

Profiles have independent UUIDs and configuration/remote UUID references in a
bounded, nonsecret `mounts.sqlite3` database. UUID references survive renames;
rclone's name-dependent cache namespaces require the additional guard below.
Remote rename retains profile references; remote deletion requires removal of
referencing profiles first. Other configuration bindings never retarget a profile.
The mount database is separate from the configuration and preferences databases. Its schema-v1
upgrade preserves existing profiles/runs. Unknown, foreign and corrupt schemas
fail closed.

Stopped profile editing remains available during background mount observations.
The editor's remote read queues behind the current worker operation, and Save
rechecks that profile's process and retained launch at the worker/store boundary.
Another profile's live process does not block this independent SQLite update.
Active/retained profiles, foreground work and shutdown keep their edit guards.
No configuration mutation, process stop or cache change is needed to edit an
unrelated stopped profile.

For Add, Edit and Duplicate, the mount editor owns one draft UUID until
the user cancels or the worker confirms the write. Keep the pending state
and labelled save status in the existing form so the native dialog owns
dismissal and the target controls retain their individual enablement.
Block repeated saves and dismissal while queued or saving. A failed save
restores editing in place. Refresh and select the saved row only after
success, so a failed refresh cannot trigger another write.

Adding a mount requires a remote from a fresh, verified configuration read.
When the read succeeds with no remotes, the native dialog directs the user to
the Remotes tab. The current configuration remains ready for remote creation.

Each mount has one hidden, unelevated foreground rclone process with a Job object
assigned before its initial thread resumes. Launch retains the verified executable,
original absolute configuration path, source context and protection-specific helper
policy. Plaintext does not initialize keyring. Executable handles protect validation
through launch; the running process keeps its immutable context. WinFsp remains
external. A replaced executable never redirects an existing process.

Current-user named semaphores reserve targets between managers. Drive probing
checks logical drives and DOS-device reservations. Automatic selection scans Z: to
D:. Folder mounts require a nonexistent leaf under a local non-reparse NTFS parent;
held ancestors prevent replacement and a private temporary empty directory proves
creation/deletion permission. Network mode is prohibited for folders. No selected
mountpoint is created or deleted by the manager.

The editor splits a saved folder target into its parent and leaf and stores the
joined absolute path in the existing profile field. The directory picker updates
the parent only. When duplicating a profile, typing or picking a different
parent recalculates the suggested leaf against saved targets until the user
edits the leaf. A fresh leaf suggestion uses the fixed-volume label formatter.
A leading underscore makes reserved Windows device names usable as folder names.

RedirectionGuard revision (2026-11-07): query the calling process's
`ProcessRedirectionTrustPolicy` before folder launch. Enforcement rejects
unelevated/user-created junctions, including the folder mountpoint; report
`MOUNT_REDIRECTION` before rclone starts or mount intent is recorded. Unknown
policy-query failures defer launch; audit mode permits it. Drive-letter mounts
remain available. Do not change mitigation settings or select a new target for
retained writes. See Microsoft's
[policy definition](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-process-mitigation-redirection-trust-policy)
and [query API](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocessmitigationpolicy).
Token-refresh tests use actual drive mounts; folder preflight and link rejection
retain separate positive/negative coverage without disabling OS protection.

Add mount reads the same policy on the worker after finding remotes. With a
folder target selected, the editor shows a selectable notice for enforcement or
an unreadable policy and leaves the target choice with the user. Keep the notice
in the existing form under a narrow size exception so it shares target
visibility, layout and keyboard order. The snapshot is advisory. The independent
launch check still applies, including to retained recovery.

Private cache directories use configuration UUID/profile UUID under the selected
root. A separate native semaphore also prevents copied profiles in another manager
from using the same live cache path. No two active mounts share a cache directory.
Held cache ancestors prevent replacement during that process lifetime. Imported
remote names pass the existing rclone-name validator before any CLI launch;
option-like names never become process arguments. Profile JSON has matching
encode/decode size limits, transactional schema creation and foreign-key checks.
Remote subpaths have no independent length cap. The entire ASCII JSON
record, including escaped characters, must fit in 416 KiB. Other fields
retain their 32 KiB budget. The launch check measures the complete quoted
Windows command. A rejected launch releases reservations and preserves any
previously retained cache. The two observed local VFS paths each allow up
to 32,768 characters with containment and identity checks.
Settings serialize into validated
rclone flags, with explicit presets and no arbitrary command input. Polling is off
by default; a nonzero interval requires `operations/fsinfo` to establish actual
`ChangeNotify` support for the selected remote/path. There is no backend allowlist.

The Windows volume label or network share uses the sanitized profile name.
Keep whole UTF-8 characters within the 32-byte rclone label limit and escape
commas for fixed mounts' FUSE option parser. Network drives use WinFsp's native
volume prefix to keep the share readable and the server component specific to the
profile. This lets profiles with equal labels mount concurrently.

Readiness requires the owned process, the `FUSE-rclone` filesystem and its
launch-specific WinFsp volume serial. Fixed mounts also require the exact
volume label. Network drives have an empty volume label and require the exact
UNC prefix in the WinFsp DOS-device mapping. The same identity is checked
after the process exits during normal stop. Missing or failed RC leaves a
degraded, owned mount, with unknown write-back and explicit restrictions.

Per-mount RC binds only to `127.0.0.1:0`, with a fresh random token represented by
a private htpasswd file. Tokens never enter CLI arguments or metadata. The HTTP
client ignores proxy environment/cookies, rejects redirects, bounds responses and
uses an operation route allowlist. No unauthenticated fallback exists. One bounded
drain thread per process consumes JSON log records and accepts plain startup
errors reported before JSON logging begins. The latest error record is available
for local display on startup failure or unexpected exit. The private RC endpoint
stays in the worker. Root refresh is real and nonrecursive.
Mount details shows the observed rclone error while the app is running. Its copy
action uses the step, safe cause, backend, executable version and available
status or exit code. Current pending-write failures can include the last
transfer error from the `core/stats` response
used for the error count, including when cancellation verification reads a
newer response. This evidence does not change upload, recovery or process
ownership decisions.
If the optional polling query fails, verify authenticated control independently
with `core/version`. A reachable controller keeps VFS diagnostics and root
refresh available for ready mounts on backends without polling support.

New mounts pass `--timeout 3m` to rclone to allow slow backend responses, such
as the server-side assembly of large Nextcloud uploads. The backend connection
timeout is five seconds. Local RC requests use separate deadlines.

Normal interactive unmount requires confirmation that files and applications are
closed. It checks the owned rclone's aggregate `vfs/stats` upload count and
`core/stats` for live uploads, including direct writes. The destination field
distinguishes uploads from download-only transfers. On a cached mount that
appears idle, a second `vfs/stats` after `core/stats` checks for writes queued
by a delayed WinFsp close. A failed recheck or a change in the reported cache
paths preserves the recovery record. Missing direction or
unavailable counters leave uncertainty. Queued writes and unknown status can
remain when rclone exits. Interactive unmount uses the aggregate checks and
retains a run for pending writes, current VFS cache errors, unknown counters,
a cache identity mismatch or previously observed open cache handles.

Windows session end can unmount when open writable files cannot be ruled out.
For a graceful stop of a writable cached mount with verified idle counters,
wait for the owned process to exit successfully and the filesystem to disappear.
Use the remaining stop deadline to verify the cache and metadata paths observed
before exit.
Rclone persists a Dirty flag for files that need write-back, including writes
queued after the last live sample. Require matching metadata for each data file
and an explicit `Dirty: false` for each metadata entry. A metadata entry that
meets that condition can stand alone. Drain buffered rclone log records before
the first unmount sample so earlier errors are part of the baseline. Clear the
run only when the scan verifies these conditions and rclone reported no new
error during the stop. The optional polling probe can report that the backend
lacks polling support without invalidating the stop evidence.
Pending writes, data without metadata, unreadable entries, unfamiliar metadata
and incomplete scans keep the record. The verification reads metadata only
and preserves all cache files. Older retained records have no recorded
clean-exit evidence and follow the existing resume path.
See [rclone's VFS cache item implementation](https://github.com/rclone/rclone/blob/v1.76.0/vfs/vfscache/item.go).

Writes can stream outside the cache with an unset, off or minimal cache mode,
so unsaved changes can be lost. A detected active upload still blocks
unmounting. For an uncached mount, a verified stop with available idle upload
counters can clear its run.

Cumulative rclone transfer errors remain visible in the failed count. A nonfatal
count is historical once no uploads remain and the VFS cache reports zero
errors. Asynchronous `writes` and `full` modes can also corroborate upload
cancellations with completed transfer records while writes are still pending.
Historical errors alone do not require user action. During a live failure,
matching aggregate counters and VFS queue entries with previous attempts
identify a waiting or running retry. With a healthy filesystem, no independent
mount fault, no fatal rclone error and a healthy cache, the status column
reports that retry. Rclone's failed count remains visible, and btClone still
revokes authority to relaunch the mount if its process exits.

The live upload display combines the per-mount VFS queue, active transfers and
successful transfer history. With the VFS cache off, the upload count uses
the active entries from `core/stats` and is unknown if a transfer's direction
cannot be determined. The display keeps only aggregate completions in memory
and resets them after a verified idle observation, which the UI shows as
**None**. Downloads and failed attempts do not contribute to progress.
The idle sample records the start and end of the accounting request. The next
history read uses the change in the success counter to reconcile completions
that overlap the request. Ambiguous completions leave the percentage unknown.
Incomplete history or unavailable RC details leave the percentage **Unknown**,
including when rclone prunes history between polls. The displayed rate sums
`core/stats` per-transfer `speedAvg` (rclone's smoothed current rate in bytes per
second) for active uploads on that mount. Rate and percentage can be available
independently. The upload display uses the existing status polls.

If the `vfs/stats` request fails, the status poll still tries `core/stats`.
The mount remains degraded and the UI shows any measured active upload bytes
and rate. The queue, total and cache state stay unknown. A usable `core/stats`
response keeps normal status polls running during this partial outage. Unmount
uses its own observations to block active uploads and preserve uncertain writes.

Periodic status probes detect cache handles without reading file contents and
report uncertainty for unreadable entries or budget exhaustion. A later
observation clears the handle status when the handles close. Metadata forgetting
still requires clear counters, a clear handle probe and a confirmed empty queue
on cached mounts. Retained-run resume streams the full cache with exclusive
probes and can be cancelled between entries. Rclone and Windows may still have
work to do after an application closes a file. Save and close applications
before unmounting. An unfinished write may be incomplete when replayed.

After the check, authenticated `core/quit` requests rclone's exit hooks. A bounded
wait observes process exit and disappearance of the identified filesystem. Timeout
keeps ownership and the application open; it never escalates automatically to a
kill. A running upload leaves the mount active so the user can wait and retry.
Force stop remains available for the owned launch during status checks and
foreground work. With explicit data-loss consent, a separate worker terminates
the captured process and its Job. Confirmation is scoped to that launch.
Login automount publishes the batch's profiles to the menus before starting
the processes, so their actions are reachable during readiness checks.
The normal worker reconciles the actual exit, retains the run and cache, and
disarms automatic recovery. A dead or unavailable local RC endpoint therefore
cannot prevent the emergency stop.
Every cache remains. Launch intent is durable before starting. Uncertain,
crashed, failed-after-launch or forced runs block ordinary reuse, edits and
removal pending recovery review.
See [ADR 0007](0007-mount-resilience.md) for automatic recovery and the manual
review required before resuming a retained launch. Closing the frame
asks to stop active mounts and retains the app when work or stopping is blocked
or cancelled.

An inactive retained profile can be forcibly removed from **Resolve problem**
after separate consent to permanently discard its cache. Launch and removal share a
same-user profile reservation across Windows sessions. The worker rechecks
ownership and records removal in the retained run before deleting verified
private profile leaves at default and recorded custom locations. Directory
and file handles protect traversal and deletion. Reparse points, hard links,
sharing violations and protected paths block cleanup. An interrupted cleanup
keeps the profile and inventory for a retry and disallows resume. After
cleanup the worker removes the run, recovery policy, profile and its cache
inventory in a single transaction. The operation uses local metadata and
leaves the Windows target and cloud data untouched.

**Delete cache** is available in the context menu for unmounted profiles.
It uses the same profile reservation, cache inventory and deletion checks.
If a run is retained, it stays non-resumable from the start of deletion until
cleanup succeeds. Success clears the run, retry state and historical cache
inventory while preserving the profile and its saved recovery preference.
Both cache deletion and force removal refuse a tree containing a registered
configuration, including when a Windows junction now points into that tree.

Remote changes can proceed with independent mounts active. Additive changes
leave existing definitions intact. Changes to existing definitions check the
dependency chains captured at launch. Publication checks the
live revision, takes a same-mode backup and compares the file
under a write handle before changing it. Observed concurrent updates abort the
write. Rclone may refresh tokens in the original configuration and its saves do
not share the manager's lock. The comparison cannot coordinate every interleaving
with a writer that has already loaded an older revision. Switching, rewriting or
changing the protection of the active configuration requires workload quiescence.
Backups, exports to new files and removal of verified unused work files can
proceed while mounts run. Coordinate independent writers during mutation.

API/source checks matched the selected external rclone 1.75.2 and were compared
with 1.75.1: [VFS RC](https://github.com/rclone/rclone/blob/v1.75.2/vfs/rc.go),
[Windows mount](https://github.com/rclone/rclone/blob/v1.75.2/cmd/cmount/mount.go),
[core quit](https://github.com/rclone/rclone/blob/v1.75.2/fs/rc/internal.go),
[remote features](https://github.com/rclone/rclone/blob/v1.75.2/fs/operations/rc.go).

## Interrupted-profile follow-up — 2026-10-16

The user reported an interrupted manager restart leaving an intact UUID-bound
profile permanently blocked. Read-only diagnosis confirmed matching configuration
and remote UUIDs, one retained run and changed configuration bytes. Separately,
configuration delivery did not refresh already-rendered mount names, and mount
confirmation calls supplied four arguments to a three-argument helper.

Mount now offers explicit, warned resume after a fresh configuration review.
Normal start still refuses uncertain intent. Resume retains the exact recorded
target/cache and immutable saved profile settings; automatic letters cannot fall
back to another letter. Both native manager reservations and a negative cache
handle scan are required. Missing caches, occupied targets, unknown probes,
source/protection failures and failed launches never clear the retained intent.
No existing process is adopted or terminated by name. Rclone itself reloads its
retained VFS cache with the same settings; queued writes may resume only after
the user's confirmation. This is not proof that partially written data survived
intact or that cloud conflicts can be merged. The original schema-v1 implementation
relied on confirmation for records containing only target/cache. The recovery
identity correction below supersedes that unsafe assumption.

The last clean stop reloads the current configuration through the normal source,
protection and credential checks to persist rclone's final token updates. At that
stage, startup refused unexpected source, protection or hash changes. Current
source and protection handling follows [ADR 0003](0003-configurations-and-recovery.md).
Configuration delivery refreshes mount labels on the GUI thread without I/O or
focus changes, including when profile loading finishes first. Recovery
confirmation is deferred out of the worker-result timer, following existing
native modal workflows.

Automatic recovery and login startup are specified in
[ADR 0007](0007-mount-resilience.md) and [ADR 0008](0008-desktop-integration.md).

## Retained cache identity — 2026-10-18

User-directed revision: remove the original historical launch-fingerprint gate
and the legacy-run missing-history gate. Rclone processes current backend options,
credentials and token changes. Neither changed definitions nor a supported,
revalidated executable update may invalidate recovery solely through a historical
comparison. Executable leases still verify the currently selected binary for each
new launch, and running mounts retain their original process/context.

Schema 2's table is retained for upgrade compatibility and actual cache-path
observations. Its obsolete fingerprint column is ignored; new rows leave it empty.
Schema-v1/v2 profiles and runs keep their recorded target/cache and use the same
confirmed resume action. Missing optional observation rows or empty paths do not
block recovery; authenticated rclone stats establish the first observed pair.
Launch intent remains durable before process creation; clean stop cascades removal
of the matching optional observations. No backend secrets or new hashes are stored.

Require recorded inner directories to exist beneath the original cache when
observations are available. Rclone's authenticated `vfs/stats`
supplies `diskCache.path` and `pathMeta`; do not reproduce its platform encoding
or provider namespace rules. Persist the first observed paths and refuse a later
different/malformed pair before reporting clear write-back. A crash before the
first stats observation or an old record can establish its first paths.
Missing/unknown counters or genuinely different namespaces keep the recovery
record after stop.
Affected manager renames include transitive wrapper dependents and are refused
while any referenced run remains. Rclone may start with externally edited
definitions; a different empty namespace cannot falsely complete older writes.
Nothing relocates or deletes cache data to obtain a clean result.

Schema-v1 profiles and runs migrate transactionally without fabricated identity
and are resumable. Already-orphaned files whose old marker was
cleared cannot acquire trustworthy history retrospectively. The application does
not reconcile independent changes to external account/key files or cloud content;
explicit recovery consent and external-writer coordination remain necessary.

## Final-stop configuration delivery — 2026-10-17

The last clean stop's configuration reload can advance the durable file revision
after a token refresh. Previously its returned public view was discarded, leaving
visible remote rows at the old revision and causing `remote_stale` on Details.
Keep one pending public `ConfigView` in the mount service, consumed on the
serialized worker with that operation's result. The existing GUI result queue
renders this exact view before invoking the success or error continuation. This
also covers remount and compound operations that fail after the successful stop.
Unexpected reload exceptions queue an unavailable view first, invalidating old
rows without hiding the error or changing the verified stopped observation.

No second configuration read, timer delay, automatic retry or relaxed revision
check is needed. The standard renderer preserves same-UUID selection and focus,
invalidates revision-bound test results and clears rows for nonready views.
The final graceful stop reloads even when the launch record is retained. Blocked,
forced and nonfinal stops retain their
existing safety behavior. Secrets never enter the queued public view.

## VFS preset recognition — 2026-10-17

The complete validated VFS settings remain the only persisted preset authority.
The editor recognizes exact preset matches when reopening existing profiles;
nonmatching combinations display Custom. One event-free application path fills
every VFS control and its matching preset label. This avoids contradictory
preset metadata and needs no schema migration. Manual changes remain explicit
Custom edits until another preset is selected or the profile is reopened.

For inherited tuning values, the editor reads the selected binary's `main` and
`vfs` defaults on the worker using local `rc --loopback options/get` with the
null config. It displays those values when opening a profile and applying a
preset. The rclone preset and the inherited cache-mode choice include the
reported cache mode, or show it as unknown if the query fails. Clearing a
numeric field restores its inherited value. Saving an inherited value keeps
its flag omitted. Saved overrides remain editable if the query fails.
Both cache quota fields use `-1` for a disabled quota, which maps to rclone's
`off` when explicitly set. General purpose supplies a 10 GiB size limit.
