# Saved automatic recovery verification — 2026-10-20

The user approved a durable per-profile choice, editable while unmounted, after
questioning the previous repeated session-only activation. This supersedes that
activation UX while retaining current-manager process authority and explicit
review before replaying interrupted writes after manager restart. The change is
bounded to Phase 7; no startup/login automount or tray work is introduced.

## Behavior and safeguards

- `MountProfile.automatic_recovery` defaults to false for new/legacy profiles.
  Existing JSON is read without rewriting or migrating old session consent.
  Preference-only SQL UPDATE preserves newer profile fields, policy and retained
  launches; generic active/retained edits and deletion remain blocked.
- Saving enablement while stopped/retained cannot launch, adopt a process or
  authorize an old run. Regular starts and confirmed resumes arm only a newly
  owned process, using its current launch context. Each gets five attempts;
  automatic relaunches and healthy samples never replenish the budget.
- Clean stops, faults and manager restarts retain the preference. Faults still
  revoke authority where required; explicit live health retry cannot become a
  launch. Disable revokes in-memory authority even if persistence fails and
  reports the error without claiming a saved setting.
- Cancelling a started launch revokes its automatic authority while preserving
  both the owned live process/cache and saved preference. A child that exits
  immediately after its actual launch remains attributable to this run's Popen
  handle and can use the bounded retry policy; an old retained record cannot.
- Failed preference operations invalidate the GUI list for worker readback,
  including partial saves while stopped. Stale saved/active rows cannot remain
  actionable merely because there are no active mounts left to trigger polling.
- Explicitly confirmed maintenance restarts use the new verified protection
  mode and saved preference. Failed/interrupted transactions do not restart.
- Native profile checkbox and main/context actions expose the setting in English
  and German, even while stopped. Saved state and active/inactive authority are
  separate readable messages. Existing keyboard/menu parity and focus rules hold.

## Automated evidence

Initial focused regression selection passed **111 tests in 4.58s**, covering the
store/supervisor/boundaries. The first native/persistence/menu/details selection
passed **165 tests in 31.76s**. Counts overlap; final gates are recorded below.
Strict Pyright passed, and Babel extract/update/check/compile validated **535**
German messages after reviewing all fuzzy carry-over.

The first broader quick run passed **981 fast tests in 37.72s**, then reported
**243 passed, two failed in 1,036.65s**. Both failures were immediate queue
snapshots in the new retained-write fixture: Windows still held cache handles
before rclone published the queued count. The fixture now uses the existing
bounded five-second queue observation loop and retains the exact `queued == 1`
assertion before killing its owned child. No production measurement or safety
assertion is relaxed. Log:
`target/phase7-recovery-preference-quick-host-2026-10-20.log`.
Additional launch/cancellation/storage-failure regressions passed **110 tests in
14.11s**. The earlier sandbox quick invocation could not access uv's interpreter
cache; host-side runs provide the usable evidence.

The final quick gate passed with **989 fast tests in 41.58s** and **234 selected
tests in 326.02s (5:26)** (overlapping counts). It includes all six corrected real
manager-restart/replay cases and native English/German recovery, partial-save
readback, checkbox cancellation/save/reopen and menu/focus cases. Ruff/format,
strict Pyright, rclone policy, 535-message catalog validation/compilation and
Bandit (zero medium/high findings) passed. Log:
`target/phase7-recovery-preference-final-quick-host-2026-10-20.log`.

The unchanged full gate completed with exit 1: **1,757 passed, one failed, one
skipped in 6,601.69s (1:50:01)**. All changed mount/recovery cases passed. The
failure is the existing
`tests/test_remote_connections.py::test_real_empty_bad_credentials_and_host_trust[rclone_default-plaintext-sftp-key]`.
Its initial successful-connection probe raises `Issue.CLEANUP` while disposing
the temporary remote-test directory (`remote_testing.py:93`,
`owned_files.py:138`): Windows rejects the held-handle directory deletion.
The exception retains no specific native error code at that point. Its exact
Windows trigger remains unproven. This is outside the changed mount/recovery
path; no protected deletion check was weakened and no speculative cleanup fix
was introduced. Log:
`target/phase7-recovery-preference-full-host-2026-10-20.log`.

