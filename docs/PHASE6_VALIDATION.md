# Phase 6 verification — 2026-10-16

The later audit corrections have separate evidence for
[A3 recovery identity](MOUNT_RECOVERY_IDENTITY_VALIDATION.md),
[A1 background Activity](MOUNT_ACTIVITY_VALIDATION.md) and
[A2 exceptional-start delivery](MOUNT_START_FAILURE_VALIDATION.md). All three
reproduced defects are corrected. The subsequent
[full-gate follow-up](FULL_GATE_VALIDATION_2026-10-18.md) passes the unchanged
full gate: 1,564 passed, one privileged-link skip, fresh 94.67% overall coverage,
every required non-UI module at least 95%, and all static/catalog/security checks.
Remaining backend/package/manual acceptance gaps are recorded separately.

Current status is superseded by the [2026-10-18 audit](PHASE6_AUDIT_2026-10-18.md)
and the full-gate follow-up above:
the user reports green NVDA tests, and the three reproduced defects have since
been corrected by the focused follow-ups above. Phase 6 acceptance remains
pending. The results below are
dated historical evidence and are not a fresh full gate on the current source.

**Implementation complete — acceptance pending.** Real mounts, profiles, native
UI, VFS settings, authenticated control, ownership, write-back checks and explicit
shutdown are implemented. The unchanged full quality gate and the final package
checks passed. Manual acceptance of the new mount workflows remains unverified.

Environment: CPython 3.15.0 x64, wxPython 4.3.2, external rclone 1.75.2,
external WinFsp 2.1.25156.0. All configurations, credentials, backends, targets and
caches used by tests are disposable. No production configuration/cloud data is used.

## Post-upload status follow-up — 2026-10-16

The user's still-running Dropbox mount was inspected read-only. Its native cache
probe returned `False`, both cached files could be probed without a sharing error,
and the native table exposed zero queued/uploading/failed/active-transfer counters.
The user independently confirmed that the warning had disappeared. The launch
already disabled VFS handle caching. No mount was stopped, no cloud/cache content
was read or modified, and no configuration or credential was extracted. The
original transient handle owner or probe failure cannot be identified retroactively.

The presentation defect was reproducible: an open **or unknown** handle observation
replaced all upload counters with the same alarming message. The corrected native
table, operation summary and Details retain counters and distinguish waiting for
handle release from an unavailable check. English/German help explains delayed
rclone/Windows use; no claim is made that a user application necessarily has a file
open. Automatic fresh inspections remain enabled. Apparently clear native probes
now reread the RC counters before publishing idle or authorizing normal stop.

Regression coverage in `tests/test_mount_status.py` combines counter/handle states
in both languages, actual Windows sharing violations and release, a blocked-stop
inspection that recovers after closing its handle, and native table/Details/focus
updates. Existing disposable real-mount tests retain the source/protection/target
matrix and upload/stop/force behavior. Deterministic tests enqueue work, start a
transfer, return malformed counters or fail RC after the native probe: every case
must retain the process and never call `core/quit`.

