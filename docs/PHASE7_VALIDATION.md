# Phase 7 verification

## Saved recovery preference revision — 2026-10-20

The user approved durable per-profile recovery, including unmounted editing and
automatic application to regular mounts/confirmed resumes. Saving alone cannot
launch or replay interrupted writes; manager restart still requires review.
See [current revision evidence](MOUNT_RECOVERY_PREFERENCE_VALIDATION.md) for actual
checks and remaining manual/package acceptance. The final quick gate passed
989 fast and 234 focused cases. The full run returned 1,757 passed, one existing
SFTP temporary-directory cleanup failure and one native-link skip; both isolated
counterchecks of the SFTP case pass, but its original native trigger remains
unproven. Coverage thresholds and the separately invoked dependency audit pass.
This revision has no unconditional full-gate/next-phase acceptance. Earlier dated
evidence below retains its original source and UI scope. Phase 8 is not started.

## Readiness correction and user acceptance — 2026-10-20

The user reports green Phase 7 NVDA and acceptance tests, superseding the
historical pending statements for that reported scope. The subsequent code audit
found an issue-free Degraded path for responsive RC with a missing filesystem.
The focused correction and its actual verification are tracked in
[readiness recovery evidence](MOUNT_READINESS_VALIDATION.md). Verification of the
correction passed: all 15 new cases and the unchanged full quality gate with
**1,712 passed, one native-link skip in 6,197.69s**, **94.92%** whole-source coverage
and every required non-UI module >=95%. Static/catalog/security checks and the
dependency audit passed. Phase 7 implementation is complete; the audit's readiness
blocker is corrected. Phase 8 is not started. Specific unreported manual scenarios
and fresh package/manual acceptance of the correction are not inferred.

## Historical final Phase 7 baseline — 2026-10-19

Status: **Implementation complete — acceptance pending**. The final focused
checks, fresh package and unchanged full quality gate passed on 2026-10-19.
The remaining new manual/disposable-environment acceptance is listed below.
Phase 6 acceptance was confirmed by the user on 2026-10-18; Phase 8 is not started.

Current local versions: CPython 3.15.0 x64, wxPython 4.3.2, external rclone
1.75.2 and WinFsp runtime 2.1.25156.0. The lockfile is unchanged. Work started
on 2026-10-18 and continued on 2026-10-19 (Europe/Berlin).

## Historical automated evidence — 2026-10-19 baseline

| Check | Actual result / evidence |
|---|---|
| `uv run --locked python scripts/check.py` | **Passed, exit 0: 1,687 passed, one privileged-link skip in 6,463.05s (1:47:43)**. Whole-source coverage **7,678/8,089 (94.92%)**; every required non-UI module >=95%. Ruff/format (316 files), Pyright (zero errors/warnings), rclone policy, 530-message catalog validation/compilation, Bandit (zero medium/high; 12 low) and dependency audit (no known vulnerabilities; editable btclone skipped) passed. Final source remained unchanged throughout. `target/phase7-full-policy-state-2026-10-19.log`, `target/coverage.json` and `coverage.xml`. |
| Before policy-state completion: quick gate plus native dispatch | `uv run --locked python scripts/check.py --quick --tests tests/test_native_keyboard.py tests/test_remote_menu_native.py tests/test_remote_name_native.py tests/test_remote_settings_focus_native.py`: 933 passed, 746 deselected in 33.90s, then 51 native cases passed in 20.50s. Ruff/format (316 files), strict Pyright, policy, 528 German messages/compilation and Bandit passed; zero medium/high findings. `target/phase7-dispatch-quick.log`. |
| Diagnostic complete run before F2 driver correction | 1,670 passed, one failed F2 input case and one privileged-link skip in 6,166.49s; `target/phase7-full-resumed-2026-10-19.log`. All Phase 7 test groups passed. Separate unchanged coverage validation passed: 7,667/8,078 (94.91%), every required non-UI module >=95%. Snapshot: `target/phase7-full-diagnostic-coverage.json`. The failed test stopped the script before its final security stages; this is not a passing full gate. |
| Current four-module core coverage | 70 passed in 1.86s, 238/238 statements (100%); separate `COVERAGE_FILE`, `target/phase7-visible-core.log` and JSON. This does not substitute for whole-source coverage. |
| Final foreground Exit correction | `uv run --locked python scripts/check.py --quick --tests tests/test_mount_workload_native.py tests/test_mount_exit_safety.py`: 938 fast cases passed in 36.04s, then all 14 selected cases passed in 131.91s. Includes real native EN/DE, both protection modes and pending foreground recovery without a PID. Static/catalog checks passed (530 German messages); Bandit found no medium/high findings. `target/phase7-foreground-native.log`. |
| Visible session recovery state | Quick gate: 938 passed in 36.00s; 72 selected native/real cases passed in 614.60s. `target/phase7-policy-state-native.log`. This precedes the final foreground Exit correction, covered by the row above. |
| Workload-boundary unit selection | 85 passed in 11.35s; live-only retry, explicit quiesce permission, pending launch/Exit, storage/launch failures and maintenance. `target/phase7-workload-safety.log`. |
| Real crash, maintenance and queued native actions | 24 passed in 574.44s; `tests/test_mount_workload_native.py`, `tests/test_phase7_mounts.py`, `tests/test_phase7_native.py`; `target/phase7-workload-real.log`. Covers exact queued bytes, denied/approved resume, stale live PID/no-workload snapshots, pending Exit, all sources/both modes and native English/German. |
| Corrected native mount/focus matrix under coverage | 12 passed in 342.56s; `target/phase7-native-modal.log`, separate coverage file. All original exact focus, revision, actual mount, remount and Exit assertions retained. |
| Real WebDAV upload failures/recovery | 4 passed in 179.62s for HTTP 401/503 in both modes; `target/phase7-outages-final.log`. Live process/cache preserved, exact backend payload verified. Repeated by the complete gate. |
| Readable background-fault instructions | 28 passed, three integration/native cases deselected in 2.56s for the details/status selection; cache-space/configuration/storage instructions in both languages, unknown counters preserved. Included in the latest quick gate. |
| Native F2 input and modifier guards | 26 passed in 4.39s under separate coverage; `target/phase7-f2-controlled.log`. Includes native Ctrl+F2/Shift+F2 rejection in both languages, real dialog cancellation and modifier-state restoration on success/exception. |
| Sequenced native settings, name and input checks | 51 passed in 21.14s under separate coverage; `target/phase7-native-dispatch.log`. Real native Next/Back, exact post-message focus, Tab/Shift+Tab, both languages/edit modes, actual Dropbox metadata and queued-input ordering. |
| Fresh dependency audit | `uv run --locked pip-audit --skip-editable`: exit 0, no known vulnerabilities; editable btclone skipped as documented. `target/phase7-audit-2026-10-19.log`. |

