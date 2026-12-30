# Verification

## Environment and prerequisites

Run commands from the repository root on Windows x64 with CPython **3.15.3**.
Install wxPython and the other dependencies from the lockfile.

```powershell
uv sync --locked
```

If the default uv cache is unavailable in a restricted session, use a
workspace-local cache for that session:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
```

Real rclone workflows need a separately installed compatible `rclone.exe`
available to the test process through PATH. Mount tests also need a usable
external WinFsp installation and an unelevated interactive session. Dependencies
are installed and maintained outside btClone. Missing prerequisites and skipped
cases must be reported as unrun integration, not passed evidence.

Tests use disposable files, isolated state directories and unique credential
namespaces. Never use production configurations, credentials, cloud data or
caches. Run native GUI tests and package probes sequentially on an unlocked,
otherwise unused Windows desktop. OAuth tests share callback port 53682 and
remain serial. See [runner isolation and evidence](TEST_PERFORMANCE.md).

`test_live_rclone_config_integration.py` covers startup after external writes,
live provider setup before OAuth completion, cancellation after a write,
copy and rename through rclone's configuration menu, an enabled schedule
that follows an external remote edit, and create, rename and duplicate guards
against the same name added by an independent rclone writer after catalog read.
`test_remote_review_regressions.py::test_create_catalog_cannot_cross_configurations`
checks that switching sources blocks submission from the old catalog.
Use isolated source/protection fixtures.
`test_mount_recovery_integration.py::test_unmount_retains_upload_for_next_mount`
checks that writes queued after either the first or the final live sample
remain recoverable. A manual mount after a late WinFsp close and an enabled
login mount with an already queued write each upload the exact retained bytes
in both protection modes.

Dependency discovery reads the current Windows user/system PATH on each search,
including changes made after startup. Test fixtures inject refreshed search paths
without changing persistent Windows environment settings. Retain missing/invalid
saved-choice, removed-entry, cancellation and environment-read failure cases;
a found alternative still requires explicit selection.
Cover automatic candidate search when the saved executable is missing at startup,
including empty results and failed searches without changing the saved choice.
Native relocation cases cover both an immediately available replacement and one
that appears only on a later explicit search.

`test_picker_recovers_after_repeated_listing_errors` in `test_remote_browsing.py`
requests 50 missing directories from a disposable local alias, then refreshes a
valid listing in the same rclone session. Each failed request must retain its
connection error without blocking the next request on a full stderr pipe.

The picker cancellation tests hold a local WebDAV response open. Stopping
must release the application worker and the private controller before the
server responds, with both plaintext and encrypted configurations. Retry
must load a fresh listing. A changed target or binding must invalidate the
old selection. The native Escape test checks the same blocked request
during modal dismissal. Escape during folder creation must leave it running.

## Dependency upgrades

Always upgrade wxPython alongside the other selected packages. For a full
refresh, run `uv lock --upgrade`. For a targeted refresh, include
`--upgrade-package wxPython` in the same command, for example
`uv lock --upgrade-package Babel --upgrade-package wxPython`.

Review the lockfile diff and verify the latest compatible stable wxPython
wheel on Windows x64. Run `uv sync --locked` and check the loaded versions
with `uv run --locked python -c "import wx; print(wx.version())"`.
Include native control, keyboard, accessibility and tray checks and a fresh
[package smoke test](#real-integration-and-packaging) in regression testing.

## Development feedback

For a bounded fix:

```powershell
uv run --locked python scripts/check.py --quick
```

This runs Ruff lint/format, strict mypy,
catalog validation/compilation, tests excluding `integration` and `native`,
and Bandit. It does not generate or accept coverage and omits the dependency
audit. Existing full-run coverage evidence is preserved.

Add affected integration/native files or pytest node IDs explicitly:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_configurations.py::test_direct_plaintext_rc_and_restart_no_keyring tests/test_config_native.py
```

Selected tests run after the fast layer without marker exclusions and without
coverage. Files run in full, so their fast cases may overlap the first group;
do not add both counts as distinct tests. Paths are relative to the repository
root. Quote node IDs containing spaces or shell metacharacters. `--tests` requires
`--quick`; invalid or empty selections fail rather than silently passing.

Transfer diagnostic regressions inspect the run model, selectable details and
SQLite bytes for synthetic credentials and provider response bodies. The history
upgrade tests exercise both old schema versions and check that the v1 index
backup contains no legacy diagnostic text.

Filter regressions verify the preview and final contents for overlapping
include/exclude patterns in manual Sync and scheduled Sync and Move across
source and protection modes. The Bisync regression creates a real listing pair
with the former filter flags, verifies that it survives the upgrade, and
checks explicit resync and a subsequent run with the corrected filters.

The check suite stops after the first failure. `--keep-going` gathers diagnostic
failures without accepting the run. The default is six bounded workers for
reviewed independent functions and groups for exclusive Windows resources.
Each group's own cases run serially. `--workers 1` forces serial execution. See
[test performance](TEST_PERFORMANCE.md) for standalone runner commands and the
rules for extending parallel selection.

`test_session_shutdown_native.py::test_open_review_waits_for_cancelled_session_end`
checks the shutdown pause in an open profile review and during the older-preview
confirmation for a temporary transfer. Both reviews remain readable and can
start after Windows cancels shutdown and the user confirms the start again.
`test_transfer_review_release.py` also checks a shutdown during the handoff from
the closed review to the worker.

## Test scope

