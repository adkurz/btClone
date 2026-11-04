# Phase 9 verification — 2026-10-22

Status: **Implementation complete — acceptance pending**. Phase 9 implements real
directory copy, move and one-way sync, UUID-bound profiles, mandatory previews and
explicit review, measured progress, cancellation, fresh retry, filters, limits,
version backups, backend-aware integrity checks and durable history. Scheduling
and bidirectional synchronization are outside this phase. The first release
remains version 1.0 after Phase 10 release acceptance.

Implementation and policy: [ADR 0009](adr/0009-transfers.md).

## Follow-up: preview preparation without a stationary gauge — 2026-10-24

The existing preview gauge was pulsed by a GUI timer, with no measured total.
Remove both: persistent native status and selectable observed comparison counts
remain available in English/German. No percentages are invented. Cancel, Escape
and window close still request one cancellation and retain the modal dialog
until observed completion. The worker, review authority, configuration and
credential policies are unchanged.

Focused command:

```powershell
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_preview_native.py tests/test_transfers_native.py
uv run --locked pytest -q --no-cov tests/test_transfer_preview_native.py::test_preview_dialog_cancellation_waits_and_observed_counts_remain_selectable
uv run --locked ruff check tests/test_transfer_preview_native.py
uv run --locked ruff format --check tests/test_transfer_preview_native.py
uv run --locked bandit -r src -ll
git diff --check
```

Ruff lint/format, Pyright, rclone policy, **779** checked/compiled German messages
and **1,813 fast tests passed** (52.58 seconds). The selected run initially
reported **26 passed / 6 failed** (190.29 seconds): the new text assertions
compared wrapped native labels with unwrapped translations. Compare the same
words while allowing native line wrapping; no production or cancellation/focus
assertion was changed to resolve these failures. All six corrected EN/DE cases
passed on the targeted rerun (4.43 seconds). Affected-file Ruff checks and the
separate Bandit run passed (zero medium/high severity findings).
`git diff --check` passed. The initial combined quick command stopped on its
test failures; its full selection was not rerun after the test-only correction.

Native regressions check a delayed modal dialog without a gauge, persistent
status, selectable observations, all three cancellation routes and waiting for
completion in English/German. Real fixture cases retain preparation cancellation
without review/start, and the six source/protection combinations through fresh
preview, review cancellation, explicit start and content readback.

Physical NVDA/JAWS, scaling/high contrast, a rebuilt package, live cloud accounts
and the unchanged full quality gate were not run for this focused change.
Phase 9 remains **Implementation complete — acceptance pending**.

## Follow-up: simplified preview review — 2026-10-24

Removed the separate Preview status input and redundant ready/loading guidance.
Summary and Planned changes remain selectable; the explicit Start button stays
in the same dialog and Cancel remains the default. A native text warning is
shown only for an invalid or expired preview. The existing worker, list loading,
catalog completeness, expiry and final execution guards are unchanged. No
configuration, credential, persistence or dependency policy changes are involved.
Removed source messages are excluded from the active German catalog and compiled
MO resources; extraction/update/check/compile passed with 780 active messages and
no fuzzy entries.

Focused command:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_native.py tests/test_transfer_text.py tests/test_transfers_integration.py::test_real_sync_preview_limits_overwrites_backup_and_explicit_retry
```

Result: **1,813 fast tests passed** (52.66 seconds), **33 selected tests passed**
(164.77 seconds), including all six native real-transfer cases. Ruff lint/format,
Pyright, rclone policy, catalog checks/compilation and Bandit passed; Bandit found
zero medium/high severity findings. After the final warning-text cache and test
format adjustment, affected-file Ruff checks passed separately. `git diff --check`
passed after trimming catalog-generator trailing blank lines. A sandbox uv cache
write blocked one format invocation; the authorized host invocation passed.

Native cases cover all six source/protection combinations and EN/DE, no status
input, selectable summary/list, disabled start during list loading and injected
catalog failure, expired warnings, explicit refresh/cancel/start, default Cancel,
keyboard search, focus restoration and real content readback. Physical NVDA/JAWS,
scaling/high contrast, a rebuilt package, live cloud accounts and the unchanged
full quality gate were not run for this focused change. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Follow-up: retained failures and automatic error dialogs — 2026-10-24

Failed previews/transfers open a native error dialog once per newly completed
failed run. Its labeled read-only fields support text selection; EN/DE tests
verify focus restoration and suppression of duplicate notifications during a
nested modal poll. Safe preparation/start errors retain their original issue,
profile snapshot and timestamp. Startup cleanup/storage failures cannot erase
the already collected primary issue/diagnostics. Failed writes also retain the
primary result in memory for delivery after storage recovery; permanent device
failure or process termination still cannot provide a durability guarantee.

Completion delivery survives configuration readback/history-query failures.
A successful preview with failed readback becomes a durable failed run and
loses start authority. Explicit fresh preview/review remains mandatory.
Errors, uncertain/partial outcomes and diagnostic-bearing rows are exempt from
automatic history pruning. Cursor-based reads and native Older runs / Newest
runs buttons keep each page at 200 rows; current profile state/details use the
newest page even while old history is displayed. This intentionally permits
database growth instead of discarding earlier errors. Existing secret redaction,
message/UTF-8 limits and visible omission notices remain unchanged. No production
configuration, cloud data, dependency lock, keyring policy or protection mode is
changed by this correction.

Actual verification uses CPython **3.15.0**, wxPython **4.3.2**, external rclone
**1.75.2**, native Windows
controls and disposable configuration/loopback server fixtures:

```powershell
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked pytest -q --no-cov tests/test_transfer_failures_native.py tests/test_transfer_completion_native.py tests/test_transfers_native.py tests/test_transfers_integration.py::test_real_webdav_crypt_and_network_failure
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_failures.py tests/test_transfer_failures_native.py tests/test_transfer_completion.py tests/test_transfer_completion_native.py tests/test_transfer_diagnostics.py tests/test_transfer_preview_native.py tests/test_transfer_metrics_native.py tests/test_transfer_recovery.py tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history
git diff --check
```

The broader native/integration selection passed **40 tests** in 480.43 seconds.
It includes actual HTTP-503 failures from previews and transfers through
WebDAV/Crypt, retained after SQLite reopen, for all six source/protection pairs.
The final quick run's fast suite passed **1,813 tests**, followed by **100 passed,
one failed** in the 101-test focused selection (263.52 seconds). The failing case
was `test_native_real_transfer_profile_preview_confirm_cancel_and_history[rclone_default-plaintext-en]`:
the actual transfer completed and content matched, but `wx.Window.FindFocus()`
returned None at the final list-focus assertion. Diagnostics showed native
active handle 0, a foreground handle different from the tested frame, and an
enabled/visible expected list. The same test passed in the earlier 40-test run.
The trigger remains unproven. Preserve the failed gate and exact focus assertion;
do not insert production focus retries or weaken the test.
The isolated countercheck of that unchanged node passed **one test in 22.01
seconds** (`target/transfer-failure-focus-countercheck.log`):

```powershell
uv run --locked pytest -q --no-cov 'tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history[rclone_default-plaintext-en]'
```

This countercheck does not replace the failed combined gate or prove its cause.

A final storage-recovery adjustment explicitly
retries persisting the pending primary result before consuming it. The affected
service/negative-path selection passed **95 tests** afterward, followed by Ruff
lint/format and strict Pyright with zero errors/warnings:

```powershell
uv run --locked pytest -q --no-cov tests/test_transfer_failures.py tests/test_transfer_completion.py tests/test_transfers.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
```

The earlier quick-only run passed 1,811 tests
before two additional storage/cleanup regressions were added. All 783 German
catalog messages validated. An intermediate test-harness failure (missing
translation callback in a synthetic controller) was corrected; its regression
and the subsequent primary-error preservation cases pass. Sandbox uv interpreter
cache access failed; authorized host reruns passed type checking without changing
the environment lock. The final quick gate stopped at its native failure before
Bandit, so `uv run --locked bandit -r src -ll` was run separately and passed with
zero medium/high findings. Logs: `target/transfer-failure-final-check.log` and
`target/transfer-failure-bandit.log`. The earlier quick-only run was green; the
combined final gate is not green.

No full coverage/dependency-audit gate, rebuilt package, physical NVDA/JAWS,
scaling/high-contrast or live cloud-account acceptance was rerun. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Follow-up: remaining-time investigation — 2026-10-24

The reported roughly ten-second transfer showing Unknown until completion was
not reproduced in a disposable throttled copy. The installed external rclone
1.75.2 emits `stats.eta = null` initially while its sampled speed is zero, then
positive ETA seconds, decreasing to zero. The existing parser accepts these
values and the native column displays them. Keep that column and the conservative
Unknown state when rclone cannot estimate. No production change is warranted by
the observed evidence; this does not reproduce the user's original workload.

The selected-version [accounting implementation](https://github.com/rclone/rclone/blob/v1.75.2/fs/accounting/stats.go)
uses known total bytes, transferred bytes and positive sampled speed. Totals may
change while listing, server-side operations may lack useful speed, and the ETA
describes byte transfer rather than subsequent checking/finalization. A zero ETA
does not authorize a successful state. Do not derive a substitute from preview
totals or claim an estimate for a backend that reports none.

Added `test_transfer_eta_integration.py`: a roughly nine-second bandwidth-limited
real copy through preview, explicit review, execution, polling and history for
all six source/protection pairs; exact content/configuration readback and
plaintext-without-keyring guards remain in place. Native EN/DE metric cases now
exercise running estimates changing from positive to zero and back to Unknown
without stale values or focus/selection changes.

Actual verification:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_eta_integration.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfers.py
git diff --check
```

