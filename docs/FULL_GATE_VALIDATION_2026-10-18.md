# Full quality gate follow-up — 2026-10-18

Scope: run the unchanged documented full gate after the three Phase 6 audit
corrections and automatically correct reproduced failures. Do not start Phase 7,
change locked dependencies, weaken safety/accessibility assertions or treat this
as manual/package acceptance. The initial working tree was clean.

## Current result

The final unchanged full gate **passed with exit 0**: **1,564 passed, one skipped
in 5,801.52s (1:36:41)**. Fresh full-source coverage is **7,350/7,764 lines
(94.67%)**; every required non-UI module meets 95%. Ruff lint/format (297 files),
strict Pyright (zero errors/warnings), rclone policy (two versions, 12 capability
groups), validation/compilation of 515 German messages, Bandit (zero medium/high;
12 low) and pip-audit (no known dependency vulnerabilities; editable application
excluded) passed. Log: `target/full-check-2026-10-18-run3.log`.

The one skip is native symlink creation without Windows privilege (error 1314).
Phase 6 acceptance still needs the separately recorded SFTP mount, fresh
package/Explorer and remaining manual/release evidence. User-confirmed NVDA
acceptance remains recorded; this run does not establish fresh screen-reader
acceptance. No Phase 7 work is introduced.

## Native F2 test driver

The known F2 failure was first reproduced with the existing diagnostic plugin,
which refused to inject a global key into another foreground application. At the
injection point the foreground process was not the test process and wx focus was
on a Button. Log: `target/full-check-2026-10-18-f2-baseline.log`.

The driver mocked `TextEntryDialog.ShowModal()` to return immediately. A real
dialog was constructed but never ran its native modal lifecycle. The correction
automatically cancels the real modal dialog through `wx.CallAfter(EndModal, ...)`,
waits for native disposal and verifies exact initial/restored focus. This restores
the correct ListCtrl focus, as confirmed by the next diagnostic run.

Windows still denied foreground activation for this background test process.
`SetForegroundWindow()` is explicitly subject to
[foreground restrictions](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow).
The attempted activation was removed. The test instead posts native F2 key-down
and key-up messages to its verified control's Windows message queue, exercising
wx's native keyboard/accelerator dispatch while avoiding system-wide input into
an unrelated application. It retains direct hook dispatch and every disabled,
editor, cancellation and dependency-review assertion. This automated native
message check does not claim manual physical-key/NVDA acceptance.

Verification:

```powershell
uv run --locked python -m pytest -x -vv --no-cov tests/test_remote_menu_native.py
```

Passed **20 cases in 3.20s**, covering English/German and writable, read-only,
unavailable, unselected, busy, closing and editor states. Log:
`target/full-check-2026-10-18-f2-native-queue.log`.

## Full gate

```powershell
uv run --locked python scripts/check.py
```

The first run started at approximately 16:22 Europe/Berlin and was interrupted
after a failure was reported in
`test_native_mount_profile_worker_and_exit[rclone_default-plaintext-en]`.
At least 648 test outcomes had been reported, with one failure and one skip.
Windows interruption ended the process tree without retaining the original
traceback or final pytest summary; this run is **not** full acceptance or accepted
coverage evidence. Log: `target/full-check-2026-10-18-run1.log`.

The gate includes Ruff lint/format, strict Pyright, rclone policy, Babel catalog
validation/compilation, all pytest cases under coverage, module coverage
thresholds, Bandit and the dependency audit. Real adapters use disposable
configuration/credential/backend/cache fixtures; no production data is used.

The native-link case was skipped. An isolated diagnostic with coverage disabled
confirmed the reason without changing system privileges:

```powershell
uv run --locked pytest -q --no-cov -rs tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change
```

Result: **one skip (1.03s), Windows error 1314**, insufficient privilege to create
the native test symlink. Log: `target/full-check-2026-10-18-link-skip.log`.
The skip is recorded separately and does not establish native-link acceptance.

## Native mount driver follow-up

The exact failing case passed unchanged in isolation (23.28s), so the original
failure's precise assertion/Win32 trigger is unproven. Log:
`target/full-check-2026-10-18-mount-repeat.log`.

Inspection found real fixture rclone configuration rewrites and a stale-editor
read performed on the GUI thread while its window was shown. These are known
test-driver synchronization defects independent of the unretained traceback.
The driver now submits them to the existing serialized worker, asserts their
thread identity and keeps the native event loop running. It also disposes the
label-only hidden test form before live workflows, dispatches native page changes
before assigning initial focus, and retains all exact focus assertions with
sanitized failure-only diagnostics. No focus retries, increased deadlines,
weakened stale-editor checks or production UI changes are introduced.

The corrected single case passed (22.98s). Log:
`target/full-check-2026-10-18-mount-worker.log`. The full driver matrix is:

```powershell
uv run --locked pytest -x -vv --no-cov tests/test_mount_native.py tests/test_remote_menu_native.py
```

Passed **32 cases in 290.65s (4:50)**: all 12 real mount source/protection/language
combinations and all 20 F2/menu cases. Log:
`target/full-check-2026-10-18-native-drivers.log`.

Host-side process metadata confirmed no old test runner or disposable-fixture
rclone process remained after interruption. The interrupted fixture has zero
credential references (read-only SQLite check); its private data remains for
review. No production configurations, processes or credentials were changed.