The focused core command selects `tests/test_mount_supervision.py`,
`tests/test_mount_maintenance.py`, `tests/test_mount_maintenance_consent.py`,
`tests/test_mount_live_retry.py` and `tests/test_mount_exit_safety.py`, with coverage
for `btclone.application.mount_supervision`, `btclone.application.mount_maintenance`,
`btclone.domain.mount_recovery` and `btclone.infrastructure.mount_recovery_store`.
The complete gate independently measures the entire production inventory.

## Historical final-source package — 2026-10-19 baseline

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/phase7-policy-state-2026-10-19
```

Passed with exit 0 (`target/phase7-package-policy-state-2026-10-19.log`): 1,982
files, two normal smoke starts and three catalog-recovery starts. Real package
configuration/helper evidence is recorded in
`target/phase3-package-bdaf5ea5-9343-438f-af2a-563195b4d285/package-config-evidence.json`.
It passed four plaintext and four encrypted starts, helper rejection and
cross-identity checks, four remote metadata probes and four identity restarts
with external rclone 1.75.2.
The artifact is `dist/phase7-policy-state-2026-10-19/btClone`; its manifest records
Phase 7, the unchanged lockfile and `external_dependencies_bundled: false`.
Package startup/helper probes do not establish packaged real-mount or
screen-reader acceptance.

## Earlier development package before policy-state completion

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/phase7-reviewed-2026-10-18
```

Passed with exit 0 (`target/phase7-package-reviewed.log`): 1,982 files, two normal
smoke starts and three catalog-recovery starts. Real package configuration probes
passed four plaintext and four encrypted starts, helper rejection/cross-identity
checks, four remote metadata probes and four identity restarts. Evidence:
`dist/phase7-reviewed-2026-10-18/package-evidence.json` and
`target/phase3-package-aaa29b3b-46b4-4537-8e8b-7557063367f9/package-config-evidence.json`.
This development artifact is `dist/phase7-reviewed-2026-10-18/btClone`; its manifest
records Phase 7 and external dependencies. rclone/WinFsp are not bundled.
Earlier Phase 7 packages are development history and do not contain every final
workload-boundary correction. No packaged real-mount or screen-reader acceptance
is inferred from startup/helper probes.

## Corrections and diagnostic history

Three queued-action/lifetime regressions were reproduced before correction:

- A stale live row could turn a health retry into a fresh mount or retained-write
  replay (`target/phase7-stale-live-reproduction.log`). The worker now receives
  explicit `live_only=True`, preserves desired intent and never starts a process.
- A mount appearing after a no-workload GUI snapshot could be stopped without
  stop permission (`target/phase7-stale-maintenance-reproduction.log`). Explicit
  `quiesce` permission is now checked before any pause/stop/configuration mutation.