Passed: Ruff lint/format, strict Pyright (zero errors/warnings), rclone policy,
779 validated/compiled German messages, **1,799 fast tests** (49.49 seconds),
**177 selected tests** (108.71 seconds), and Bandit (zero medium/high findings;
15 low findings). The initial standalone real-source/protection regression also
passed all six cases in 105.53 seconds; standalone EN/DE native checks passed
both cases in 0.52 seconds. `git diff --check` passed. No production strings
changed. The external version was confirmed as rclone 1.75.2; a direct sandboxed
version query encountered a Windows DLL mapping error, and its authorized
read-only host rerun succeeded.

Full gate, live accounts, package and physical NVDA/JAWS acceptance are unrun for
this check. Phase 9 remains **Implementation complete — acceptance pending**.

## Follow-up: saved size display unit — 2026-10-24

General preferences now offers Standard (automatic), Bytes, KB, MB and GB in a
native labeled choice. Successful OK/Apply updates measured list values
immediately; subsequent preview/review/history details use the same selection.
Fixed units retain their unit with decimal two-place half-up rounding. The
selection persists in settings schema v4. Original protected v1/v2/v3 backups,
transaction rollback, revision conflicts, unknown/corrupt-unit refusal, existing
preferences and precise bandwidth limits are preserved. No rclone configuration,
credential access, profile mutation or execution authority change is introduced.

Documented final selection:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_size_unit_settings.py tests/test_size_unit_native.py tests/test_settings.py tests/test_desktop_services.py tests/test_hotkeys.py tests/test_preferences_native.py tests/test_hotkeys_native.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_mnemonics_native.py tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history
git diff --check
```

Final quick result: Ruff lint/format, strict Pyright (zero errors/warnings), rclone
policy, **778** checked/compiled German messages and **1,781 fast tests passed**.
The selected run reported **207 passed / 1 failed** in 216.65 seconds: the unchanged
`test_shortcut_and_unsaved_dismissal[cancel-de]` timed out waiting for native
Ctrl+, delivery before the modal editor opened. All six actual transfers and all
new size-unit tests passed. This broad invocation is **not a clean quick-gate
pass**. The separate affected-group check then passed **40 tests** in 29.60 seconds:

```powershell
uv run --locked pytest -q --no-cov tests/test_size_unit_native.py tests/test_preferences_native.py tests/test_hotkeys_native.py
uv run --locked bandit -r src -ll
```

Bandit passed with zero medium/high findings (15 low findings); final
`git diff --check` passed. The transient native delivery/focus failures remain
recorded below for release/manual follow-up; no test/production retries or weaker
assertions were introduced to hide them.

Earlier feedback: **150** focused persistence/formatting/service tests passed.
The first quick invocation stopped at an unnecessary-isinstance Pyright finding;
the persistence boundary now uses the existing exact-type validation pattern.
The next invocation passed **1,781** fast tests and static/catalog checks, then
reported **202 passed / 6 failed** in the selected native/integration run.
Five failures were test integration errors: a missing modal-driver generator
step in the two reopen cases, and three history expectations that still used
automatic rather than the selected unit. Those expectations now pass the unit.
The sixth failure was the unchanged English hotkey-recording focus assertion
(`test_hotkeys_native.py:193`, TextCtrl instead of Record button). The unmodified
EN/DE focus tests and the four corrected preference cases passed together in a
separate **6-test** run. No production focus retry or weaker assertion was added;
retain the original transient failure for release/accessibility follow-up.

Cases include all five preferences, raw byte preservation, automatic thresholds,
fixed large/tiny/zero values, invalid input, backed-up migrations and injected
backup/transaction failures, compensation/conflicts, immediate row updates,
selection/focus, disabled pending saves, draft/error/retry, Cancel and reopen.
Real rclone fixture transfers cover all six source/protection pairs with the
five display modes distributed across them and inspect list/review/history text.
Catalog extraction/update, corrected German translations and compilation are
included. A sandbox uv interpreter-cache error was retried on the authorized host.

Full regression/coverage, dependency audit, packaging, physical NVDA/JAWS,
scaling/high-contrast and live-provider acceptance were not performed for this
bounded change. Phase 9 remains **Implementation complete — acceptance pending**;
Phase 10 is not started.

## Follow-up: adaptive transfer size units — 2026-10-24

Lists, preview summaries and run/history details automatically use decimal
KB/MB/GB, with two localized decimal places and explicit half-up rounding.
Each cell carries its unit and the column captions are unit-free. Rates use
the same format per second. Rounded 1,000 KB/MB advances to the next unit;
KB is the minimum and GB the maximum. Unknown metrics, stored byte counters,
precise saved bandwidth limits and execution authority remain unchanged.

Command:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfer_text.py tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history
git diff --check
```

Result: **1,743 fast tests** and **106 selected tests passed**, including both
native languages and all six real-transfer source/protection pairs. Ruff
lint/format, strict Pyright (zero errors/warnings), rclone policy, **775** checked
and compiled German messages, and Bandit (zero medium/high findings) passed.
The catalog was extracted/updated with `scripts/translations.py extract` and
`update`, then fuzzy carry-over was corrected before `check` and `compile`.
Final `git diff --check` passed after trimming generated catalog EOF blank lines.

Runtime checked locally: CPython 3.15.0 x64, wxPython 4.3.2 / wxWidgets 3.3.4,
Babel 2.18.0. A separate sandboxed version probe could not persist uv's
interpreter cache; the authorized host retry reported these versions.

Coverage includes SI-versus-binary conversion, zero/tiny files, exact rounding
ties, unit boundaries, post-rounding promotion, the largest supported counter,
fractional rates, mixed units in a row, English/German punctuation, unknown
values and unchanged metrics/settings. Native checks retain selection/focus
while changing units. The real-transfer cases use disposable 1,234,567-byte
payloads across all six source/protection pairs and inspect list/detail output.

Full regression/coverage, dependency audit, packaging, physical NVDA/JAWS,
scaling/high-contrast and live-provider acceptance are not established by this
focused check. Phase 9 remains **Implementation complete — acceptance pending**;
Phase 10 is not started.

## Follow-up: searchable preview items — 2026-10-24

The native per-item preview, independent Source/Destination side, protected
temporary catalogs, structured operation checks and explicit preview renewal are
documented with current commands/results in
[preview list validation](PREVIEW_LIST_VALIDATION.md). This focused extension does
not change the phase boundary or establish release/manual acceptance.

## Follow-up: omit exit codes from review — 2026-10-23

Review omits its process exit-code line for all values, including zero, unknown
and nonzero codes. Existing error messages, redacted diagnostics and clipping
notices remain visible. History details retain codes; persistence, process
failure detection, explicit start consent and native controls are unchanged.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_text.py tests/test_transfer_metrics.py tests/test_transfer_diagnostics.py tests/test_transfers_native.py::test_native_selectable_review_has_cancel_default_and_restores_focus tests/test_transfers_native.py::test_native_recorded_errors_are_selectable_after_history_reopen
git diff --check
```

The quick gate passed **1,660 fast tests** (49.40s) and **87 selected tests**
(1.31s), without skips. Ruff lint/format, strict Pyright, rclone policy, **727**
checked/compiled German messages and Bandit (zero medium/high findings) passed.
Babel extract/update/check/compile were run with reviewed translations and no
active fuzzy messages. Log: `target/transfer-review-exit-code.log`. EN/DE cases
verify review omission, retained errors/history codes, selectable native
read-only content, Cancel default and focus restoration.
Full regression/coverage, dependency audit, packaging, the real-transfer matrix,
physical NVDA/JAWS and live-provider acceptance were not rerun. Phase 9 remains
implementation complete with acceptance pending.

## Follow-up: planned preview work — 2026-10-23

Preview details/review use To transfer / Zu übertragen for reported total size,
Files to transfer for new plus differing comparison records, and future wording
for source removals. Observed comparison counts/errors remain visible. Runtime
speed/ETA, transferred bytes and completed-transfer counters are omitted from
previews. Actual runs retain measured progress, rates, ETA and completed files.
Unknown totals, localized MB precision, deletion placement, native selection,
focus, persisted counters and mandatory start consent are preserved.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_text.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfers_native.py::test_native_selectable_review_has_cancel_default_and_restores_focus tests/test_transfers_native.py::test_native_transfer_form_labels_saved_values_and_review tests/test_transfers_native.py::test_native_recorded_errors_are_selectable_after_history_reopen
uv run --locked python target/probe_preview_size.py
git diff --check
```