Focused verification command:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_status.py tests/test_mounts.py tests/test_mount_native.py tests/test_mount_process.py tests/test_mount_boundaries.py tests/test_mount_launch_failures.py
```

The first run passed 750 fast tests and **124/125 selected cases in 409.18s**.
The existing independent-mount pending-write assertion failed, also in an unchanged
isolated repeat. A disposable diagnostic run observed a queued file on the next
inspection with no backend file. Explicitly flushing the fixture passed once but
failed in the next selected run (91 other cases passed); it did not fix the race
and was removed. The original test remains unchanged.

The production fix rereads RC counters after an otherwise clear native probe,
rejecting stale zero counters when closing the last handle enqueues an upload.
The unchanged real pending-write case and new deterministic transition tests
then passed in a **74-case selection in 13.69s**. Zero counters remain
point-in-time observations, not an atomic freeze of Windows callbacks or other
writers; the documented writer-coordination limit still applies. No stop
predicate, timeout or safety assertion was relaxed.

The final quick command above, including launch-failure coverage, completed with
exit code 0 on the final sources:

- **754 fast tests passed in 17.81s**; **145 selected real/native/boundary cases
  passed in 413.87s (6:53)**. Counts overlap between the two pytest invocations.
- Ruff lint/format, strict Pyright (zero errors/warnings), compatibility policy
  and validation/compilation of **516 German messages** passed.
- Bandit reported zero medium/high findings (12 existing low findings).
- `git diff --check` passed. The original pending-write test is unchanged;
  no arbitrary delay, longer timeout or relaxed safety predicate was introduced.

Full coverage/dependency-audit and package checks below predate this focused status/stop
change and are not rerun evidence for it. Fresh packaged mount, physical keyboard,
NVDA/JAWS, scaling/high-contrast and clean-machine acceptance remain pending.
The running application keeps its loaded code until a normal restart; no live
patch or forced restart was attempted. Phase acceptance is unchanged.

## Original phase implementation evidence

Implementation locations:

- `domain/mounts.py` defines validated profiles, VFS values and observed states.
- `application/mounts.py` coordinates preflight, ownership and guarded stop.
- `infrastructure/mount_process.py`, `mount_targets.py`, `mount_cache.py` and
  `mount_store.py` implement real process/RC, native reservations, cache-handle
  checks and durable profile/uncertain-launch storage.
- `ui/mount_form.py`, `mounts_panel.py` and `mount_controller.py` connect the native
  English/German workflow. The application composition is in `main.py`.
- `tests/test_mount*.py` cover real backends/native flows and negative boundaries.

Source locations above are relative to `src/btclone`, except `tests/`.

Executed development checks (counts overlap):

- The quick gate passed 650 fast tests and 30 selected real/native cases, with
  Ruff/Pyright/policy, 510-message Babel validation/compilation and Bandit.
- The initial real mount matrix passed four fixed-folder/network cases in both
  protection modes. The expanded matrix is tracked below after completion.
- 44 focused boundary cases passed, covering malformed profiles/storage, queue
  uncertainty, target reservations, elevated sessions and blocked/forced stopping.
- Four English/German native profile/mount/Exit cases passed in both protection
  modes. These are actual wx/worker/process tests, not physical keyboard or NVDA.
- The later quick gate passed 727 fast tests, static checks, 511 translated messages
  and Bandit with no medium/high findings. An additional cache-reservation regression
  was added afterward and passed the 60-case boundary/launch selection.
- The measured Phase 6 selection reached 103 passing cases and two failing WebDAV
  stop assertions, with every new non-UI module at 98% or higher. The final verification
  read itself still held a native cache handle. The test now requires actual handle
  closure after that read, then verifies a normal stop; all four WebDAV/Crypt cases
  passed on the correction. The protective implementation was retained.
- All eight actual VFS-mode/read-only combinations and four native cases passed in
  a 12-case selection. After extending the real modal profile workflow and focus
  checks, all four final native cases passed again. Two real failed-process starts
  preserve their launch record and source in both protection modes.

The late negative test reproduced an empty upload queue while a cache file was
still open. Native data-access sharing probes detect this without reading content;
attribute-only handles did not. The corrected real pending-stop/force test passed.
Authentication-file cleanup retries only native sharing violations for at most one
second, retaining hash/ownership checks and all cache data.

Commands run during development:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mounts.py tests/test_native.py tests/test_entrypoint.py tests/test_ui_layout.py tests/test_installation_ui.py
uv run --locked pytest -q tests/test_mount_boundaries.py --no-cov
uv run --locked pytest -q tests/test_mount_native.py --no-cov
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q tests/test_mounts.py::test_actual_vfs_modes_and_readonly_enforcement tests/test_mount_native.py --no-cov
uv run --locked pytest -q tests/test_mounts.py::test_webdav_and_crypt_mount_content --no-cov
uv run --locked pytest -q tests/test_mounts.py::test_real_failed_mount_start_retains_uncertain_launch --no-cov
```

## Standalone package