Choose tests by behavioral impact, including negative paths, rather than only
by the edited filename. Applicable configuration safety workflows retain all
three sources (`RCLONE_DEFAULT`, `EXPLICIT_PATH`, `MANAGED_PRIVATE`) and both
plaintext/encrypted modes. Plaintext must work without keyring or a password
helper. Preserve direct-use bytes, external-change detection, missing-credential
recovery and workload coordination checks.

Native UI and packaged workflow tests use **English only**. Baseline native
mount/transfer workflows retain all six source/protection pairs in
`native_mount_helpers.MOUNT_CASES`. Source-independent UI mechanics may use
`UI_CASES` (default plaintext and explicit encrypted); this does not reduce
configuration-, credential- or recovery-dependent matrices. Every discovered
PO catalog retains translation, placeholder, plural, fallback and locale-formatting
coverage in addition to English source/fallback checks.

Do not add tests for pure wording changes or copy prose into expected values.
Retain text assertions with functional, security or accessibility value.

In workflow tests, select pages and rows directly and invoke the relevant
button or menu command. Check the resulting state, including cancellation,
validation failures and blocked actions. Test a global shortcut once. Add
another context only when the target or permitted action changes. Keep
native label, role, selection and command checks independent of manual focus
verification.

`test_remote_native.py` runs the real remote lifecycle in both protection modes.
Its separate form test checks native labels and empty masked SFTP fields using
the selected rclone's provider metadata. Include `test_remote_menu_native.py`
for list controls, menu availability and keyboard or mouse dispatch.

Use native key messages when dispatch itself matters, such as distinguishing
the three modified Enter commands on Transfer profiles, recording a shortcut
or moving a queue entry with Alt+Home. Use `dispatch_shortcut` for commands
that start outside a running event loop. Keep posted input scoped to owned
test windows and restore modifier state even on failure. Wait for the actual
workflow or callback result across event-loop turns. A worker can be idle
while a modal dialog is open. Bound cleanup after an interrupted workflow.

`test_native_labels.py` covers labels and the visibility of the selected
transfer list. `test_transfer_mounts_native.py` runs direct and reviewed transfers
alongside the same owned WinFsp mount and checks the payload, run history
and separate calls to `ShowBalloon` for both runs. Check visible Windows
notifications manually.

### Manual focus verification

Check initial focus, visible focus, Tab and Shift+Tab order, and return to the
invoking control when a dialog closes. Include remote setup, configuration and
password dialogs, preferences, mount forms and transfer reviews. While a
transfer starts or finishes, navigate to Transfer history or Activity and
verify that focus stays with the current control. Verify that hidden startup
and background updates leave focus with the active application.

Use the keyboard and NVDA to check new and changed controls. Check arrow
navigation between tab headers, Ctrl+Tab between pages, Space on buttons,
and Enter and Escape in dialogs. Verify that text controls retain their
editing keys. Open Add remote from another page with Ctrl+N, cancel at each
stage and check the return to the original page.

Open Preferences with NVDA and verify that it announces General as the
selected first tab. Press Right Arrow immediately to reach Design. Close
and reopen the dialog. Verify that General has focus again and that Tab
moves to the language choice. Check all five tabs. Move between tab headers
with the arrow keys, then press Tab. Listen for the selected page name and
property page role followed by the first control's own label and role.
Tab to the next control on the same page and check that the page announcement
does not repeat. The native test checks the MSAA names and roles independently
of NVDA's speech settings.

With NVDA, trigger a profile validation error and a failed transfer with
rclone output. In each dialog, check that the first read-only field receives
focus and NVDA reads the error summary immediately. Tab through the details
and buttons, then verify that closing the dialog returns focus to the
invalid field or invoking control. Also check the problem description in
**Resolve mount problem**.

In Mounts and Transfer profiles, open **Duplicate** with Ctrl+D and from
the context menu. Verify that the proposed name is selected for replacement,
Cancel returns to the original row, and OK selects the saved copy.

In the remote directory picker, use NVDA to check the path field and list
mnemonics (Alt+D and Alt+I in English, Alt+A and Alt+V in German). Check
Alt+F and Ctrl+F for the filter and each button mnemonic in the picker
and New folder dialog. When opening or refreshing a directory, verify that
NVDA announces loading and the visible directory count stays silent. Check
that filtering still announces the result count and empty directories are
announced. Check that opening a child and returning selects that child, list
updates do not move focus, and Shift+F10, the Menu key and right-click
offer the same selection command. In a filtered list, right-click another
row and verify that the command selects that directory. Right-click below
the rows and verify that the selection clears and neither keyboard shortcut
opens a menu until a row is selected again. Check Ctrl+Enter in an empty directory
and Escape during loading. Both selection and cancellation should return
focus to the invoking path field. Include a German dialog at high DPI.

`test_remote_browsing.py` redirects an alias through an independent rclone
writer while the picker holds a live filesystem. Direct and nested targets
must reject folder creation at both locations until the picker is reopened.
`test_directory_picker_native.py` checks that accepting an already displayed
row after such an edit leaves the invoking field unchanged.

`test_remote_path_limits.py` reopens long paths in profiles, schedules and
history, checks record budgets and verifies local VFS identities. It uses
rclone's memory backend for a 70,000-character directory and an alias to a
disposable local tree for browsing, preview, transfer and a cached WinFsp
mount. Check rejection and cleanup of oversized mount and transfer commands.
`test_process.py` covers the Windows command line boundary with quoted
arguments, non-BMP characters and the terminating null.