The quick gate passed **1,654 fast tests** (48.19s) and **62 selected tests**
(2.48s), without skips. Ruff lint/format, strict Pyright, rclone policy, **726**
checked/compiled German messages and Bandit (zero medium/high findings) passed.
Babel extract/update/check/compile were run; both changed German messages were
reviewed without fuzzy carry-over. Log: `target/transfer-preview-wording.log`.
EN/DE cases cover unknown/zero/known planned sizes, hidden rates even when a
preview reports a nonzero rate, planned files independent of simulated completed
counts, unchanged actual metrics and native read-only selection/Cancel/focus.

The separate size experiment used the installed external rclone, a fresh empty
test configuration, sanitized environment and disposable local directories.
The 23-byte payload produced `bytes=23, totalBytes=23, transfers=1` under dry-run,
with no destination files. This confirms why preview accounting must use planned
wording even when rclone reports nonzero simulated transferred counters.

Full regression/coverage, dependency audit, the full source/protection matrix,
packaging, physical NVDA/JAWS and live-provider acceptance were not rerun.
Phase 9 remains implementation complete with acceptance pending; Phase 10 is not
started. Prior evidence below retains its original scope.

## Follow-up: deletion placement and ready state — 2026-10-23

The user's follow-up places the deletion counter at the end of the next file
summary section. Preview reports append their counter after expected file changes;
actual runs append observed deletions after completed-file metrics. Zero and
unknown values, estimate/actual distinctions and all existing information remain.
The REVIEW state now displays Ready to transfer / Bereit zur Übertragung.
Persisted state and mandatory explicit start consent are unchanged.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_text.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfers_native.py::test_native_selectable_review_has_cancel_default_and_restores_focus tests/test_transfers_native.py::test_native_transfer_form_labels_saved_values_and_review tests/test_transfers_native.py::test_native_transfer_context_parity_and_empty_space
git diff --check
```

The quick gate passed **1,648 fast tests** (47.63s) and **56 selected tests**
(2.60s), without skips. Ruff lint/format, strict Pyright, rclone policy, **725**
validated/compiled German messages and Bandit (zero medium/high findings) passed.
Babel extract/update/check/compile were run and the changed German caption was
reviewed without fuzzy carry-over. Log: `target/transfer-review-followup.log`.
Native EN/DE cases retain selectable read-only content, a preceding label, Cancel
default, focus restoration, saved deletion-limit values and context-menu parity.

This display-only follow-up did not rerun the full regression/coverage gate,
dependency audit, real-transfer matrix, packaged build, physical NVDA/JAWS or
live-provider acceptance. Prior evidence below retains its original scope.
Phase 9 remains implementation complete with acceptance pending.

## Readable transfer review and history — 2026-10-23

Summaries omit internal UUIDs while models, stable binding and persisted records
remain unchanged. Actual execution deletions appear near the top, including zero
and unknown. Preview reports explicitly identify estimates without file changes
and distinguish copy/move/sync effects. Compact EN/DE text retains resolved paths,
configuration path, filters, concurrency, checksum choice, backup location,
deletion/bandwidth limits, counters, localized timestamps, exit code and redacted
diagnostics. Native review remains selectable and read-only with a preceding
label, Cancel default and focus restoration.

Final verification:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_text.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfer_diagnostics.py tests/test_transfer_form_native.py tests/test_transfers_native.py::test_native_selectable_review_has_cancel_default_and_restores_focus tests/test_transfers_native.py::test_native_recorded_errors_are_selectable_after_history_reopen
git diff --check
```

The quick gate passed **1,648 fast tests** (47.29s) and **97 selected tests**
(6.04s), with no skips. Ruff lint/format, strict Pyright (zero errors/warnings),
rclone policy, **725** checked/compiled German messages and Bandit (zero medium/
high findings) passed. Log: `target/transfer-review-final.log`. Babel extract,
update, reviewed German translations, check and compile were run; active messages
have no missing/fuzzy entries. Generated MO resources are present locally.

The preceding wider selection documented in TESTING.md passed **137 cases** and
failed **4 English display assertions** (286.63s). It included the real
six-source/protection transfer workflow, preview cancellation, restart and
completion checks. The four failures rejected Python's literal None, which had
also become the English empty-filter label. The display now says No exclusions;
the unchanged assertions passed in the final native form selection. This wording
change did not repeat the wider real-transfer matrix. Log:
`target/transfer-review-quick.log`.

Earlier quick attempts stopped on the existing English/German terminology rules:
English uses remote and German uses Verbindung. Both labels were corrected
without changing those tests; the targeted localization/text run passed 35 cases.
The initial sandbox uv attempt failed on interpreter-cache permissions; authorized
host runs used the existing installed uv and isolated rclone fixtures.
No installation, global PATH change or production data was involved.

Final `git diff --check` passed. No new manual NVDA/JAWS, packaged build, scaling/
high-contrast, live-cloud, full coverage or dependency-audit evidence is claimed.
Historical acceptance gaps remain separate. Phase 9 remains implementation
complete with acceptance pending; Phase 10 is not started.

## Physical configuration-target protection (R2) — 2026-10-23

Transfer preflight now protects the approved configuration path and its verified
physical target. The original root check compared physically resolved endpoints
only with the approved path and could therefore copy an active configuration
opened through a junction. The exclusion applies to source/destination/backup,
wrappers and existing saved profiles at Save, preview and final execution.
Existing configuration observations still refuse a changed junction target.
No relocation, ACL write, secret-store policy, migration, UI/focus change or new
translation is introduced. Direct use and safe disjoint sibling transfers remain
supported; R1's descendant checks and independent-writer boundary remain intact.