The next full gate uses pytest's fail-fast reporting, so any failure exits
normally with its traceback rather than requiring interruption. The successful
run still executes the entire test collection and every unchanged gate stage:

```powershell
$env:PYTEST_ADDOPTS = ($env:PYTEST_ADDOPTS + ' --maxfail=1').Trim()
uv run --locked python scripts/check.py
```

Run 2 stopped normally at the first failure: **1,368 passed, one failed, one
skipped in 4,759.13s (79:19)**. Static/catalog checks passed; coverage thresholds,
Bandit and dependency audit did not run after the test failure. The failed-run
coverage data is not accepted. Log: `target/full-check-2026-10-18-run2.log`.

## Shared setup/reauthorization fixture follow-up

The failure was
`test_reauthorization_preserves_original_before_save[cancel_browser-encrypted]`:
authorization reached its expected busy/browser state, but native focus was None
instead of the status TextCtrl. The isolated case passed unchanged with added
failure-only diagnostics (15.24s); the exact historical Win32 trigger is unproven.
Log: `target/full-check-2026-10-18-reauth-baseline.log`.

The shared fixture performed reload/provider/editor operations after showing the
frame. Its consumers also read configuration through rclone on the GUI thread
and blocked that thread waiting for HTTP browser peers. These concrete driver
defects now have the same correction as earlier native workflow synchronization:

- Prepare configuration/provider/editor data before creating/showing the frame,
  then dispatch pending native events and require exact initial form focus.
- Run later rclone/repository observations on the existing serialized worker;
  propagate worker exceptions to pytest without opening an unexpected error modal.
- Keep independent fixture file snapshots/external-writer probes on a bounded
  temporary worker, so they can observe an authorization already waiting for its
  browser response. Every helper asserts that its I/O runs off the GUI thread.
- Keep the GUI event loop running while HTTP peers finish. Preserve their original
  five-second network and ten-second outer deadlines, all exact focus assertions,
  configuration preservation, cancellation, conflict, token-redaction and Save checks.

The fixture moves from the oversized test module into the existing
`native_setup_helpers.py`; its previous `save_when_ready` API is retained
unchanged. Existing fixture re-exports remain compatible. No production code,
dependencies, UI strings or application focus behavior changed.

The corrected single case passed (15.47s); later shared file-I/O improvements
are verified by the full affected matrix:

```powershell
uv run --locked pytest -x -vv --no-cov tests/test_remote_reauthorization_native.py tests/test_remote_setup_native.py tests/test_crypt_consent_native.py tests/test_remote_question_defaults_native.py
```

Passed **58 cases in 666.55s (11:06)** across all shared-fixture consumers:
reauthorization, inline OAuth, source/protection modes, Crypt consent/defaults,
independent writes and explicit Save. Log:
`target/full-check-2026-10-18-shared-native-matrix.log`.

The existing `save_when_ready` function's signature/body was also compared by AST
against HEAD and confirmed unchanged. The fixture/helper extraction keeps the
main setup test module below its previous oversized form without changing its
re-exported fixture API.

Before the final full gate, the quick gate also selects both historical SFTP
cleanup cases explicitly:

```powershell
uv run --locked python scripts/check.py --quick --tests 'tests/test_remote_test_trust.py::test_verified_nested_sftp_survives_unrelated_unknown_wrapper[plaintext]' 'tests/test_remote_test_trust.py::test_verified_nested_sftp_survives_unrelated_unknown_wrapper[encrypted]'
```

Passed **858 fast tests (35.43s)** and **both SFTP cases (20.98s)**, Ruff
lint/format, strict Pyright (zero errors/warnings), rclone policy, validation and
compilation of 515 German messages, and Bandit (zero medium/high; 12 low).
The historical SFTP cleanup failure did not recur; its original Windows cause
remains unproven. Log: `target/full-check-2026-10-18-shared-quick.log`.

## Final full gate

The same full command and fail-fast diagnostic option above completed after
the affected matrix passed. All **1,565 collected cases** ran: **1,564 passed,
one privileged-link skip, no failures in 5,801.52s (1:36:41)**. The fail-fast
option excluded no cases. Coverage thresholds, Bandit and pip-audit then passed;
the script ended with `Full quality gate passed.` and exit 0.

`target/coverage.json` was freshly written on **2026-10-18 at 20:20:01
Europe/Berlin**, after this run started. The gate checked the complete production
module inventory: **7,350/7,764 lines (94.67%)**, every required non-UI module at
least 95%. This supersedes earlier failed/interrupted runs and their stale or
unaccepted coverage artifacts. Both historical SFTP cleanup cases also passed in
the full run; their original native failure cause remains unproven. Production
cleanup/ownership behavior is unchanged.

Main changes are the F2/menu and mount native drivers, the shared
`native_setup_helpers.py` fixture and its setup/reauthorization/Crypt/defaults
consumers, plus testing/status/audit documentation. No production code, dependency
lock, UI strings or catalogs changed. Strict focus, cancellation, external-write,
secret-redaction, protection and explicit-Save checks remain enabled. The final
diff also passes `git diff --check`.

Suggested commit messages for the three logical driver corrections:

```text
Fix native F2 rename test targeting
Keep mount test I/O on the serialized worker
Keep shared native setup tests responsive
```

No commit or publication was performed. Dedicated actual SFTP mount proof,
fresh current packaging/Explorer and remaining manual/release checks are outside
this automated gate and remain pending as recorded in the phase status.