`test_owned_files.py` keeps a real delete-sharing reader open beyond owned-file
and parent-directory disposal, preserves its readable stream, and checks the
same-handle legacy fallback only for unsupported-operation errors. Retain
nonempty-directory, hardlink, identity/hash, sharing and read-only guards.
`test_config_work_integration.py` covers retained work-file ownership and
cleanup after actual operations. Core remote actions never create private
configuration copies.
`test_mount_configuration_refresh.py` verifies that live config edits preserve
the running mount, cache and recovery settings. A locked configuration revokes
automatic recovery for that run. Restoring readable bytes updates the public
view while the original mount remains running.
`test_mount_native.py` checks that a same-source edit refreshes the remote list
and that deleting a Crypt definition leaves its mounted
base and the remaining definitions usable. `test_mount_recovery_identity.py`
checks that renames preserve the retained cache and that a different rclone
cache namespace cannot clear the original recovery record.

`test_configurations.py` exercises direct encryption, password rotation and
removal on the selected file. `test_config_recovery.py` checks write failures,
external edits after the protection-change backup, and explicit password
re-registration after a failed metadata commit.
The regression in `test_config_journal_upgrade.py` checks startup with retained
journal data and verifies that mount, transfer and schedule IDs are preserved.

## Save-result delivery

Cover `test_operation_failure_delivery.py`, `test_operation_activity.py`,
`test_mount_save_native.py`, `test_transfer_save_native.py`,
`test_operation_activity_native.py`, `test_foreground_queue_native.py` and
the Activity-failure preferences case.
Hold the real logging handler after commit: the profile dialog must close,
another serialized service request must complete, and logging shutdown must
return while the write remains held. Release only test-owned gates in cleanup.
Exercise readback, render and action-enablement faults without duplicate saves
or stale configuration readiness, plus real storage failure/correction/cancel.
Verify that the save status and label start hidden in new/edit dialogs, appear
while inputs are disabled, and hide again on failure. For mount profiles,
exercise Add, Edit and Duplicate with a failed write. Check that retry keeps
the draft UUID and target settings and cancellation preserves the original. Await
asynchronous logging status explicitly; an idle application worker does not
prove persistence. Keep native cases in English and retain both
protection modes and technical EN/DE catalog checks.

Exercise Add and Edit for remotes, mounts and transfer profiles, plus new
temporary transfers. Hold the worker during loading and, where queuing is
supported, before loading. Verify immediate native status, one accepted
request after repeated commands and cleanup on both delivery and failure.
Check the Windows notification for newly displayed text, the live-region event
when notification fails, and no event for a repeated or cleared message.
Confirm speech with a screen reader during a blocked load in manual checks.

Mount Activity uses the same writer. Cover `test_mount_activity.py` and
`test_mount_activity_native.py`: hold the real handler during a mount fault,
await immediate observation delivery and another serialized service request
before releasing it. Retain recovery/cache and secret-redaction
assertions. Test shared queue saturation, coalescing, original event timestamps
and retry after the final mount exits. Use an automatic drive target to exercise
Activity independently of folder-junction policy; retain folder safety cases.
Use `test_mount_readiness.py` and `test_mount_activity_native.py` to verify
that a live RC failure immediately updates status and Activity, successive
polls do not extend the ten-second grace period, and only a fresh failure
at or after the deadline can trigger a warning or consume a retry.

Session shutdown is covered by `test_mount_exit_safety.py` and
`test_session_shutdown_native.py`. The native tests send query and cancellation
messages to owned windows, leaving the Windows session running. Verify the
blocker on a hidden frame and the selectable mount retry after cancellation.
An injected login profile read failure releases the startup guard before error
reporting. An idle Windows query is accepted and normal mount polling resumes.
The clean unmount case also covers a retained rclone metadata file with
`Dirty: false` and no payload. Verify that the run record is cleared and the
metadata file is preserved.
A slow stop can complete during the 30-second normal
query and has a native reason registered before the wait. Verify that idle and
queued-cache mounts unmount before configuration readback. A single idle mount
completes within the normal query,
and the shorter critical query can complete in the background after its reply.
The next query accepts the verified stop. The mount list reports the retained
run as unmounted and shows the live state after resume. Queued writes reach the
disposable backend after mounting again. An accepted sign-out query must defer a
due automatic transfer until the native cancellation message arrives.
The real mount cases use default plaintext and explicit encrypted sources.
Real sync cases use both source and protection pairings and check both answers
to the native transfer confirmation during application exit and after Windows
returns to a hidden btClone. Yes waits for rclone to stop, No lets the sync
finish, and Windows accepts a new query after either outcome. During explicit
Exit, hold an admitted schedule in validation and confirm that Yes cancels
before process creation and closes btClone. No allows the scheduled transfer
to complete.

`test_transfers_native.py::test_profile_menu_cancel_cannot_stop_unreported_scheduled_transfer`
uses real local copies with default plaintext and explicit encrypted sources.
It invokes the profile context command before the GUI receives the scheduled
follow-up and verifies that the follow-up copies the exact payload.

## Workflow selections