- Exit could miss automatic recovery/preflight before a PID existed
  (`target/phase7-pending-exit-reproduction.log`). Worker-owned launch scopes cover
  preflight and optional maintenance restarts, with guaranteed release on failure.

The 85-case unit selection and 24-case real/native selection above verify these
boundaries. Failed policy reads/writes revoke replay authority and invalidate
stale ready/zero-counter claims. Remount and maintenance failure continuations
refresh actual rows even when no process remains.

Earlier full attempts (`target/phase7-full.log`, `phase7-full-final.log` and
`phase7-full-complete.log`) were interrupted to correct test expectations and
compound-operation/storage faults. An old exact context-menu expectation omitted
three new actions; the exact set was extended without removing safety assertions.
The diagnostic `target/phase7-full-gate.log` completed with 1,646 passed, one
privileged-link skip and a focus failure after normal stop. It is not current
coverage evidence: workload corrections were made while its old modules were
already loaded. Its original affected source is retained in
`target/phase7-full-gate-source`.

An isolated diagnostic matrix then returned 11 passed/one failed before the first
mount (`target/phase7-native-focus-current.log`): Windows SetFocus error 87 after
a never-shown form with fake EndModal was destroyed. The test now opens and
finishes the real modal dialog, delivers disposal events before assigning the
action's initial focus, and retains every later exact focus assertion. Failure
metadata is formatted fully, without values or titles. The corrected 12-case
coverage selection passed. This establishes a test-driver lifecycle defect;
the exact Win32 cause of the earlier post-stop focus failure is not claimed.
The fresh full gate remains necessary. The subsequent
`target/phase7-full-reviewed.log` stopped during the user interruption at about
17%, without a summary or final gate result. No test process remained on resume;
the unchanged complete command was restarted on 2026-10-19 in
`target/phase7-full-resumed-2026-10-19.log`. Production/test sources remained
unchanged throughout that diagnostic run; only evidence documentation
was updated while it ran. Its single failure and the following test-only
correction are recorded below; no product source changed afterward.

### F2 native input precondition

The resumed complete run failed at
`test_f2_rename_respects_action_and_editor_state[writable-en]`: the native queued
F2 did not open a dialog within the unchanged eight-second deadline. The original
20-case module immediately passed unchanged under coverage in 4.30s
(`target/phase7-f2-reproduction.log`). A controlled test-thread Ctrl state then
reproduced the identical timeout at the identical assertion in 8.73s
(`target/phase7-f2-keyboard-reproduction.log`). The original full run did not
capture its keyboard state, so this does not identify its exact trigger.

The driver now defines the unmodified input it intends to test. A small test-only
helper saves/restores the calling thread's modifier table, verifies native window
process/thread ownership, and posts key messages only to that control. It never
uses global input, foreground activation, AttachThreadInput, focus retries or
longer deadlines. [Microsoft documents the thread-local scope of SetKeyboardState](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setkeyboardstate)
and [the keyboard-state semantics of queued messages](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getkeyboardstate).
Four new native negative cases verify that actual Ctrl+F2/Shift+F2 input does not
rename in either language; key-up delivery proves the messages were processed.
Two cases verify modifier restoration after success and failure. Original exact
focus, real modal, disabled/editor, cancellation and dependency-review assertions
remain. The corrected 26-case coverage selection and quick gate passed. The
following complete run is `target/phase7-full-final-2026-10-19.log`.

Only tests/documentation changed for that correction. At that point the reviewed
package still matched product sources and excluded test helpers; the later
policy-state completion requires a fresh artifact.

### Native settings navigation dispatch

That following full run passed the F2 block and all Phase 7 groups, but returned
**1,675 passed, two failed and one skipped in 6,258.31s**. Both failures were at
`tests/test_remote_settings_focus_native.py:67`: after Back, the name page was
correct (`step == 0`) but native focus was None. An unchanged isolated repeat
passed all 20 cases in 16.56s (`target/phase7-settings-reproduction.log`).
Separate full-inventory coverage validation passed at 7,669/8,078 (94.94%), with
every required non-UI module >=95%; snapshot
`target/phase7-settings-failed-coverage.json`. The failing pytest exit still stopped
the complete gate before its later stages.

The driver ran two complete navigation cycles in a single callback, nested
`app.Yield()`, and mixed native Next with a directly dispatched wx Back command.
It now sends actual native Next and Back button messages, with the correct
initial button focus, and executes each action/check across native event-loop
turns. Every original page, value, keyboard traversal and exact focus assertion
is retained; failure-only metadata has no text/values. There is no focus retry,
forced activation, sleep, or weakened assertion. An eight-second overall watchdog
bounds a missing callback and guarantees modal cleanup.