The R2 commands and regression matrix are documented in
[Testing](archive/TESTING_THROUGH_2026-11-04.md#phase-9-transfers). The bounded quick command was:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_safety.py tests/test_transfer_local.py
```

It passed **1,545 fast tests** (50.83s), **50 selected tests** (0.61s), Ruff
lint/format, strict Pyright, rclone policy, **715** checked/compiled German
messages and Bandit (zero medium/high findings).

```powershell
uv run --locked pytest -q --no-cov tests/test_transfer_safety.py tests/test_transfer_config_target.py
uv run --locked pytest -q --no-cov tests/test_transfer_save_native.py
```

The first command passed **24 tests** (330.59s), including all **6 real
source/protection cases** in the new junction matrix. Copy/move/sync, each
endpoint role, direct and nested-alias paths, existing unsafe profiles and
post-review profile changes are rejected before transfer launch/history writes.
Safe sibling copies retain exact bytes and linked configuration identity/mode;
same-byte junction retargeting is refused. Plaintext rejects any keyring access.
No cases were skipped. The native command passed **12 tests** (217.76s), covering
all six source/protection pairs and EN/DE selectable errors, editable drafts,
correction, cancellation and focus. This passing selection does not explain or
resolve the historical intermittent focus failures. Final `git diff --check`
passed.

Initial attempts could not resolve uv in the current PATH, including a host
retry. Direct `.venv` Python feedback then stopped with **18 fixture-setup errors**
at the sandbox temporary-directory boundary, before assertions. Subsequent host
commands prepend only the existing local uv and selected rclone directories to
their process PATH; no machine/user PATH or dependency version was changed. The
tested rclone reports **1.75.2**, despite its older installation-directory name.
A sandbox version probe also failed at Windows DLL loading; its host rerun
succeeded. These environment failures are separate from the passing checks above.

Other review findings, the historical native focus failures,
full regression/coverage, dependency audit, fresh package, physical NVDA/JAWS and
live-account acceptance remain separate. Phase 9 remains **Implementation
complete — acceptance pending**; Phase 10 is not started.

## Local descendant junction containment (R1) — 2026-10-23

The code review reproduced ordinary writes through an existing destination child
junction and copying of private state through a source junction with
`copy_links=true`. Existing endpoints and their ancestors had been checked, but
not the complete local trees. The fix adds bounded read-only descendant validation
at Save, preview/review, final execution and directly before the child launch.
Contacted local backends with `copy_links`/`links` enabled or unrecognized values
are refused without changing settings. Existing localized errors and native focus
behavior are reused. [ADR 0009](adr/0009-transfers.md) records budgets and the
independent-writer boundary; this is not a universal namespace lock.

Verification commands are in [Testing](archive/TESTING_THROUGH_2026-11-04.md#phase-9-transfers).
The final command, after retaining the final config check following tree scanning,
was:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_local.py tests/test_transfer_safety.py tests/test_transfer_links_integration.py::test_local_backend_link_options_and_final_launch_check
```

It passed **1,539 fast tests** (49.72s), **50 selected tests** (95.69s), Ruff
lint/format, strict Pyright, rclone policy, **715** checked/compiled German
messages and Bandit (zero medium/high findings). Unit cases include valid false
local options through alias/Crypt/chunker without links, cancellation/bounds and a
configuration change during the final scan. The selected real process-boundary
cases cover all six source/protection pairs. No skips/errors were reported.

The native command `uv run --locked pytest -q --no-cov
tests/test_transfer_save_native.py` completed with **11 passed, 1 failed**
(208.87s). All six new real descendant-junction error/draft-retention steps had
succeeded. The failure was the unchanged immediate table-focus assertion after
the later storage-error edit for `explicit_path-encrypted-de`; Windows reported
SetFocus error 87 and FindFocus returned None. The isolated exact node command
`uv run --locked pytest -q --no-cov
"tests/test_transfer_save_native.py::test_native_transfer_save_failure_correction_and_cancel[explicit_path-encrypted-de]"`
passed **1 test** (19.77s). Neither the assertion nor production focus behavior
was changed to obtain that result. The full native selection remains recorded
as failed evidence, and the cause of this intermittent failure remains unresolved.

The first sandbox invocation failed on uv interpreter-cache persistence. Its
host rerun used a separate log because the failing sandbox shell still held the
original log open. Initial focused unit feedback passed **122 tests** (3.17s).
The broader first quick selection passed **1,532 fast tests** (46.45s), then
finished with **134 passed, 6 failed** in its selected matrix (480.13s). Every new
unsafe Save/preview/execute check passed. Each failure occurred afterward in the
ordinary Move case following Copy to the same destination: its dry-run returned
exit zero with an error record, so the existing report policy rejected review.
An exact diagnostic case reproduced **1 failure** (22.15s).

A separate real CLI probe compared the argument builder's AST with HEAD, proving
the arguments were unchanged, and used identical disposable source/destination
files. The installed rclone emitted `= same.txt` and `! same.txt` with exit code
zero. The diagnostic probe passed **1 test** (2.22s); no actual move occurred and
the source bytes survived. This additional pre-existing limitation (R5) is not
claimed fixed by R1. The error-report guard was not weakened.

The corrected R1 matrix keeps every unsafe-case assertion and gives each clean
copy/move/sync operation an independent destination seeded with different bytes.
It additionally requires the exact old bytes under each run's backup UUID and
checks source removal for Move. This separates R1 containment/normal overwrite
coverage from the independently recorded matched-Move report defect. The command
`uv run --locked pytest -q --no-cov tests/test_transfer_links_integration.py::test_junctions_block_save_existing_preview_and_late_execution`
passed **all 6 source/protection cases** (246.74s), with no skips/errors. The
original failed selection remains recorded separately. The additional matched-Move
behavior is consistent with the selected-version upstream
[matched-file move logger](https://github.com/rclone/rclone/blob/v1.75.2/fs/sync/sync.go).

The existing real sync/overwrite/backup/deletion-cap regression command
`uv run --locked pytest -q --no-cov tests/test_transfers_integration.py::test_real_sync_preview_limits_overwrites_backup_and_explicit_retry`
passed **1 test** (10.28s).

Logs are `target/r1-unit-host.log`,
`target/r1-check.log`, `target/r1-final-check.log`, `target/r1-native.log`,
`target/r1-native-exact.log`, `target/r1-backup.log`,
`target/r1-matrix-diagnostic.log`, `target/r1-matched-move-probe.log` and
`target/r1-matrix-corrected.log`. The additional diagnostic probe is retained
as ignored `target/r1_matched_move_probe.py`.

Final Ruff lint/format and `git diff --check` passed. No commit was performed.

No profile/history migration, protection/credential change, ACL rewrite or
automatic retry is introduced. Review findings R2-R5 are separate work. Full
coverage/regression, dependency audit, a fresh package, physical keyboard/NVDA/JAWS,
scaling/high-contrast and live-account acceptance are not established by these
focused checks. The earlier intermittent focus failure is not claimed resolved.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started.

## Effective backend roots and overlap correction — 2026-10-23

The read-only review reproduced real copy/sync previews between different
WebDAV definitions that pointed at identical or nested physical directories.
A sync from `/parent/` to `/parent/child/` reached REVIEW with one planned
deletion inside the source tree. No actual unsafe transfer was started.
Full backend-option fingerprints had hidden the shared resource.

`domain/transfer_paths.py` now compares effective URL roots and literal endpoint
paths. URL escapes, dot segments, host spelling and IPv6 spellings are normalized;
credentials/vendor settings and differing ports/schemes on one host do not prove
separation. Ambiguous URLs fail safely. Wrapper transformations retain whole-root
reservations. Other backend types may compare paths with identical terminal
settings; differing settings of the same backend are unproven and conservatively
refused. Socket routing cannot establish separate WebDAV namespaces. These
memory-only identities never enter state/UI or disclose credentials.

Saving, previewing an existing profile and final execution all use this check,
including optional backups. No config/profile migration, keyring policy change,
UI widget/string or automatic restart is introduced. Existing localized
TRANSFER_INPUT guidance is retained. Different hostnames/backend types remain
conventional boundaries: arbitrary server aliases, redirects or shared exports
across those boundaries cannot be inferred from configuration. The usage guide
documents conservative refusals and explicit alternatives.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_paths.py tests/test_transfer_safety.py tests/test_transfers.py tests/test_transfer_overlap_integration.py tests/test_transfers_integration.py::test_real_transfer_matrix
uv run --locked pytest -q --no-cov tests/test_transfer_save_native.py
git diff --check
```

Results: **1,501 fast tests** (45.81s), **121 selected tests** (363.75s), and
**12 native cases** (197.00s) passed, without skips or setup/teardown errors.
Selections overlap and are not additive coverage evidence. Ruff lint/format,
strict Pyright (zero errors/warnings), rclone policy and 715 German messages
checked/compiled passed. Bandit reported 15 low and zero medium/high findings.
Evidence: `target/transfer-overlap-check.log`, `target/transfer-overlap-native.log`.
The sandbox uv-cache error was resolved with authorized host execution.

The new real regression covers all six source/protection pairs. Copy/move/sync
refuse identical/nested URL-root profiles on Save and preview, even if unsafe
profiles were already persisted. No transfer child or history entry is created.
Backups overlapping the source are refused. Valid disjoint WebDAV copy/sync jobs
retain exact payload readback; the unchanged real direction matrix covers move
source removal too. Final execution refuses a profile made unsafe after a valid
preview. Config bytes, original source data and backup contents remain preserved;
plaintext tests fail on any credential-backend access. Native EN/DE tests retain
selectable errors, editable drafts, correction/cancel and focus assertions.

Observed runtime remains Python 3.15.0, wxPython 4.3.2 and external rclone 1.75.2.
The WebDAV URL rules were checked against the matching upstream source linked
in ADR 0009 and exercised by the real loopback server.

Full regression/coverage, dependency audit, fresh packaging, physical keyboard,
NVDA/JAWS, scaling/high contrast and live-provider acceptance remain unrun for
this focused correction. The earlier intermittent post-transfer focus failure
is not diagnosed or claimed fixed. Phase 9 remains implementation complete with
acceptance pending; Phase 10 is not started.

## Transfers with running mounts

The user replaced the blanket mount/transfer exclusion with per-start consent.
Save/remove profiles and prepare real previews while mounts run. After ordinary
explicit review, check owned process liveness on the worker, show a native Yes/No
warning only for running mounts, and require Yes for this execution. No is the
default. No/Escape/close starts no transfer; no consent is persisted. Dead/retained
mounts do not trigger the warning. Execution rechecks mount liveness and retains
fresh review/expiry, source/protection mutation and single-transfer guards.
New mounts and automatic recovery still wait for an active transfer.

The warning explains open-file/pending-upload conflicts, possible data loss and
delayed mount visibility. It does not coordinate simultaneous writes or establish
conflict protection. The mount process, launch context and cache remain owned and
untouched. English/German help/catalogs and native focus restoration are updated.

Verification commands:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_mounts.py tests/test_transfers.py tests/test_transfer_completion.py tests/test_transfers_integration.py
uv run --locked pytest -q --no-cov tests/test_transfer_mounts_native.py -x
uv run --locked pytest -q --no-cov tests/test_transfers_native.py tests/test_transfer_preview_native.py tests/test_transfer_completion_native.py
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_mounts.py tests/test_transfer_completion.py
```

The initial quick gate passed **1,422 fast tests** (48.54s) and **110 selected
tests** (522.14s), including real transfer integrations. After adding cancellation
coverage for the mount-check stage, the final quick gate passed **1,424 fast
tests** (51.80s) and **14 selected tests** (0.67s). Cancellation/closing during the
check cannot warn or launch; cancellation restores the normal review status.
Both gates passed Ruff lint/format, strict Pyright (zero errors/warnings), rclone
policy, validation/compilation of **717 German messages** and Bandit (15 low,
zero medium/high). The new real native matrix passed **6 tests**
(287.11s), without skips or setup/teardown errors. Evidence:
`target/transfer-mounts-quick.log`, `target/transfer-mounts-final-quick.log` and
`target/transfer-mounts-native.log`.

The existing native transfer/preview/completion selection passed **38 tests**
(297.00s), without skips or setup/teardown errors; evidence:
`target/transfer-mounts-regression-native.log`. Final `git diff --check` passed.
No production configuration or cloud data was used. The sandbox's uv-cache
permission failure was resolved by running the locked commands with authorized
host execution.

The native matrix uses real isolated WinFsp mounts and same-remote downloads and
uploads for all six source/protection pairs, with both languages. Automated
MessageDialog responses check the Yes/No/No-default style and translated warning;
they do not establish physical screen-reader or keyboard acceptance. The first
new-test attempts exposed an invalid absolute remote test path and a missing
`writers_closed=True` on fixture unmount. Both fixture errors were corrected;
production path/stop safeguards were not changed.

No fresh full gate, package, physical NVDA/JAWS or live-cloud acceptance is claimed.
Phase 9 remains **Implementation complete — acceptance pending**.

## Combined preview and review

Review and start is now available for a selected profile before a preview exists.
It always creates a fresh real dry-run, shows native cancellable progress, then
opens the existing selectable review automatically after successful final
validation and same-source readback. The separate preview menu action is removed
from both main and context menus. Explicit Start, five-minute expiry, single-use
review and execution revalidation remain unchanged. Cancelling either dialog
never executes a transfer; every subsequent attempt prepares a new preview.

Comparison totals are unknown, so progress uses a named indeterminate native
gauge and selectable observed counts without moving focus on updates. Cancel,
Escape and window close request the same stop and wait for observed completion.
Preparation failures and failed final validation close progress without review.
The package probe now dispatches one menu command and waits for automatic review.

Actual bounded verification:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfers.py tests/test_transfer_safety.py tests/test_transfer_completion.py tests/test_transfer_restart.py
```

Result: **1,418 fast tests passed** (49.83s), **96 selected tests passed** (3.54s).
Ruff lint/format, strict Pyright (zero errors/warnings), rclone policy, validation
and compilation of **714 German messages**, and Bandit (15 low, zero medium/high)
passed. Evidence: `target/transfer-combined-quick.log`. The sandbox's uv-cache
permission failure was resolved by rerunning the locked checks with authorized
host execution. Final Ruff lint/format and `git diff --check` passed again after
updating the package probe.

```powershell
uv run --locked pytest -q --no-cov tests/test_transfer_preview_native.py tests/test_transfers_native.py tests/test_transfer_completion_native.py tests/test_transfer_restart_native.py tests/test_mnemonics_native.py
```

Result: **58 passed** (457.69s), with no skips or setup/teardown failures. The six
real source/protection pairs cover fresh dry-run, automatic review, cancelled
review without destination writes, a second fresh preview and confirmed exact
payload transfer, failed configuration validation and restart recovery. Additional
native cases cover pre-launch cancellation while the worker is held, duplicate
activation, execution failure, main/context parity, English/German selectable
counts, button/Escape/window-close cancellation, focus restoration and mnemonics.

No fresh full gate/coverage, dependency audit, packaged build/probe, physical
NVDA/JAWS, keyboard-only/scaling/high-contrast or live-provider acceptance is
claimed. This focused change does not alter configuration storage, credentials,
transfer execution or cancellation services. Phase 9 remains **Implementation
complete — acceptance pending**; Phase 10 is not started.

## Retained transfer errors

The reported production run had complete byte counts but exit code 1, one measured
error and 69 completed files out of 70 expected. Read-only remote comparison found
one missing destination file; the original provider error had been discarded by
the pipe reader. That historical error cannot be recovered. No production
transfer was retried or cloud content modified during the investigation/change.

Each run now stores bounded redacted error messages in its existing history JSON.
The existing selectable native Details dialog displays them after SQLite reopen,
with localized failure guidance, missing-history text and diagnostic-limit notices.
Messages retain upstream language. Redaction runs before clipping/persistence;
raw JSON metadata, URLs, quoted values, auth/cookie/credential material, opaque
identifiers and response bodies are excluded. No new config/keyring access,
automatic retry, repeated modal warning or error-text speech announcement is added.
Native focus and existing preview/review safeguards remain in place.

Actual verification:

- Initial parser/history selection: **93 passed**. Subsequent security review
  added control-character, unstructured-output and Unicode-budget regressions;
  the final parser/history selection passed **100 tests**. A new long-path test
  initially supplied an opaque identifier that was already redacted, so its
  fixture now uses spaced directory components to exercise actual clipping.
- The documented broader quick command in `docs/TESTING.md` passed **1,411 fast
  tests** (47.77s) and **160 selected tests** (749.23s), with no skips or
  setup/teardown errors. Evidence: `target/transfer-diagnostics-check.log`.
- After the final security/budget changes, the following locked command passed
  **1,418 fast tests** (48.09s) and **106 selected tests** (187.83s), without
  skips or setup/teardown errors:

  ```powershell
  uv run --locked python scripts/check.py --quick --tests tests/test_transfer_diagnostics.py tests/test_transfers.py tests/test_transfers_integration.py::test_real_webdav_crypt_and_network_failure
  ```

  Evidence: `target/transfer-diagnostics-final-check.log`. All six real
  source/protection Crypt/WebDAV cases retained HTTP 503 errors across SQLite
  reopen, with fixture credentials and server URLs excluded from diagnostics.
  The final two native EN/DE details cases were also explicitly repeated:

  ```powershell
  uv run --locked pytest -q --no-cov tests/test_transfers_native.py::test_native_recorded_errors_are_selectable_after_history_reopen
  ```

  Result: **2 passed** (0.69s), including selectable read-only error text, reopened
  history and focus restoration.
- Ruff lint/format, strict Pyright (zero errors/warnings), rclone policy and
  validation/compilation of **709 German messages** passed. Bandit reported
  15 low, zero medium/high findings; `git diff --check` passed. Sandbox uv-cache
  access failed; the affected locked commands were rerun with authorized host
  execution. No production config/cloud write or transfer retry was performed.

No fresh full gate/coverage, dependency audit, packaging, physical NVDA/JAWS,
keyboard-only/scaling/high-contrast or live-provider acceptance is claimed.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started.

## Blocked configuration and expired previews after restart

Read-only production diagnosis confirmed that the saved preview had been marked
INTERRUPTED/OUTCOME_UNKNOWN on restart. The active configuration's bytes still
differed from its saved observation; startup returned CHANGED and withheld remote
readiness. This correctly blocked configuration-dependent launches, but Transfers
offered only generic guidance and its refresh action reread history without
checking configuration readiness. The prior completion correction did not cover
the fresh-start recovery path.

The native Transfers button and Transfer/context menus now expose Check
configuration independently of selected rows, loaded profiles and configuration
readiness. F5/Ctrl+R use the same recovery path when readiness is unavailable.
The worker revokes old review authority and reloads the existing source through
the configuration service. Successful readback publishes its exact current view
before restoring profile actions. Unresolved configuration states open the
existing Configuration dialog; missing rclone opens Installations. No source,
protection, credential, cache or launch safeguard is relaxed.

Preview history now uses TRANSFER_REVIEW after restart, retaining actual counters
and existing timestamps. Previously interrupted preview records receive the same
safe classification and the localized caption New preview required. Interrupted
actual writes retain OUTCOME_UNKNOWN. An old preview cannot authorize a transfer.
The small recovery/help UI helper keeps the main transfer controller below 400
physical lines. Native controls and selectable error dialogs are retained.

Regression evidence:

- Original code reproduced the missing recovery action in the first native
  default/plaintext startup case: 1 failed in 10.65s
  (`target/transfer-restart-before.log`).
- The first corrected run had 15 passes and three German test failures in 86.80s:
  the test asked gettext for an English substring that was not a complete source
  message. It now checks the actual localized native button caption against the
  guidance. No product assertion or timeout was removed or relaxed. Evidence:
  `target/transfer-restart-fixed.log`.
- Babel extraction/update/check/compile ran; five new/changed translations were
  completed and fuzzy carry-over cleared. All **705 German messages** validated.
- The documented command
  `uv run --locked python scripts/check.py --quick --tests tests/test_transfer_restart.py tests/test_transfer_restart_native.py tests/test_transfer_completion_native.py tests/test_transfers_native.py tests/test_mnemonics_native.py tests/test_config_discovery.py`
  passed: **1,389 fast tests** in 47.79s and **72 selected tests** in 420.58s,
  with no skips or setup/teardown errors. Ruff lint/format, strict Pyright,
  rclone policy, 705-message catalog validation/compilation and Bandit
  (15 low, zero medium/high) passed. `git diff --check` passed after trimming
  Babel's extra trailing catalog blank line. Evidence:
  `target/transfer-restart-check.log`.
- Six fresh-controller native restart cases prove recovery through button/menu/F5,
  unchanged configuration bytes/UUID, actual new-profile persistence and a fresh
  dry-run. Four missing-file/changed-default cases prove accessible recovery,
  unchanged original binding and retry through the Configuration dialog. Both
  protection modes and languages are covered. Existing transfer focus assertions
  passed; the historical failures below remain unexplained.

No new full gate, packaging, physical keyboard/NVDA/JAWS or live-provider transfer
acceptance is claimed. Phase 9 remains **Implementation complete — acceptance
pending**; Phase 10 is not started.

## Preview completion after configuration changes

Read-only diagnosis of the reported job showed that rclone completed its dry-run
in about 2.3 seconds with exit code 0, zero observed changes and zero errors.
The Activity entry immediately afterward was `config_conflict`; the current
configuration hash differed from the active binding's saved observation.
No secret values were printed, and no configuration, production state or cloud
content was changed by this diagnosis. OAuth token renewal is one possible cause
of a same-file change; the origin of this production change was not established.

The final `prepare()` could raise after `poll()` had already persisted REVIEW
and released the process. The UI error handler cleared the review token but left
the lists and current run on PREVIEWING, with no active process to trigger another
poll. This was a completion/display defect, not a directory scan taking minutes.

Final validation now catches typed operation failures, records a terminal FAILED
preview with the actual exit code/timestamps/counters and safe issue code, then
returns that result for native rendering. It grants no review token. Same-source
configuration readback runs after previews too, before the GUI offers another
action. Original-context comparison, explicit fresh preview and confirmation
remain mandatory. Existing selectable English/German messages are reused; no new
catalog entries, source/protection rules or credential policy are introduced.

Regression evidence:

- Original implementation: 8 new completion unit cases failed, 2 active-ownership
  cases passed (`target/transfer-completion-before.log`). The first native
  plaintext/default-source case reproduced the stale current run and timed out
  awaiting a terminal UI result, 1 failed in 17.62s
  (`target/transfer-completion-native-before.log`).
- Corrected implementation: all 16 new cases passed in 106.29s, including six real
  native source/protection pairs (`target/transfer-completion-fixed.log`). Each
  native case updates an isolated same-mode config through actual rclone at
  completion, checks both lists, status, current metadata, rejected old review
  and an explicit successful fresh preview. The destination remains absent.
- The documented command
  `uv run --locked python scripts/check.py --quick --tests tests/test_transfer_completion.py tests/test_transfer_completion_native.py tests/test_transfers_integration.py tests/test_transfers_native.py`
  passed: **1,377 fast tests** in 48.47s and **61 selected tests** in 616.89s,
  with no skips or setup/teardown errors. Ruff lint/format, strict Pyright,
  rclone policy, validation/compilation of **702 German messages** and Bandit
  (15 low, zero medium/high) passed. `git diff --check` passed.
  Evidence: `target/transfer-completion-check.log`. The selected native transfer
  focus assertions passed in this run; this does not explain the historical
  failures retained below.
- Sandbox uv interpreter-cache writes were denied. Host-side locked runs supplied
  the actual regression evidence; sandbox cache failures are not test results.

No new full gate, packaging, physical keyboard/NVDA/JAWS or live-provider transfer
acceptance is claimed. Phase 9 remains **Implementation complete — acceptance
pending** and Phase 10 is not started.

## Remote directory notation and separate validation dialogs

The reported `/test` to `/` draft failed in `Endpoint` construction because
remote paths are stored relative to the selected definition. The generic form
message also mentioned backup-location compatibility even when backups were
disabled. The empty-backup behavior itself was correct.

The editor now accepts one leading slash as remote-relative notation, keeping
strict relative domain/persistence paths. `/test` becomes `test`, `/` becomes
the empty remote-root path. Double leading slashes, traversal, backslashes,
inline remote names and control characters remain rejected. Local directory
policy and backend preflight/collision checks remain unchanged.

The validation text field is removed. Local validation opens the existing
selectable native error dialog with safe translated text; invalid directory and
non-numeric fields, and incompatible backup locations, regain correction focus.
Worker errors retain their existing single dialog and editable draft behavior.
English/German text, catalogs, usage and ADR 0009 describe the relative notation.

Native regressions reproduce Dropbox `/test` to Rattenschlüssel `/` without
backups using real rclone aliases to disposable local directories. All six
source/protection pairs save and reopen the exact normalized profile; no transfer
is authorized by saving. Both languages exercise selectable error dismissal,
unsafe inputs, correction focus and backup-location mismatch. Existing worker
failure/correction tests now verify dialog contents instead of an inline field.

Verification:

- `extract`, `update`, `check` and `compile` refreshed and validated **702 German
  messages**, with reviewed translations and no fuzzy/missing entries.
- The initial sandbox invocation could not query the interpreter because uv's
  sandbox cache returned access denied. The host quick command ran static checks
  and **1,367 fast tests** successfully (46.65s).
- Its native selection finished with **53 passes, one setup failure and one
  resulting teardown error** (328.44s). The new default/encrypted/German alias
  fixture batched two real encrypted writes, listing and default discovery into
  one existing eight-second worker wait. That wait expired while the worker
  still held an RC authentication file; teardown reported Windows error 32.
  Log: `target/transfer-validation-dialog-check-host.log`.
- The fixture now submits each real setup operation separately through the
  existing worker helper. No production behavior, assertion, timeout, cleanup
  safeguard, retry or artificial delay was changed to address this failure.
- Repeating
  `uv run --locked python scripts/check.py --quick --tests tests/test_transfer_save_native.py tests/test_transfer_form_native.py tests/test_transfers_native.py`
  passed Ruff lint/format, Pyright, rclone policy, 702-message catalog validation/
  compilation and **1,367 fast tests** (46.02s). The selected native suite had
  **53 passes and one failure** (339.69s), with no setup/teardown errors. All six
  slash-path save/reopen cases, all six worker-error cases, and both-language
  directory-error/dialog tests passed. Log:
  `target/transfer-validation-dialog-check-final.log`.
- The existing real-transfer workflow failed its post-transfer profile-table
  focus assertion in default/plaintext/English. Failure metadata reports no
  active test-thread window or focused control, with enabled/visible expected
  controls and no leaked modal dialog. Similar unresolved focus failures are
  recorded in the earlier follow-up below; their precise cause is still unproven.
  No focus assertion was removed or relaxed. The overall quick gate is **not
  green**; the first run's successful focus cases do not explain this failure.
- `uv run --locked bandit -r src -ll` passed separately because the quick command
  stopped before Bandit. Log: `target/transfer-validation-bandit.log`.
- `uv run --locked pytest -q --no-cov 'tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history[rclone_default-plaintext-en]'`
  passed the isolated focus countercheck in **17.05s**. Log:
  `target/transfer-validation-focus-countercheck.log`. This does not explain or
  erase the failed broader run. `git diff --check` passed.

Fresh full coverage/dependency audit, packaged builds, physical NVDA/JAWS,
keyboard/scaling/high-contrast and live cloud-account acceptance were not run.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started. No production configuration or cloud data was used or modified.

## Profile save-error correction follow-up

The controller now submits validation/storage while the same native profile
editor remains modal. Only successful persistence closes it. Failure restores
all editable values and focus before the standard safe error dialog; after
dismissal, users can correct/retry or cancel. The selectable validation details
retain the translated issue. Pending work freezes inputs and rejects repeated
OK, Cancel, Escape and window close. A draft keeps one UUID across retries.
Existing profiles are changed only by a successful Save.

Changed production modules: `ui/transfer_controller.py` and `ui/transfer_form.py`.
No worker/configuration/credential/transfer-execution policy changes are needed;
filesystem and storage work remain off the GUI thread. The existing English/
German messages are reused; POT/PO references and compiled resources are refreshed.

`tests/test_transfer_save_native.py` uses the real serialized worker, rclone
preflight, modal error dismissal and SQLite reread in all six source/protection
pairs. It covers local numeric validation, a missing source, injected storage
failure, retained complete drafts/identities, correction, cancellation, keyboard
focus and pending-save dismissal guards. Tests use disposable fixtures only.

Initial verification:

- The new six-case native regression passed separately in 97.25s. The final
  quick selection also passed all six, including local numeric validation and
  storage-failure correction.
- `uv run --locked python scripts/check.py --quick --tests tests/test_transfer_save_native.py tests/test_transfer_form_native.py tests/test_transfers_native.py`
  passed static/policy/catalog checks and **1,367 fast tests** (45.77s), then
  **45 of 46 selected cases** passed (227.80s). The command exited 1 on the
  existing real-transfer history-details assertion for explicit encrypted German:
  Windows reported SetFocus error 87 and details resolved the profile's latest
  run instead of the selected history row. The precise trigger is unproven.
  Log: `target/transfer-save-check.log`. No test assertion was removed or weakened;
  failure-only native ownership/focus metadata now precedes the history lookup.
- The stopped gate had not reached Bandit. The separate
  `uv run --locked bandit -r src -ll` passed: 15 low, zero medium/high findings.
  Log: `target/transfer-save-bandit.log`.
- `uv run --locked pytest -q --no-cov tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history`
  passed all six source/protection cases in 102.37s. Log:
  `target/transfer-save-history-countercheck.log`. This isolated success does not
  explain the first run's Win32 focus failure. The process had already collected
  its tests before the new failure-only history-focus assertion was added.
- The identical quick command was repeated with the diagnostic assertion:
  **1,367 fast tests passed** (45.49s), followed by **43 selected passes and three
  focus failures** (228.03s). Log: `target/transfer-save-check-final.log`.
  All six save-error/correction cases passed again. The existing real-transfer
  workflow failed its profile-table focus assertion in default/encrypted/German
  and explicit/encrypted/German, and the new history-focus assertion in explicit/
  plaintext/English. Expected controls and parents were native-enabled/visible;
  two failures had no active window on the test thread, and the history case
  reported SetFocus error 87. No leaked modal or disabled parent was recorded.
  These observations do not establish the precise cause or prove a production
  focus regression. The broader native selection remains unresolved; neither
  quick invocation is reported green. No retries, delays, activation workaround
  or reduced assertions were added. Bandit had already passed separately above.
- Both quick invocations passed Ruff lint/format, strict Pyright, rclone policy
  and validation/compilation of **699 German messages**. `extract` and `update`
  refreshed only gettext references; no translation became missing/fuzzy.
  `git diff --check` passed after removing Babel's extra PO trailing blank line.

Fresh full coverage, dependency audit, packaging and physical keyboard/NVDA/JAWS,
scaling/high-contrast/live-account acceptance are not established by this focused
change. Phase 9 remains **Implementation complete — acceptance pending**.
Usage: [Transfers](TRANSFERS.md). No commits or publishing were performed.

## Dynamic visible rclone defaults follow-up

The user's subsequent clarification on 2026-10-22 supersedes empty numeric inputs.
Every editor opening queries the selected executable's public `options/info`
metadata through the existing authenticated loopback controller on the worker.
New profiles show and save numeric/checksum values from `Default`, ignoring
current `Value` overrides. There are no cached defaults or hardcoded 4/8 fallback.
Future rclone changes affect new profiles; existing explicit values/history are
preserved. Legacy unset numeric fields are filled when editing and become explicit
on Save. Empty numeric input is invalid. Unsupported/missing/duplicate metadata
blocks the editor with an English/German error instead of guessed replacement
values. An empty upstream bandwidth timetable maps to unlimited (zero); nonempty
timetables and defaults outside supported ranges are reported as unsupported.

The selected installed rclone's `options/info` structure was verified with a
config-free loopback CLI experiment (`--config NUL`); actual defaults were 4
transfers, 8 checkers, -1 max-delete, false checksum and an empty bandwidth timetable.
This uses the documented [option metadata API](https://rclone.org/rc/#options-info),
not localized CLI help. Plaintext/encrypted mode, source identity, selected
executable validation and bounded authenticated response handling remain intact.

Initial focused parser/native checks passed **52 cases** after catalog update and
compilation. The earlier four German label failures occurred before the updated
catalog was compiled and passed on this rerun.

The dynamic-default quick command passed **1,365 fast tests in 44.66s and 168
selected tests in 451.02s**, with no skips. Ruff lint/format, strict Pyright,
rclone policy, validation/compilation of **699 German messages** and Bandit
(15 low, zero medium/high) passed. Evidence:
`target/transfer-dynamic-defaults-check-host.log`.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_defaults.py tests/test_transfers.py tests/test_transfer_safety.py tests/test_transfers_integration.py tests/test_transfers_native.py tests/test_transfer_form_native.py tests/test_config_rc_validation.py
```

This includes live public-metadata oracles for all six source/protection pairs,
the real native worker/form workflow, a worker-only metadata failure without
opening a guessed dialog, malformed/duplicate/missing metadata, changed defaults,
saved/legacy values and required EN/DE numeric labels. Existing real transfer,
cancellation, deletion-cap, backup, Crypt/WebDAV and RC trust tests also passed.
The initial sandbox uv-cache access failure was resolved by the authorized locked
host run; the CLI experiment likewise required host execution after a sandbox
loader failure. No product safeguard was weakened.

The subsequent Boolean snapshot correction makes saved false checksum comparison
explicit (`--checksum=false`), preserving it if future upstream defaults change.
Final Ruff lint/format, Pyright and Bandit passed; the affected default/argument
selection passed **97 tests in 2.85s**:

```powershell
uv run --locked pytest -q --no-cov tests/test_transfer_defaults.py tests/test_transfers.py
```

The final real metadata/profile-snapshot selection passed **6 cases in 51.82s**
with exact file-byte verification and unchanged config bytes across every source/
protection pair. It saves values from the live defaults, executes preview/copy
(including explicit checksum false) and reopens the stored profile unchanged.
Evidence: `target/transfer-dynamic-defaults-snapshot-check.log`.

```powershell
uv run --locked pytest -q --no-cov tests/test_transfers_integration.py::test_real_selected_rclone_defaults_match_public_metadata
```

Final `git diff --check` passed. Catalog fuzzy carry-over was reviewed and fixed;
English/German native labels, default origin and the new unavailable-defaults
error are delivered without raw schema/config diagnostics.

Selections overlap and do not establish coverage. Full coverage/dependency audit,
a new package, physical NVDA/JAWS, scaling/high contrast and live cloud-account
acceptance were not rerun. Phase 9 remains **Implementation complete — acceptance
pending**; Phase 10 is not started. Earlier evidence below remains historical.

## Earlier empty-field tuning defaults follow-up (superseded)

The historical empty-field behavior in this subsection was replaced by the
dynamic populated fields described above; its results do not validate that later UI.

The later user refinement on 2026-10-22 supersedes numeric presets: new profiles
leave bandwidth, file/checker concurrency and sync deletion limits unset. Their
CLI flags are omitted in preview/execution unless explicitly saved (a finite
sync limit applies during execution and is checked in review). Clearing an input
restores delegation to the selected rclone. Existing numeric profiles and history,
including previous 2/4 values, zero and minus one, are preserved without migration.
Default filters/checksum/backup were checked and already omit their options.
Fixed low-level retry counts, connection/idle timeouts, backlog and delete-after
timing were removed. Mandatory review, single high-level job attempts, observable
per-file moves and the bounded supervisor remain technical safety requirements.

Native English/German labels explain empty/default semantics and wrap long text.
Review/details display a localized default label instead of `None` or a guessed
numeric value. The SQLite JSON representation supports null without rewriting
existing records. The configuration/helper/environment trust policy is unchanged.

Actual focused command:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfers.py tests/test_transfer_safety.py tests/test_transfers_integration.py tests/test_transfers_native.py tests/test_transfer_form_native.py
```

- **1,334 fast cases passed** in 47.88s; **122 selected cases passed** in 404.46s,
  with no skips. Selections overlap and are not additive coverage evidence.
- Ruff lint/format, strict Pyright, compatibility policy and validation/compilation
  of **697 German messages** passed. Bandit: 15 low, zero medium/high findings.
- The selected cases cover typed omission/default behavior, legacy/default
  SQLite reopen/history, native EN/DE blank/reset labels, all configuration
  source/protection pairs, actual copy/move/sync, finite deletion enforcement,
  backups, cancellation, stale review, missing credentials and Crypt/WebDAV faults.
- Three additional invalid numeric cases and label wrapping were added after the
  fast suite had collected. They passed in the selected run; final Ruff/Pyright
  and catalog checks were repeated successfully. An intervening sandbox-only uv
  cache access failure was resolved by an authorized host-side locked rerun.
- `git diff --check` passed after catalog whitespace cleanup. Extraction/update
  was repeated after the final UI edit; all fuzzy carry-over was reviewed and
  corrected before validation/compilation.

Full regression/coverage, dependency audit, a fresh packaged build, physical
NVDA/JAWS, scaling/high contrast and live-provider acceptance were not rerun.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 has
not started. Earlier evidence below remains historical.

## Unlimited sync deletion limit follow-up

Per the user request on 2026-10-22, -1 now means unlimited destination deletions
and is the default for new profiles. Saved zero/positive limits remain unchanged;
mandatory dry-run, explicit review and actual finite-limit enforcement remain.
Native EN/DE labels and help, usage, portable guidance, plan and ADR are updated.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfers.py tests/test_transfer_safety.py tests/test_transfers_integration.py tests/test_transfers_native.py
git diff --check
```

The locked quick command passed **1,324 fast tests (45.85s) and 95 selected tests
(382.11s)**; the selections overlap. Ruff lint/format, strict Pyright, rclone
policy, validation/compilation of **696 German messages** and Bandit passed
(15 low, zero medium/high findings). Babel extract/update/check/compile ran;
both fuzzy carry-overs were translated and cleared. `git diff --check` passed.
Evidence: `target/sync-unlimited-check-host.log`. The initial sandbox command
failed querying Python because its uv-cache writes were denied; the authorized
host-side rerun above completed successfully.

Regressions cover rejected values below -1/above the existing positive bound,
SQLite save/reopen and exact execution arguments for -1/0/positive values,
unlimited review counts, and the real rclone sync across all six configuration
source/protection pairs. Each real unlimited case deletes both a previewed
destination-only file and one added after preview, retains source files and
verifies unchanged config bytes. Existing finite-limit/backup cases still block
review at zero and fail when actual deletions exceed a positive limit after
preview. Native EN/DE tests verify the new form default, translated label,
preserved -1/zero/positive settings, labels/focus and invalid negative input.

Full regression/coverage, dependency audit, package builds and physical keyboard,
NVDA/JAWS, scaling/high-contrast and live-account acceptance were not rerun for
this bounded fix. Historical full/package evidence below predates this follow-up;
Phase 9 remains **Implementation complete — acceptance pending**.

## Full regression and corrected development lock

`uv run --locked python scripts/check.py` ran the complete unchanged gate:
**2,254 passed, 1 skipped** in 7,225.96s, with passing static, coverage and
Bandit stages. Its final dependency audit failed on development-only
`virtualenv 21.14.7` (CVE-2026-113722), so the command exited **1**. Evidence:
`target/phase9-full-final-source.log`. It is not recorded as an all-green command.

That follow-up changed only the `virtualenv` development-tool constraint and
lock entry to **21.14.9**, the patched version reported by the audit and available
from [PyPI](https://pypi.org/project/virtualenv/21.14.9/). All application,
test and script files and runtime dependency versions were identical to the full
regression snapshot at that checkpoint. Follow-up evidence:

- `uv run --locked pip-audit --skip-editable`: **no known vulnerabilities found**.
  `target/phase9-audit-corrected.log`.
- Patched virtualenv created a working Python 3.15.0 environment with PowerShell
  activation files in a disposable path with spaces, without seed downloads.
  `target/phase9-virtualenv-smoke.log`.
- The documented locked quick command with all four transfer test files passed
  **1,318 fast cases (46.91s) and 79 selected transfer cases (348.10s)**, plus static/catalog/Bandit checks.
  `target/phase9-check-corrected-lock.log`.

The two-hour full regression was not repeated for this development-only tool
patch. Current security audit, focused regression and final packaging evidence
are separate from the original full command's exit status.

- Ruff lint and format: passed; 381 Python files formatted.
- Strict Pyright: zero errors or warnings.
- Rclone policy: two versions, twelve verified capability groups.
- Babel: 696 German messages validated and compiled; extraction drift, missing/fuzzy
  translations and placeholders checked.
- Bandit: 15 low findings, zero medium/high findings; no suppressed/skipped files.
- Dependency audit: corrected locked follow-up passed, as recorded above.

Coverage: **9,819 / 10,315 lines (95.19%) overall**; every required non-UI/domain/security module
meets the unchanged **95%** threshold. New transfer modules: domain and endpoint safety
100%; service 97.41%; process adapter 97.67%; persistence 99.01%.

The single skip is
`test_real_link_preserved_through_direct_use_and_protection_change`: Windows
error 1314 prevented creating its privileged symbolic link. That success path
remains unverified. The separate real NTFS junction/dangling-ancestor refusal
regression passed; it checks that root-to-leaf `lstat` rejects reparse points
before following their targets.

The full-run SHA-256 manifest of 306 source, test, script, dependency and catalog
files (`target/phase9-frozen-source-hashes.json`) differs only in
`pyproject.toml` and `uv.lock` for that development-tool correction. The final
manifest (`target/phase9-package-source-hashes.json`) was unchanged through the
corrected checks and packaging. Earlier interrupted iterations are not
full-gate evidence.
The historical Phase 8 SFTP cleanup failure is retained in its own report; a
passing current suite does not explain that historical native trigger or justify
weakening owned-file deletion guards.

## Actual integrations and native UI

The full suite includes eleven real transfer integration cases using the selected
external rclone 1.75.2:

- All three configuration sources and both protection modes: upload, download,
  remote-to-remote copy and actual move, exact byte readback, UUID profile
  persistence, unchanged original configuration bytes and protected remote
  references. Plaintext fails the test if keyring is touched.
- One-way sync with previewed differences, a zero-deletion default, explicit
  permitted deletions, overwrite/version backups and a destination changed after
  review that still hits the real execution deletion cap.
- Owned-process cancellation, fresh preview/retry, missing encrypted credentials
  and stale-configuration rejection.
- Crypt over writable loopback WebDAV in both modes: actual encrypted backing
  content, exact plaintext readback and real HTTP 503 failure after preview.
  Early failures can lack statistics; unavailable counters remain unknown.

The fifteen native transfer cases use actual wx controls and the serialized
application worker, including all six source/protection pairs with EN/DE pairing.
They save and reopen complete profiles, execute real previews/jobs, decline and
accept review, inspect results/history, and verify native label order, selectable
errors, unique mnemonics, Cancel as the review default, focus restoration and
right-click/Shift+F10/Menu-key/empty-space context parity. An actual start-failure
case verifies automatic failed-history refresh without requiring F5.

Fast negative tests cover malformed/oversized Unicode profiles, aliases and
wrapper lineage, protected or overlapping paths, bounded hostile/deep JSON,
unknown counters, ownership, cancel-before-launch, expired/consumed review,
SQLite limits/corruption and interrupted startup without automatic replay.
Existing configuration/protection, mount recovery and safe Exit tests remain
enabled. Stale native test fixtures were updated to the actual separate
Preferences dialog, five main pages and menu identities; their behavioral
assertions were retained.

Earlier focused development evidence (overlapping, not additive): the documented
quick command passed 1,316 fast and 70 selected cases; the final focused native
selection passed 15 cases and the last safety/control selection passed 61.
The full regression and corrected-lock follow-up above supersede these snapshots.

## Final packaged development candidate

`uv run --locked python scripts/package.py --smoke --output-dir dist/phase9-verified-2026-10-22`
passed. Evidence:
`dist/phase9-verified-2026-10-22/package-evidence.json`.

- Onedir and sealed/verified portable ZIP: **1,985 files**, no bundled rclone or WinFsp.
- **Two** language starts and **three** missing/damaged-catalog recovery starts.
- **Four plaintext and four encrypted** configuration starts, exact helper rejection
  and cross-identity checks, four cold remote-metadata probes and identity restarts.
- Both-mode packaged login-mount payload readback, hidden-window restoration,
  second-instance activation and safe Exit.
- All **four** actual packaged transfer scenarios passed.

The actual packaged GUI performs four native copy/move/sync cases across both
languages and protection modes. The driver targets only its own fixture windows,
waits for review readiness, reads the selectable review and supplies explicit
fixture consent. It checks exact file bytes, move source removal, sync deletion
and old-version backup, persisted results and normal Exit. It adds no automatic
production transfer command or simulated backend.

Package evidence references:
- Configuration/helper: `target/phase3-package-d5255208-9867-419c-aa5f-87f1ef0f9013/package-config-evidence.json`.
- Desktop: `target/phase8-package-f006fcfdec084b53beabc4de9cd8953f/desktop-package-evidence.json`.
- Transfers: `target/phase9-package-bcaf6783-7e3f-451c-9cee-663b3e98cd25/transfer-package-evidence.json`.

ZIP SHA-256: `E4D2A2EEC65EE97BA251DC18B36D28134288A408CD792B812C1140B18157BCE5`.

This fresh build supersedes the earlier Phase 9 package snapshots. External
rclone and WinFsp remain unbundled. This is a development artifact, not the first
1.0 release.

## Security, accessibility and localization

Main files: `domain/transfers.py`, `application/transfers.py`,
`application/transfer_safety.py`, `infrastructure/transfer_process.py`,
`infrastructure/transfer_store.py`, `ui/transfer_*.py` and
`ui/transfers_panel.py`. The composition root, configuration/mount workload
guards, gettext resources and package verifier connect the complete workflow.

Only an owned hidden Windows Job is cancelled. Execution uses immutable validated
configuration/executable context and the existing mode-aware helper. Plaintext
does not require a credential store or password helper. History stores bounded
safe snapshots and measured results; no unlock/backend secrets, raw provider
errors or raw report filenames are added. Sync retains its actual deletion cap,
and retries always require a fresh preview. Cancellation cannot undo completed
copies, moves, overwrites or deletions; a dry-run is not a transaction. One job at
a time and no simultaneous owned mounts are deliberate Phase 9 limits.

Native controls, persistent labels, selectable review/errors, stable focus and
deduplicated status updates are delivered in English and German. The catalog has
696 validated and compiled German messages; numeric/time formatting uses Babel.
Automated native messages do not establish physical keyboard or screen-reader
acceptance.

## Reproduction

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfers.py tests/test_transfer_safety.py tests/test_transfers_integration.py tests/test_transfers_native.py
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir dist/phase9-next
git diff --check
```

Final `git diff --check` passed. The seventeen new files also had no trailing
whitespace; the final 306-file source manifest remained unchanged.

Use a new package output each time. Tests use disposable restricted directories,
isolated config UUIDs and `btClone-test-*` credential namespaces. They do not
mutate production cloud content, clear mount caches or register login startup.

## Remaining acceptance

No physical NVDA/JAWS, keyboard-only packaged acceptance, scaling/high contrast,
live cloud-account transfer, full-volume/power-loss or clean-machine result is
inferred from automation. Required scenarios:

- Run the full profile editor, all operations, preview decline/accept, deletion
  limit rejection, details/history, cancellation and explicit retry using only
  the keyboard, in both languages and protection modes.
- With NVDA, verify every label, role, state/value, focus restoration and progress
  announcements. Repeat JAWS when available; check 200% scaling and high contrast
  on the packaged application.
- Use disposable provider-account directories for upload/download/remote-to-remote,
  network loss, changed destinations and permission/space failures. Independently
  confirm provider-specific checksum, backup, move and deletion semantics.
- Close to tray during a long job; verify safe Exit refusal until cancellation
  finishes. Interrupt the manager in a disposable environment, reopen it and
  confirm retained partial history with no automatic resumption.

Earlier unrun clean-machine/login/installer/driver and first-release acceptance
checks remain Phase 10 obligations. Phase 10 is not started by this change.