For queue changes run `test_scheduled_queue.py`, `test_scheduler_service.py`,
`test_schedule_atomicity.py`, `test_scheduling_native.py`, `test_transfer_queue.py`,
`test_transfer_queue_integration.py`, `test_transfer_queue_native.py`,
`test_active_queue_native.py` and `test_queue_summary_native.py`. Verify that
a failed launch followed by a successful copy produces one warning in
errors-only mode with both outcomes counted. Include `test_parallel_queue.py`,
`test_parallel_queue_integration.py` and `test_preferences_native.py` for
concurrency, bandwidth, migration and restart coverage. Check overlapping
writers, shared reads, two active schedules and active-row cancellation.
Retarget an alias between selection and claim so that a later reader needs a
waiting writer's output. Check that manual and scheduled readers wait for the
new bytes without consuming a claim. Repeat the change immediately after the
claim and verify that preflight stops the reader before process creation.
Verify that direct and reviewed transfers appear once. Check that **Run
directly**, **Add to queue** and **Show preview** retain their positions at
capacity, on conflict and for multiple profiles. Ctrl+Enter starts a single
compatible profile with a free slot, including during a pause. It must
never create a waiting job or change the pause state. Check that
Shift+Enter queues the selection in display order and Ctrl+Shift+Enter
opens a preview only for a single selected profile. Enter opens details
and Ctrl+Shift+Q has no effect. Verify that adding profiles, repeating a
run and releasing a reviewed draft need no extra prompt. Decline cancellation
from the profile menu, queue and temporary transfer area, then confirm that
Yes targets only the original transfer even if startup completes during the
prompt. A direct run must never be restored as a pending job.
Check that an empty list disables Pause in both the tab and the notification
area, and that Resume still works after the last paused job is removed.
Verify both queue checkboxes under Preferences > Transfers. Reopen the dialog
after OK and again after Cancel. Saving preferences must leave the queue
revision and pause state intact. Check that the settings database alone retains both choices
and that restart recovery uses them before processing unfinished jobs.
Manually verify that changing selection between two running jobs announces
the correct measurements without moving focus when one completes.
The integration matrix covers all source/protection combinations, changed
profiles, approved temporary transfers and restart. Queue a predecessor,
change its destination and verify that the old copy succeeds without
triggering a follow-up. Queue the current copy and rename its profile.
Verify that the follow-up copies the new bytes exactly once. Native cases exercise
draft review, list ordering, holding and releasing jobs, exit decisions,
and clearing pending jobs during a running copy before cancelling it by ID.
Confirm that discarding the queue during foreground work waits for the worker,
clears the approved revision once and completes the original exit request.
If storage fails or the queue changes, verify that jobs survive, dispatch
resumes and the user can request exit again.
Fail history and queue writes after a manual claim, then restore storage.
Verify that Resume runs the next job without restarting btClone, the failed
job requires explicit release, and its destination remains untouched. Repeat
with a failed history lookup and check terminal and uncertain outcomes.
Cover scheduled pause and restart, a revoked schedule alongside its manual
copy, stable batch selection, tray commands and requeue from history. Verify
that a temporary repeat requires review and an old initialization cannot
be replayed. Check native multiple selection and tray announcements with
the screen reader manually.
Manually check Enter, Delete, Alt+Up/Down, Alt+Home/End, Shift+F10 and the
Menu key on Queue, including selection after a running row disappears.

`test_vfs_maintenance_integration.py` verifies that queued writes block forgetting
directory metadata on a real mount in all six source/protection pairs. After the
rejection, it releases the specific test upload through the mount's authenticated
RC and checks the exact backend bytes before forgetting the metadata successfully.

Retired additions-only execution is covered by `test_transfer_legacy_history.py`:
retain old true/false/missing fields, strict malformed-record rejection,
interruption recovery and localized history details. Historical metadata must
never add `--ignore-existing` to a new command. Run the ordinary transfer matrix
and scheduled COPY overwrite/MOVE/SYNC cases across all source/protection pairs
when changing the shared launch or argument path.

For upgrades, verify that preview-only schedules pause before dispatch,
retain their settings and history, and only run after explicit re-enabling.
The scheduler service tests cover stored consent flags. The scheduling
integration tests verify unchanged files for all four transfer types.

For Windows login schedules, run the scheduler service tests and
`test_scheduling_integration.py::test_login_sync_waits_until_next_sign_in`.
The latter uses distinct test logon identities and real rclone Sync across
all six source/protection pairs. Verify that activation and a same-session
restart leave the destination and occurrence history unchanged, then check
the deletion and single completed run at the next sign-in.

Transfer review uses `TransferReviewDialog`. The native selectable-review
case in `test_transfers_native.py` opens that real modal dialog and checks its
read-only selectable summary, Cancel default, readiness checks and explicit
start/refresh/cancel results. Verify that queuing a saved preview requires
the same complete report, rejects a changed profile and consumes the review
once. Check that a one-time Bisync resync cannot enter the queue and that
shutdown blocks both execution paths. Use `test_preview_native.py`
for real worker/catalog and all three choices for older previews in `UI_CASES`.
`test_preview_table_native.py` renders all five size units on the native list.
`test_transfer_review_release_native.py` exercises the Cancel button, native
Escape key and window close once each and verifies the subsequent scheduled copy.
Retain the Bisync report cases in `test_bisync_native.py`.
`test_transfer_review_release_integration.py` checks that an automatic run
can supersede a completed manual preview and that the old preview cannot
start a second transfer.
`test_schedule_clock_recovery_integration.py` verifies one actual transfer per
due automatic occurrence across a repeated deadline and restart, including after
history pruning. The storage tests also exercise migration of retained time
claims and rollback of a failed initial claim. The atomicity
integration fails a direct Sync while retaining the destination file, then
checks durable pause and non-replay after an injected SQLite fault.