A real wxPython 4.3.2 experiment established why CallAfter alone is insufficient:
with an already-posted key-up it produced `[callback, native-key-up]`, whereas a
native one-shot timer produced `[native-key-up, callback]`
(`target/phase7_native_queue_order.py`). The helper uses the minimum positive
timer interval for message ordering, not to poll until focus becomes correct.
[WM_TIMER is generated only after higher-priority messages](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-timer).
A new regression requires actual native key-up delivery before the deferred
check, so replacing the native boundary with CallAfter would fail the test.
Pending callbacks and timers are stopped on cleanup. The original full run did
not record enough native metadata to establish its exact Win32 trigger; the
observable test-driver sequencing defects are corrected without product changes.

The combined 51-case native selection and complete quick gate passed. The next
unchanged complete command ran in `target/phase7-full-dispatch-2026-10-19.log`
until the policy-state review below required a fresh product/package baseline.

### Reviewable automatic-recovery state

The UI review found that enable/pause reached the service but returned only a
generic mount result. Details also omitted whether current-session authority was
enabled. The completion exposes that authority in the immutable observation,
reads back enable/pause on the worker, and reports the localized enabled/paused
state in the operation result and Details. Pause is offered only for an enabled
session policy. A manager restart and storage/source faults cannot be displayed
as enabled merely because an old database flag remains. Desired mount state stays
separate. Existing native recovery cases now verify the text, observed flag,
Pause availability and focus in both languages/protection modes. The two complete
new messages were extracted, translated, validated and compiled (530 messages).
The earlier development package predates this UI completion. Focused verification
is `target/phase7-policy-state-fast.log` and `target/phase7-policy-state-native.log`;
the current package and passing full-gate results above include the completion.

A further negative test reproduced an Exit gap for **foreground** status work
(`target/phase7-foreground-exit-reproduction.log`): supervisor inspection can
relaunch before any PID exists, even when the operation is not a background poll.
The Exit guard now waits whenever busy work has pending recovery authority;
ordinary non-mount cancellation without that authority is unchanged. The corrected
unit selection passed 12 cases in 0.45s (`target/phase7-foreground-exit-fixed.log`).
The real queued-write native regression additionally gates that exact foreground
preflight, verifies Close is vetoed, injects cancellation before any replay, and
then continues the original denied/approved manual resume and exact-payload checks.

The old quick test dummy also needed the new `launch_pending`/supervisor read
interface; its cancellation assertions remain intact. A package catalog-recovery
timeout during concurrent native work is retained as incomplete development
history. Subsequent native suites and package probes run serially.

The isolated symlink check reports Windows error 1314 (one skipped in 0.76s,
`target/phase7-link-skip.log`). It verifies the environment limitation, not the
privileged success path.

## Requirement mapping

| Requirement | Implementation / verification |
|---|---|
| Desired versus actual, persistent attempts, bounded backoff/jitter | RecoveryPolicy, RecoveryStore and MountSupervisor; corruption, exhaustion, manual reset and monotonic deadline tests |
| Crash/restart, stale/live ownership and retained writes | Existing handle/Job ownership, target/cache reservations, explicit manager-restart review; real owned-crash payload matrix and existing restart/update regressions |
| Network/authentication failures | Real 401/503 WebDAV matrix; live mount retained, failed/unknown writes never authorize optimistic clean stop |
| Suspended/offline sessions and disk pressure | Monotonic scheduling with no missed-attempt replay batch; measured cache free-space faults and bounded health rechecks; physical suspend/full-volume acceptance remains separate |
| External executable changes | Fresh selected-path PE/version/hash and mount/auth capability probes before launch; provider schema keys include executable/context; existing real supported-version replacement matrix retained |
| Default discovery/source edits or loss | Existing rclone-led discovery/context/observation checks before work; live source observations revoke automatic authority without retargeting the process |
| Profile/source/protection/password coordination | Live profile/source mutations defer; explicit all-writer quiescence before protection transactions, optional fresh-context restart, partial/failure paths preserve stopped profiles and caches |
| Native UI, localization and diagnostics | English/German native main/context actions, selectable Details/Activity, coalesced fault reporting and unchanged password/label contracts |

## Acceptance and environment limits

New physical-keyboard/NVDA/JAWS, scaling/high-contrast, packaged real mounts,
Windows reboot/suspend, physical network interruption, actual backend credential
revocation and filling a disposable cache volume require separately recorded
manual/disposable-environment acceptance. Fault-injected disk/RC tests prove
policy behavior, not those physical scenarios. Existing real manager-crash,
source/protection and supported-update fixtures remain part of the regression
matrix. No production account, mounted user volume, cache or external installation
is changed by the tests. No signing or later-phase release acceptance is claimed.
