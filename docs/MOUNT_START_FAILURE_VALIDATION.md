# Exceptional mount-start UI correction — 2026-10-18

Scope: audit A2, the third user-facing finding. A1's Activity reporting and A3's
current retained-cache recovery policy stay intact. No Phase 7 retry, adoption or
automatic restart is introduced.

## Behavior and boundaries

The generic error presenter already cleared the start flag in the current
baseline, but did not refresh mount menus or invalidate/reload exceptional-start
rows. Operation-specific completion now runs before that presenter.

`Controller.submit()` accepts an optional failure continuation, including when a
foreground operation waits for an existing background check. The worker keeps
logging the original sanitized issue; its exact pending configuration view is
delivered before the failure continuation and the existing error presenter.
Success still invokes only the success continuation. No exception text is logged.

The mount-start failure continuation clears `starting`, replaces the starting
status with the existing localized issue text and invalidates loaded rows. The
next idle poll reads profiles and observations on the serialized worker even
when the last process has exited. Native actions stay disabled until readback;
Cancel start remains unavailable during subsequent unrelated operations.

Rows distinguish failed launches without retained runs, blocked retained recovery
without a live process, and still-owned processes with stop/force actions. The
correction never starts a second process, kills a child, changes a launch record
or clears a cache. Normal stop/recovery consent and all write-back checks remain.
Selection and keyboard focus remain on the native Mounts list. Existing English
and German errors/status are reused, without new strings or controls.

## Verification

All configurations, credentials, cache files, mountpoints and backends are
disposable fixtures. The native matrix uses the real external rclone/WinFsp
adapter with explicit-path configurations in both protection modes and languages.
Only the exceptional outcome is injected: before process creation, after starting
and terminating the owned child, or immediately after a real child starts and
remains live. Plaintext fixtures fail on any keyring access.

The callback tests exercise normal and unexpected errors, successful results,
deferred foreground submission, original issue logging and configuration-before-
callback-before-error ordering. Native cases verify automatic row refresh without
F5, initial/post-error menu availability, GUI-thread error delivery, worker-thread
inspection, retained cache marker bytes/run records, live process identity,
selection/focus and cancellation availability during later unrelated work.

The initial regression command passed 47 tests in 126.04s. Subsequent review added
success-path/deferred callback cases, disabled actions until row readback and
explicit cache-marker preservation; the final gate below validates these changes.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_operation_failure_delivery.py tests/test_mount_start_failure_native.py tests/test_mount_configuration_delivery.py tests/test_mount_launch_failures.py tests/test_mount_menu_native.py tests/test_mount_activity.py tests/test_mount_activity_native.py
```

The first focused gate passed 858 fast tests (32.49s), static/catalog checks and
104 selected tests; one existing Activity native case failed its focus assertion
(`True-encrypted-de`). wx reported `SetFocus` error 0x00000057 and focus remained
on a ListCtrl instead of the Activity TextCtrl. All new start-failure cases passed.
The failure's exact native trigger is unproven. Log:
`target/mount-start-failure-2026-10-18-final-check.log`.

The same case passed unchanged in isolation (13.65s):

```powershell
uv run --locked pytest -vv --no-cov 'tests/test_mount_activity_native.py::test_background_faults_persist_once_without_focus_or_recovery_loss[True-encrypted-de]'
```

Log: `target/mount-start-failure-2026-10-18-focus-repeat.log`. The unchanged focused
gate again passed 858 fast tests (32.75s), static/catalog checks and 104 selected
tests. A different focus assertion failed in the new start test's
`before_launch-encrypted-de` case, after all error/menu/readback assertions had
passed; wx again reported error 0x00000057. All eight Activity native cases passed.
Log: `target/mount-start-failure-2026-10-18-check-repeat.log` (selected: 216.40s).

Both drivers assigned focus immediately after a notebook page switch without
checking the initial focus. They now dispatch pending page-switch messages before
the single SetFocus call, require exact initial focus and retain exact final focus
assertions. Failure-only metadata uses the existing sanitized `focus_state` helper.
No focus retry, timeout increase, production focus change or weaker assertion was
introduced. The exact historical Win32 trigger is still unproven.

Final native verification after that test-driver correction:

```powershell
uv run --locked pytest -x -vv --no-cov tests/test_mount_start_failure_native.py tests/test_mount_activity_native.py
```

Passed **20 native cases in 194.06s**, including all 12 new exceptional-start
cases and all eight existing Activity cases. Log:
`target/mount-start-failure-2026-10-18-native-focus.log`.

Final bounded gate (the 20 real native cases above are not redundantly repeated):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_operation_failure_delivery.py tests/test_mount_configuration_delivery.py tests/test_mount_launch_failures.py tests/test_mount_menu_native.py tests/test_mount_activity.py
```

Passed **858 fast tests (32.98s)** and **85 selected tests (20.70s)**, Ruff
lint/format, strict Pyright (zero errors/warnings), rclone policy, validation and
compilation of **515 German messages**, and Bandit (zero medium/high findings;
12 low). Counts overlap across commands. Log:
`target/mount-start-failure-2026-10-18-bounded-check.log`.
The sandbox could not persist uv interpreter-cache files; execution was repeated
on the host with the same locked environment.

The focused check is not a new full phase gate, dependency audit, package build or
manual screen-reader acceptance. The [full-gate follow-up](FULL_GATE_VALIDATION_2026-10-18.md)
records subsequent native F2/mount/setup driver corrections and full verification.
Dedicated SFTP mount proof, a fresh packaged mount/Explorer workflow, JAWS,
scaling/high contrast and clean-machine checks remain separate. Earlier
user-confirmed NVDA acceptance is historical evidence, not a new test of this
correction. All three reproduced audit defects have focused corrections;
Phase 6 acceptance remains pending.