`test_notification_settings.py` verifies completion and failure delivery when
the same poll starts another scheduled transfer. `test_transfer_failures.py`
covers retention of the original result if reading history then fails.

`test_bisync_webdav_integration.py` checks that a scheduled run reaches rclone
after the WebDAV URL changes behind an alias. Use a disposable backend.
`test_bisync_check_only.py` and `test_bisync_recovery.py` exercise isolated
read-only previews and actual starts with current retained state.

`test_remote_setup_delivery.py` and `test_remote_setup_delivery_native.py` check
queue and executor admission failures. Rejected requests leave the file as
observed before the request. Native cancellation after a live write preserves
the written settings and refreshes the list. `test_remote_reauthorization_native.py`
checks live authorization and the absence of a second Save action.

The examples below identify useful starting files, not complete safety matrices
for every change. Include related faults, integration and native cases according
to the affected behavior. Use `check.py --quick --tests` with those files/node IDs.

| Affected behavior | Starting selection |
|---|---|
| Configuration discovery, direct use, protection and recovery | `test_config_discovery.py`, `test_configurations.py`, `test_config_safety.py`, `test_config_recovery.py`, `test_config_credentials.py`, `test_config_native.py` |
| Configuration size limits | `test_config_size_limits.py`, `test_config_storage.py`, `test_config_metadata.py`, `test_config_safety.py`, `test_config_credentials.py`, `test_config_rc_validation.py`; cover files/databases above the former 16-MiB cap, the 256-MiB ceiling, verified cleanup and rollback under small injected quotas |
| Configuration retention | `test_config_retention.py`, `test_config_metadata.py`, `test_config_storage.py`, `test_config_native.py`; cover oldest-first backup rotation, database capacity, restore-source protection, restart, changed/missing/linked files and failed cleanup |
| Configuration work files | `test_config_work.py`, `test_config_work_integration.py`, `test_config_work_native.py`, `test_config_rc_client.py`, `test_rc_failures.py`, `test_configurations.py`, `test_config_recovery.py`, `test_remotes.py`, `test_remote_connections.py`, `test_remote_review_regressions.py`; cover large retained inventories, paging and removable filter, provenance, active owners/process exit, binding and backup references, stale review, identity/hash/link checks, unknown children, batch consent and partial results, selectable details |
| Windows vault coordination, write confirmation and helper peers | `test_credential_lock.py`, `test_credential_readback.py`, `test_credential_concurrency.py`, `test_config_credentials.py`, `test_config_helpers.py` |
| Remote CRUD, Crypt, OAuth and trust | `test_remotes.py`, `test_remote_connections.py`, `test_remote_safety.py`, `test_remote_test_trust.py`, `test_crypt_remotes_integration.py`, `test_remote_oauth.py`, `test_advanced_remotes_native.py` |
| Remote directory selection and creation | `test_directory_navigation.py`, `test_remote_browsing.py`, `test_directory_picker_native.py`, `test_directory_context_native.py`, `test_transfer_form_native.py`, `test_config_rc_client.py` |
| Native rclone error details | `test_connection_results_native.py`; covers readable field heights and wrapping at the initial and minimum dialog sizes and after widening, as well as selection and copying |
| Mount launch, refresh and pending-write recovery | `test_mounts.py`, `test_mount_readiness.py`, `test_mount_configuration_refresh.py`, `test_mount_recovery_identity.py`, `test_mount_exit_safety.py`, `test_mount_native.py`, `test_mount_recovery_integration.py` |
| Mount problem actions and reuse of the retained cache | `test_mount_actions_native.py`, `test_mount_menu_native.py`, `test_mount_live_retry.py`, `test_mount_recovery_native.py`, `test_mount_workload_native.py` |
| Mount and transfer notifications | `test_notification_settings.py`, `test_mount_native.py::test_native_mount_profile_worker_and_exit`, `test_mount_activity_native.py`, `test_mount_start_failure_native.py`, `test_login_native.py`, `test_transfer_failures_native.py`, `test_transfer_mounts_native.py`, `test_scheduled_queue.py` |
| Blocked unmount, emergency stop and profile removal | `test_mount_actions_native.py`, `test_mount_boundaries.py`, `test_background_polling_native.py::test_force_stop_terminates_owned_mount_while_status_worker_is_blocked`, `test_mounts.py::test_independent_mounts_pending_stop_and_retained_removal` |
| Delete cache and mount again | `test_mount_actions_native.py`, `test_mount_menu_native.py`, `test_mount_boundaries.py`, `test_mount_recovery_integration.py::test_delete_cache_allows_fresh_mount_after_queued_writes` |
| Large cache unmount and resume, open handles and cancellation | `test_mount_process.py`, `test_mount_status.py`, `test_mount_menu_native.py`, `test_mount_recovery_integration.py::test_large_cache_can_resume_without_an_exhaustive_scan` |
| Large VFS upload backlog and retained unmount | `test_mount_status.py`, `test_mount_recovery_integration.py::test_large_vfs_upload_queue_keeps_status_and_retains_run` |
| Mount upload progress, byte weighting, live rate and idle reset | `test_mount_uploads.py`, `test_mount_status.py`, `test_mount_recovery_integration.py::test_upload_progress_counts_finished_files_and_resets` and `::test_delete_during_upload_keeps_mount_healthy` |
| Upload count with VFS caching off | `test_mount_boundaries.py::test_uncached_write_status_counts_only_confirmed_uploads`, `test_mount_outages_integration.py::test_streaming_upload_blocks_unmount` |
| Upload progress during a VFS stats timeout | `test_mount_status.py`, `test_mount_recovery_integration.py::test_live_upload_progress_survives_vfs_stats_timeout`; check repeated accounting samples, an unknown queue and total, and blocked unmount while bytes are still being sent |
| VFS upload retry status, unmount after failures and replay on the next mount | `test_mount_uploads.py`, `test_mount_outages_integration.py`, `test_mount_actions_native.py`, `test_mount_status.py`, `test_mount_recovery_integration.py::test_unmount_retains_upload_for_next_mount`; include a WinFsp close after the first or final idle sample, retained recovery and replay of the exact payload in both protection modes |
| Transfers, preview and configuration authority | `test_transfers.py`, `test_transfers_integration.py`, `test_transfer_safety.py`, `test_transfer_configuration_integration.py`, `test_transfers_native.py`, `test_temporary_transfers_integration.py`, `test_temporary_transfer_native.py` |
| Transfer paths and cache protection | `test_transfer_safety.py`, `test_transfer_namespace.py`, `test_transfer_namespace_integration.py`, `test_transfer_mount_caches.py`. Cover wrapped local endpoints and saved profiles retargeted to mount caches. Verify encoded Local, Alias, Combine and Union paths against a disposable cache with rclone lsf, then check rejection at save, preview and launch. |
| Scheduling and Bisync | `test_scheduling.py`, `test_scheduling_integration.py`, `test_schedule_authority_integration.py`, `test_bisync.py`, `test_bisync_integration.py`, `test_scheduling_native.py` |
| Re-enabling after selecting the same configuration file another way | `test_scheduler_service.py`, `test_scheduling_integration.py::test_schedule_reactivation_after_reselecting_same_file`, `test_schedule_authority_native.py::test_schedule_editor_uses_current_source_only_with_consent` |
| Pausing after a transfer profile edit | `test_scheduler_service.py`, `test_scheduling_integration.py::test_profile_edit_pauses_schedule_until_reenabled`, `test_scheduling_integration.py::test_profile_edit_fails_if_schedule_pause_cannot_be_saved`, `test_scheduling_native.py::test_real_native_worker_schedule_copy_and_visible_status` |
| Duplicating mount and transfer profiles | `test_profile_duplication.py`, `test_profile_duplication_native.py`, `test_transfer_save_native.py`, `test_mount_menu_native.py`, `test_transfers_native.py::test_native_transfer_context_actions_and_empty_space`, `test_scheduling_integration.py::test_duplicate_is_validated_and_stays_disabled_after_restart` |
| Native controls and keyboard commands | Affected `*_native.py` files, `test_native_keyboard.py`, `test_ui_layout.py`; select source/protection cases according to the policy above |
| Localization and formatting | `test_translation_catalogs.py`, `test_localization.py`, `test_remote_metadata_text.py` and affected localized formatting tests |
| Packaging, dependencies and startup | `test_package.py`, `test_package_window_native.py`, `test_entrypoint.py`, `test_dependencies.py`, `test_frozen_runtime.py`, plus a fresh package smoke when applicable |