The final source-based package at `dist/phase6-checked-2026-10-16/btClone` passed
construction, smoke and the separate structural check (1,982 files). It contains
neither rclone nor WinFsp. The executed smoke covers two English/German discovery
starts, three catalog-recovery cases, four starts per configuration protection mode,
four remote-metadata probes, four remote-identity restarts, helper cross-identity
delivery and deleted-credential rejection with external rclone 1.75.2. All test
credential generations are isolated and removed by the verification helper.
The protected config-smoke evidence remains under the path referenced by
`dist/phase6-checked-2026-10-16/package-evidence.json`.

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/phase6-checked-2026-10-16
uv run --locked python scripts/package.py --check-only dist/phase6-checked-2026-10-16/btClone
```

Earlier development packages passed before final hardening; the `phase6-checked`
artifact supersedes them. These smoke checks do
not establish an actual packaged mount/Explorer or NVDA/JAWS workflow.

## Final quality gate

The unchanged command completed with exit code 0 on the final sources:

```powershell
uv run --locked python scripts/check.py
```

Its full output is `target/phase6-acceptance-gate.log`:

- **1,250 tests passed, one native symlink test skipped, in 4,015.96 seconds
  (66:56)**. The unavailable symlink case is not acceptance evidence.
- Overall measured line coverage: **7,047/7,546 (93.39%)**. Every non-UI module
  passes the required 95% threshold; the overall 85% threshold also passes.
- Ruff lint/format, Pyright (zero errors/warnings), the rclone capability policy,
  and Babel validation/compilation of all **515 German messages** passed.
- Bandit reported zero medium/high findings (12 low findings in its complete
  metrics). `pip-audit --skip-editable` found no known vulnerabilities; the local
  editable application is excluded from the dependency audit as documented.
- All **219 source/test/tooling fingerprints**, including lock/runtime/policy
  inputs, matched after the full run and final-package structural check.

Measured coverage for the new implementation:

| Module below `src/btclone/` | Coverage |
| --- | ---: |
| `application/mounts.py` | 98.95% |
| `domain/mounts.py` | 98.81% |
| `infrastructure/mount_cache.py` | 100.00% |
| `infrastructure/mount_process.py` | 99.43% |
| `infrastructure/mount_store.py` | 97.83% |
| `infrastructure/mount_targets.py` | 98.10% |
| `ui/mount_controller.py` | 81.12% |
| `ui/mount_form.py` | 88.14% |
| `ui/mounts_panel.py` | 95.16% |

The separate final-package smoke/structural checks above also passed. `git diff
--check` passed. These automated checks do not establish manual mount acceptance.

Earlier incomplete full attempts were deliberately stopped before their result
while tightening imported-name validation, cache identity, profile integrity and
shutdown/status semantics. They are not passed gates. Final hardening also retains
ordinary non-mount cancellation, explicitly marks the last operation with its
timestamp, and resets write-back knowledge to unknown after an uncertain exit.

The final focused core/launch/cache selection passed 82 cases. The expanded
native/profile plus real source/protection/target/authentication selection passed
22 cases: unauthenticated config, VFS stats, queue and quit requests all received
401. The final UI help is localized, Delete respects the same disabled state as
the menus, and the keyboard context menu exposes the shared row actions.

Initial defects corrected: network readiness must use the DOS-device share identity
because the volume label is empty; closed stderr can precede process exit; native
test cleanup must respect destruction of an owned form with its parent.
Sandbox uv-cache permission failures required host-authorized reruns; these are
environment boundaries, not successful checks. Focused evidence does not replace
the full gate. See [ADR 0006](adr/0006-real-mounts.md) for the stop API limit.

Pending: packaged mount/Explorer, physical keyboard/NVDA/JAWS, scaling/high
contrast, clean-machine and privileged native-link acceptance. No automatic
retry/reboot recovery, login startup or tray acceptance
belongs to this phase. No manual screen-reader acceptance is inferred from prior
phases. Final phase status is recorded in [PHASE_STATUS.md](PHASE_STATUS.md).