The exact failing case passed unchanged in isolation **without coverage (13.68s)**
and **with coverage (13.68s)**. The latter uses separate
`target/phase7-sftp-key-isolated.coverage` and
`target/phase7-sftp-key-isolated-coverage.json`, preserving the full-run report.
These counterchecks do not turn the failed full gate into a pass or establish
the original failure's cause.

Fresh diagnostic full-source coverage is **7,723/8,135 (94.94%)**. The separately
invoked unchanged `scripts/check_coverage.py` passed: every required non-UI
module is at least 95%. The failed full gate stopped before its coverage/security
continuations. Bandit had already passed on the same final source in the quick
gate (zero medium/high, 12 low). Separately invoked
`uv run --locked pip-audit --skip-editable` passed: no known vulnerabilities;
the editable application is excluded. Audit log:
`target/phase7-recovery-preference-audit-host-2026-10-20.log`.

The native symlink skip was confirmed separately with `-rs`: **Windows error
1314**, one skipped in 1.17s. No privilege or system setting was changed.
Read-only timestamp verification found **zero** source/catalog/lock inputs
modified after the full run started (251 inputs checked). `git diff --check`
passed. No tests were skipped, relaxed or removed to conceal the SFTP failure.

Final commands (locked environment; manually invoked locally):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_recovery_preference.py tests/test_mount_launch_failures.py tests/test_mount_supervision.py tests/test_mount_maintenance.py tests/test_mount_maintenance_consent.py tests/test_mount_live_retry.py tests/test_mount_exit_safety.py tests/test_mount_menu_native.py tests/test_mount_presets_native.py tests/test_mount_recovery_details.py tests/test_phase7_mounts.py::test_saved_recovery_after_manager_restart_requires_review_before_replay tests/test_phase7_native.py
uv run --locked python scripts/check.py
git diff --check
```

Separate diagnostic/security commands:

```powershell
uv run --locked python scripts/check_coverage.py
uv run --locked pip-audit --skip-editable
uv run --locked pytest -q --no-cov 'tests/test_remote_connections.py::test_real_empty_bad_credentials_and_host_trust[rclone_default-plaintext-sftp-key]'
$env:COVERAGE_FILE = 'target/phase7-sftp-key-isolated.coverage'
uv run --locked pytest -q --cov --cov-report=json:target/phase7-sftp-key-isolated-coverage.json 'tests/test_remote_connections.py::test_real_empty_bad_credentials_and_host_trust[rclone_default-plaintext-sftp-key]'
```

Regression scope includes strict booleans and corrupt/missing profiles, unchanged
legacy JSON, preference-only writes with retained launches, stopped enablement,
new owned-launch authorization, five-attempt accounting, persistence failures,
disable/save/reopen, native English/German form/menu/focus workflows, real owned
crashes and exact cached payloads across every source/protection combination,
reviewed restart with saved enablement, maintenance and existing readiness/Exit
guards. Test mounts/configurations/credentials are disposable; no production
configuration, arbitrary process or cache is modified for diagnosis.

## Separate acceptance

No fresh package build/smoke, physical NVDA/JAWS, packaged Explorer, reboot/suspend,
disposable full-volume or live-account acceptance is claimed for this revision.
The user's green Phase 7 acceptance predates this UI change. Native automated
coverage is separate from manual screen-reader acceptance. Packaging/dependencies
are unchanged. Implementation is complete; acceptance of this revision remains
pending a clean full gate and the separate new manual/package checks. No
unconditional Phase 8 readiness is claimed. No commit, push, tag or release was
created.