All filenames in the table are under `tests/`. Extend these starting selections
according to the actual behavioral impact and the policies above.

The multiple-mount removal workflow in `test_mounts.py` exercises each of the six
source/protection pairs with either fixed or network drives. The automatic drive
round-trip in the same file crosses every pair with both drive types.

## Full check suite

Run the full suite for broad refactors or changes whose impact cannot be bounded.

```powershell
uv lock --check
uv run --locked python scripts/check.py
```

The suite runs Ruff lint/format, strict mypy for domain/application/infrastructure,
catalog check/compile, the complete freshly
collected test inventory, current coverage validation, Bandit and pip-audit.
Medium and high Bandit findings cause the check to fail. pip-audit excludes only
the editable application distribution. Local pywin32 stubs do not replace real adapter tests.

Coverage must include every production Python file, including unimported
adapters and standalone helpers: **95% per non-UI module** and **85% overall**,
using exact counts. A failed test run, missing inventory or stale coverage report
cannot establish current coverage. The runner verifies that all selected tests
completed and writes evidence under `target/checks/<id>/`; see
[test-run evidence](TEST_PERFORMANCE.md#complete-selection-and-current-coverage).
Run package verification separately.

## SFTP host-key regression checks

`test_remote_host_trust.py` covers explicit permanent trust and repeated trust
after a real server key rotation across all six source/protection pairs, through
a verified alias. Assert no login during retrieval, unchanged bytes on review,
known-host file preservation, exact key replacement, stable identities and
unchanged credentials/options. Keep expired/stale approval, external edit,
active workload and missing-credential failures. `test_ssh_host_key.py` covers
probe bounds, source/frozen helper arguments, untrusted output, plain RSA,
Ed25519 and ECDSA keys, and unsafe lineage/endpoint rejection. The bounded
process test verifies that stderr diagnostics cannot contaminate the public-key
output or consume its size allowance.
`test_remote_host_trust_native.py` covers the menu
and failure-result entry points, explicit consent, safe default, cancellation,
selectable named native text in the English UI cases.

The package smoke also invokes `verify_ssh_host_key_package.py` against the new
windowed build with a disposable local SSH server. For an already extracted
package, run `uv run --locked python scripts/verify_ssh_host_key_package.py
<absolute-path-to-btClone-directory>`; it verifies the helper's public output and
absence of authentication. Evidence is under `target/ssh-package-<id>/`.

`test_remote_test_trust.py` exercises rclone's default host-key behavior, explicit
`known_hosts_file = none` and `pin_host_key` through direct and nested SFTP
connections across all source/protection pairs. Tests use a disposable local
server and confirm configured known-host and pinned-key failures.
`test_remote_connections.py` checks that live shell detection preserves the rest
of the SFTP definition and the configuration's protection mode. The external
SSH case uses an installed OpenSSH client and a disposable SSH key to list both
direct and nested SFTP connections. It exercises absolute executable paths and
the name `ssh` found through `PATH`, even with a same-named file in the
configuration's working directory. Unknown wrappers and external SSH in the
separate host-key review are rejected. `test_mount_launch_failures.py` covers
SFTP preflight and `test_transfer_safety.py` covers transfer preparation without
requiring a host-key setting.

## Storage policy regression checks

`test_storage_policy.py` checks ordinary metadata initialization/reopening in
inherited-permission folders without security or volume probes, and through
real directory junctions when Windows permits traversal. Five positive junction
cases skip explicitly when Windows refuses traversal with error 448. Non-ACL
storage is simulated through volume metadata; no physical exFAT/FAT device is exercised. Sensitive writes must fail before creating bytes
when persistent ACLs are unavailable. Private creation, existing permission
preservation, leaf-link rejection and actual I/O failures remain covered by
`test_storage_boundaries.py`, `test_storage_leaf.py` and `test_safety.py`.
Run real source/protection and transaction workflows after changes to this
boundary, including `test_configurations.py` and `test_config_boundaries.py`.
Token-only mount-refresh fixtures keep the sensitive source in its own private
folder, so rclone's replacement inherits the same permissions. They use real
drive-letter mounts for source/protection refresh and pending-write checks;
these remain accessible under enforced RedirectionGuard. Ordinary metadata
retains default/inherited permissions. Negative privacy/permission-change guards
in `test_mount_configuration_unit.py` remain required.

Mount workflow fixtures use actual automatic drives for recovery, VFS, outages,
login, concurrent transfers and native delivery checks. The packaged
desktop smoke reads the actual launch target before checking bytes. Keep drive-letter cases serial with respect to one another because recovery may
need the original drive letter again. Reviewed cases may use disjoint drive
pools. Each pool runs one case at a time. Mixed-resource cases and unrestricted
automatic selection stay separate from the pools. Explicit directory round-trip/restart tests retain
folder targets and skip under enforced RedirectionGuard; negative folder-policy
tests still verify rejection before any launch or durable intent.
`test_transfer_links_integration.py` checks rclone's default and configured
junction behavior. `test_transfer_config_target.py` checks copies that include
the selected configuration and jobs that follow its approved junction path
after it is retargeted. Tests use disposable data and skip positive junction
traversal cases if Windows returns error 448.

`test_mount_redirection.py` covers enforcement versus audit policy, failed policy
queries, rejection before a child process/durable launch intent, and reservation
release. The ordinary launch-fault unit harness explicitly models an allowed
folder session. Neither tests nor production change Windows mitigation settings.
`test_mount_form_native.py` covers the selectable notice, its keyboard order
and its visibility for folder and drive targets. `test_mount_empty_config_native.py`
exercises worker-to-editor policy delivery across configuration sources and
protection modes.

`test_config_cleanup.py` injects post-commit candidate cleanup failure across
all six source/protection pairs for restore and export, checks
the saved binding, preserved fields and reviewable evidence with guarded
removal, and retains pre-commit write/readback/metadata failure cases. It also covers
directory/receipt cleanup, changed-file checks, ownership release and creation
seed failures. `test_config_cleanup_native.py` checks English saved-with-warning
status and selectable configuration/export details across `UI_CASES`.
No cleanup warning may change a successful write into a recovery request.

## Catalog workflow

See [Translating btClone](translation-workflow.md) for the contributor workflow,
including how to add a language and test it in the application.

When runtime messages change:

```powershell
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
# Review and translate each affected PO catalog, then:
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/rclone_translations.py check
uv run --locked python scripts/rclone_translations.py compile
```

Babel validation discovers all `resources/locale/*/LC_MESSAGES/btclone.po`
catalogs and rejects extraction drift, missing/fuzzy entries, invalid
placeholders/plurals and nonliteral translation calls. MO resources are generated
and included in builds. The rclone domain discovers and checks its own PO
files and permits untranslated upstream messages. Tests load every compiled
catalog, including added locales.

When a Babel update changes a locale's gettext plural rule, update the PO
header and remap each plural translation to its new form index before
compiling. Babel 2.19 swaps the last two Arabic forms and adds a form for
positive integer multiples of a million in Canadian French. The shipped German
application catalog uses the same plural rule in Babel 2.18 and 2.19.

For rclone catalog extensions, extract public metadata from the selected external
executable with the command in [scripts/README.md](../scripts/README.md). Review
exact source/context matches, including provider variants, and the fallback for
changed source text. Compare effective lookups, including the shared
`option/label` fallback, across every provider and provider variant. Review
untranslated descriptions and choices separately: product names, endpoint URLs,
region codes and other canonical identifiers intentionally retain their spelling.
Do not count these as missing German prose or add identical translations merely
to inflate coverage. The German catalog's current basic/advanced field coverage
uses all providers exposed by rclone 1.76.0; its scope is recorded in
[known limitations](KNOWN_LIMITATIONS.md). Existing catalog tests check compiled
lookups and preserve canonical option values; do not add prose assertions for
individual translations.

Documentation-only changes do not require new runtime translations or prose tests.

## Real integration and packaging

With [Inno Setup 7](https://jrsoftware.org/isdl.php) installed, build the setup
executable and smoke-test its PyInstaller payload with the following command.

```powershell
uv run --locked python scripts/package.py --smoke
# Optional source/wheel delivery, after compiling catalogs:
uv build --no-sources

git diff --check
```

The default deliverable is `dist/btClone-<version>-setup-windows-x64.exe`.
Use `--inno-compiler <absolute-path>` to select `ISCC.exe` explicitly. To recheck
the installed application, pass the application directory to
`scripts/package.py --check-only`. The structure check covers required runtime
resources, including Babel locale data and the German wx catalog, English and
German HTML manuals and changelogs, notices and forbidden payloads. The
executable's PyInstaller archive must contain AsyncSSH and all modules it
loads dynamically to register algorithms. When upgrading AsyncSSH, compare
the registration imports in its `__init__.py` with `ASYNCSSH_REGISTRATION_MODULES`
in `scripts/package.py` and run the packaged host-key probe via `--smoke`.
The archive check rejects Paramiko, which is used by the local test servers.
The installer includes original license notices and version-specific source links for AsyncSSH
(EPL-2.0) and certifi (MPL-2.0).
Smoke additionally
runs ordinary English startup, German-resource fallback, configuration/helper,
desktop/mount, transfer and all-six-pair scheduling probes on disposable state.
The transfer and scheduling probes invoke their actions through the native
Transfer profiles list context menu.
The scheduling probe verifies the actual occurrence's transfer run in the
native read-only history field, along with exact output bytes and no replay on
restart. It does not depend on the history field's wording.
No rclone or WinFsp payload is bundled. See [package scripts](../scripts/README.md).

The new artifact atomically replaces any existing artifact with the same
versioned filename. Use `--output-dir` to keep builds of the same version separately.
Assembly and smoke state stay under `target/package-<id>` with the build manifest.
The script removes the assembled application directory
after placing the artifact in the output directory. Failed builds retain their work and
`build.incomplete` marker for diagnosis. The script prints the location of
`package-evidence.json`, which records the artifact path, SHA-256, installer
size and assembled payload size. Compare the setup executable with that
checksum to verify its bytes after delivery.
A structure-only `--check-only` pass does not replace the smoke workflows.
Use an absolute new `--state-dir` for direct source/package probes, never normal
application state. Verification flags are not end-user setup requirements.

`tests/test_installer_integration.py` exercises the real Inno Setup lifecycle. It
compiles the production definition with a unique test application ID, mutex,
Start menu group, Startup shortcut name and registry path for legacy startup
values. It installs into a disposable directory, checks running-application
guards and in-place upgrade, then uninstalls and checks that unrelated files
remain. It also checks
the optional Startup shortcut's target and `--login` argument, deselection on
upgrade, cleanup on uninstall, and scoped removal of the former Run value.
It skips when Inno Setup 7 is unavailable. Run it as a regular Windows user and
keep the installer and pytest temporary files under `target/test-runs` with
`uv run --locked python scripts/test_runner.py --tests tests/test_installer_integration.py`.
The opt-in regression supplies consent in an isolated build, with disposable
data and a test-specific data-removal mutex. A locked cache file must stop
uninstall while leaving the program available. After the file closes, retry
removes the cache and program.
The test registers cleanup before launching Setup and checks that the real
uninstaller removes the test's Windows registration and Start menu shortcut.
A separate case removes the test uninstaller and verifies that fallback cleanup
removes the exact test registration and shortcut.
`tests/test_uninstall_data.py` covers retained VFS writes, custom cache history,
registered configurations in both AppData folders, preservation outside those
folders, Windows links and exact vault entries. It verifies that the purge
removes the backups created by v1 and v2 schedule migrations while preserving
similarly named files. It retargets a native junction
into a custom cache and checks preservation during uninstall, Delete cache and
Force remove profile for both external source modes and both protection modes.
The installer integration also checks the cleanup boundary after confirmation.

Retained-write upgrade regressions need an externally obtained reviewed rclone
**1.75.1 Windows amd64 ZIP**, in addition to the currently installed rclone and
WinFsp. Obtain the archive from the official
[versioned rclone source](https://downloads.rclone.org/v1.75.1/rclone-v1.75.1-windows-amd64.zip)
and select its absolute path with `BTCLONE_PREVIOUS_RCLONE_ZIP`, or keep the
existing `target/test-fixtures/rclone-1.75.1.zip` cache. The test-only validator in
`tests/rclone_archive.py` checks the retained review's exact **31,488,864 bytes**,
SHA-256 `200eb602c126d82aa38b51e0f6b9ae837473ff99b51278d3f6f837574c494d6e`
and complete safe ZIP layout before extracting to disposable test directories.
It does not install or replace normal dependencies. An absent archive skips
the affected regressions; wrong bytes fail instead of being accepted.

## Recording results

Report concise automated results and skips with the change. Retain detailed
machine evidence with the tested artifact under `target/` or its build output.
For rclone integrations, record the executable version, date, source revision,
tested workflows and source/protection cases alongside those results.
See [known limitations](KNOWN_LIMITATIONS.md) for known issues.
