# Native workflow test synchronization

Date: 2026-10-16. Scope: diagnose the full-suite native focus failures and
correct the test driver. Phase 6 is not started. Production code, dependencies,
configuration handling, UI strings and packaged resources are unchanged.

## Findings and bounded correction

The preceding readiness gate finished with 1,126 passed, two failed and one
skipped in 3,366.90s. Both failures were in
`test_native_real_remote_workflows`, encrypted English/German variants:
`wx.Window.FindFocus()` was `None` after a connection test, although its service
result and native result column were correct. Windows reported SetFocus error
87. The older runtime-update finding concerned the same native-focus symptom
in the preferences workflow. Isolated success did not close either finding.

The remote test driver performed real provider/configuration reads synchronously
after showing its native frame. These bypassed the application's serialized
worker. It also treated an idle worker and no shown form as completion, although
production deliberately schedules the form with `wx.CallAfter` after the worker
result. The Crypt-selection check likewise inspected its callback result after
waiting only for worker idleness. Those are test-driver defects independently
of whether a particular run exposes a focus failure.

The corrected driver:

- Delivers pending native messages after fixture preparation and frame display,
  before assigning initial keyboard focus. This also covers the preferences
  workflow affected by the historical runtime-update finding.
- Performs real provider/configuration readbacks through `Controller.submit`
  while the event loop remains active. Every observed RC call must run off the
  GUI thread, including readbacks rather than just menu actions.
- Waits for creation/editing to return from the complete real form workflow,
  including modal disposal and publication. Crypt selection waits for its actual
  callback result.
- Adds failure-only native focus metadata to the existing exact assertions:
  parent states, native enabled/visible flags, window handles, active event loop
  and modal ownership. It neither pumps events nor retries focus. Native regressions check
  enabled/disabled parents, exclusion of private field values/titles, and that
  collecting metadata preserves focus and enabled state.

All original focus, native-label, source/revision, credential, secret-redaction,
cancellation, deletion-confirmation and stored-value assertions remain. No
timeout is increased. The application does not retry focus, force-enable modal
parents or change its production event loop.

These changes remove known synchronization/responsiveness defects in the test
driver. The diagnostic full run did not reproduce Windows error 87, so its exact
Win32 trigger remains unproven. Do not describe Windows ghosting, a leaked modal
disabler or a production focus defect as established causes. The failure-only
metadata remains available for any recurrence without altering success timing.

## Verification

The final locked quick gate passed 649 fast tests (482 integration/native cases
deselected) in 6.40s, Ruff lint/format, Pyright, policy checks, validation and
compilation of 422 German messages, and Bandit with zero medium/high findings.
Command: `uv run --locked python scripts/check.py --quick`.
Log: `target/focus-fix-quick-final.log`.

A diagnostic full repeat using the test functions collected from baseline
`94b5a0e` passed 1,128 tests with the known symlink skip in 3,443.18s (57:23).
Its failure-only comparison plugin did not replace SetFocus or pump extra GUI
events. External observation recorded only native window state, without titles
or field values; no process/window activation was changed. All full quality
stages passed: overall coverage 5,977/6,415 (93.17%), every non-UI production
module at least 95%, Bandit zero medium/high findings and pip-audit no known
vulnerabilities. Log: `target/focus-full-diagnostic.log`. This repeat establishes
the intermittent nature of the original failure; it does not validate the later
test-driver edits, which were not executed by its already collected functions.

The corrected tests passed **29 selected native cases under coverage in 124.03s**:

```powershell
uv run --locked python -m pytest -q --cov --cov-report=term tests/test_native_choices.py tests/test_native.py tests/test_remote_name_native.py tests/test_remote_native.py tests/test_native_focus_diagnostics.py
```

`COVERAGE_FILE` was set to `target/focus-fix-native.coverage` in that separate
process environment, preserving full-suite evidence. This selection covers the
historical preferences focus check, immediate preceding native dropdown/name
checks, all four English/German and plaintext/encrypted remote workflows and both
enabled/disabled diagnostic cases. All original exact focus assertions and the
new worker-thread assertions passed. Log: `target/focus-fix-native.log`.

The unchanged full command `uv run --locked python scripts/check.py` then passed
against the corrected test sources, without a diagnostic pytest plugin or
coverage-file override:

- **1,130 passed, one skipped in 3,485.22s (58:05)**. Both formerly failing
  encrypted English/German workflows and the earlier preferences focus cases
  passed with their exact comparisons. The two additional tests cover native
  diagnostic privacy and preservation of enabled/focus state.
- Overall measured coverage **5,977/6,415 (93.17%)**. The complete production
  inventory and every required non-UI module passed the existing 95% gate;
  overall coverage passed 85%. The focused selection's coverage is not used for
  these acceptance figures.
- Ruff lint/format (250 files), strict Pyright (zero errors/warnings), policy,
  all 422 German messages and compilation passed. Bandit reported zero
  medium/high findings (nine existing low hints); pip-audit reported no known
  vulnerabilities under the existing editable-project exclusion.
- All four changed/new Python test sources retained their recorded SHA-256
  throughout the final run. No Python source was edited during that run.

Full log: `target/focus-fix-full.log`; coverage: `target/coverage.json` and
`coverage.xml`; source hashes: `target/focus-fix-tested-sources.json`.
The default full command and all original acceptance thresholds are unchanged.

## Manual and release boundaries

The user confirmed green NVDA checks and real-provider OAuth account workflows
(sign-in, cancellation, reauthorization and token renewal) on 2026-10-16.
This is user-supplied acceptance evidence; the diagnostic tools did not repeat
those checks or collect account details/tokens. Historical reports keep their
original executed/unrun distinctions.

The known native symlink test is skipped with Windows error 1314 (required
privilege not held); its skip is not linked-configuration acceptance. Deferred
JAWS, scaling/high contrast, fresh-login/other-account, clean-machine and
external-installer gates remain separate. No new standalone build is needed for
changes restricted to tests and
documentation; previous package evidence is retained rather than called fresh.

The automated blocker is cleared. With the user's NVDA and real-account OAuth
confirmations, Phase 5 meets the agreed development-phase acceptance scope.
This is not acceptance of the deferred release matrix. Phase 6 is eligible to
start subject to its existing usable-WinFsp prerequisite, but no Phase 6 code,
mount workflow or implementation work was started. No commit or publication was
performed.
