# Verification — archive through 2026-11-04

This frozen record preserves the project notes and verification reports
available when the documentation was reorganized on 2026-11-04. Commands,
tool versions, counts, acceptance statements and artifact paths describe
their recorded scope; they are not current instructions or proof for a
later build. No historical result has been rerun or relabelled by archiving.

Use [current project status](../PHASE_STATUS.md) and
[current verification instructions](../TESTING.md) for ongoing work.

## Current project status — 2026-11-04

The user accepted Phase 10. Current work is general bug fixes and preparation
for the first beta test. Dated verification entries below retain their original
commands, outcomes and artifact scope; earlier pending-phase statements are
historical. They do not certify later source changes or a new beta build.
Use [development feedback](#development-feedback) for bounded fixes and the
[full quality gate](#full-quality-gate) plus applicable package/manual checks
for the actual beta artifact. See [current phase status](PHASE_STATUS_THROUGH_2026-11-04.md).

Verification of this documentation-only correction: `uv run --locked python
scripts/check.py --quick` passed (exit 0): 2,556 tests, Ruff lint/format,
strict mypy for 105 files, compatibility policy, 878-message catalog
validation/compilation and Bandit with no medium/high findings. Evidence:
`target/checks/49f65329d56d48dbbcf7fd96f3d094b8/`. Local Markdown file
references in the changed documents resolve; `git diff --check` passed.
No new tests were added for prose. Full release/coverage/dependency-audit,
native/package and manual screen-reader checks were not rerun.

## Active configuration location — 2026-11-04

The main title and dedicated read-only path represent the adopted configuration.
Native English tests use all six source/protection pairs with real rclone,
disposable source files and isolated credential namespaces. Plaintext fixtures
reject credential-backend access. Tests cover keyboard access, copying only the
absolute path, worker-thread folder requests, missing/locked/changed states,
clearing the active binding, adoption previews, cancelled/conflicting selection,
and clipboard/folder failures. Inspection views retain a nonpersistent preview
flag; accepted/imported views clear it. Existing discovery/import/export/recovery
tests also check preservation of the source identity and contents.

Clipboard operations and Explorer launch calls are injected in automated tests
to preserve the user's clipboard and avoid opening Explorer windows. Real native
controls, worker delivery, rclone, filesystem validation and encrypted credential
handling remain exercised. The unit adapter checks Unicode/space/metacharacter
paths, a missing config in an existing folder, relative/missing parent rejection
and sanitized shell failures. The generated English configuration-dialog image
at `target/phase3-ui-en.png` was inspected for layout without overlapping controls.

Commands (workspace-local uv cache):

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_config_location_native.py tests/test_config_native.py tests/test_configurations.py tests/test_config_discovery.py tests/test_config_copy.py tests/test_mnemonics_native.py::test_native_window_and_menu_mnemonics
git diff --check
```

The first complete local gate passed **2,556 quick tests** and **38 focused
cases** (three isolated integration cases plus 35 serial cases), Ruff lint/format,
strict mypy (105 source files), rclone policy, validation/compilation of all 878
German messages and Bandit (zero medium/high findings). Evidence:
`target/checks/6ce8ed96c13d4913854778987e3f2b91/`.
Initial sandbox attempts could not validate the external rclone prerequisite;
successful integration/native runs used local execution outside the sandbox.

After strengthening the native checks, the final repeat also verifies actual
modal error-dialog focus restoration, preservation of selected path text during
unchanged status refreshes, a real source-conflict failure before acceptance,
and location-action availability without a ready rclone selection:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_location_native.py tests/test_config_native.py tests/test_mnemonics_native.py::test_native_window_and_menu_mnemonics
```

This final command passed **2,556 quick tests in 43.72 seconds** and **15 serial
native cases in 61.74 seconds**, plus all static/catalog/security checks listed
above. Evidence: `target/checks/2c164e6a9edb4f938ec293248538b796/`.
`git diff --check` passed after normalizing generated catalog trailing whitespace.

Full coverage/dependency audit, fresh packaging, live Explorer/clipboard checks
and physical NVDA/JAWS, German expansion and scaling/high-contrast acceptance
were not rerun. Phase 10 remains **Implementation complete — acceptance pending**.

## Behavior-focused text assertions — 2026-11-03

Reviewed text comparisons across the test suite and removed wording-only
constraints in eight files. Dependency/transfer tests no longer ban obsolete
phrases or the word UUID; real identifier suppression and placeholder checks
remain. Recovery details still include the matching issue and action guidance
without duplicating English/German fragments. Transfer review no longer has a
fixed line count, and overview output no longer has an arbitrary blank-line rule.

Native remote menus retain independent expected action IDs, enablement,
accelerator hints, dispatch and main/context parity instead of copied captions.
Picker/assistant titles and labels remain nonempty. Preview cancellation still
requires a distinct nonempty status, one cancellation request, an open modal
until completion, disabled repeated cancellation and selectable observed counts.

Retained text assertions protect concrete behavior: error selection and
propagation, preview versus completed work/deletions, settings/metric values,
secret suppression, accessible control labeling, mnemonic uniqueness, editable
localized key names, catalog consistency, placeholders, plurals and fallback.
Application text and runtime code were not modified.

Verification command:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_remote_menu_native.py::test_remote_menu_actions_and_context_parity tests/test_remote_assistant.py::test_connection_type_picker_selection_and_focus tests/test_remote_assistant.py::test_assistant_navigation_review_and_validation tests/test_remote_assistant.py::test_native_advanced_checkbox_visibility_and_retained_input tests/test_ui_layout.py::test_overview_setup_guidance_only_for_missing_dependencies tests/test_transfer_form_native.py::test_native_transfer_local_picker_result_and_focus tests/test_transfer_preview_native.py::test_preview_dialog_cancellation_waits_and_observed_counts_remain_selectable tests/test_mnemonics_native.py::test_native_window_and_menu_mnemonics
git diff --check
```

The complete command passed with locked Python 3.15.2: **2,551 quick tests in
44.95 seconds** and **17 serial native cases in 5.86 seconds**. Ruff lint/format,
strict mypy (104 source files), rclone policy, validation/compilation of all 869
German messages and Bandit (zero medium/high findings) passed. `git diff --check`
also passed. Evidence: `target/checks/5259b30b1ddf48b6860a5bd24569d2af/`.
Full release coverage/dependency audit, packaged workflows and physical NVDA/JAWS
acceptance were not rerun. Phase 10 remains
**Implementation complete — acceptance pending**.

## Independent compiled plural expectations — 2026-11-03

`tests/test_translation_catalogs.py` checks compiled `ngettext` results against
hand-written count/form cases for Japanese, Polish, Canadian French and Arabic.
The cases cover every gettext form, zero/one/two, Polish teen exceptions and
Arabic modulo-100 boundaries. Expected indices come from neither the loaded MO
rule nor a dynamically evaluated Babel rule. Indices follow the fixture catalogs'
gettext ordering; Arabic indices 4 and 5 must not be confused with CLDR category
names. Catalog discovery, context lookup and malformed-catalog coverage remain.

The focused catalog/localization selection passed **59 tests**. A disposable
fault injection replaced only the Arabic MO runtime selector with a constant-zero
rule: the old assertion passed, while the corrected assertion fails for count 1
(expected form 1, actual form 0). No tracked source or catalog was mutated for
this experiment. Runtime translations, security and accessibility are unchanged.

Verification commands (with a fresh workspace-local pytest temporary directory):

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
$pluralTemp = Join-Path (Get-Location) ('target/plural-focused-' + [guid]::NewGuid().ToString('N'))
uv run --locked pytest -q --no-cov --tb=short --basetemp $pluralTemp tests/test_translation_catalogs.py tests/test_localization.py
uv run --locked python scripts/check.py --quick
git diff --check
```

The quick gate passed **2,551 tests in 45.33 seconds**, Ruff lint/format,
strict mypy (104 source files), rclone policy, validation/compilation of the
869-message German catalog and Bandit (zero medium/high findings). Evidence:
`target/checks/0c78a34a26014e27a98b121445c10cd4/`.
The initial sandbox attempt stopped after 155 passing tests because an unchanged
Bisync fixture could not create a hardlink (Windows access denied). The complete
local rerun outside the sandbox passed without changing that fixture.

Full release coverage/dependency audit, native/package and physical screen-reader
checks are outside this focused test correction. Phase 10 remains
**Implementation complete — acceptance pending**.

## Behavior-focused mount guidance tests — 2026-11-03

`tests/test_mount_guidance.py` no longer enforces arbitrary text lengths or
duplicates the full live-conflict recovery paragraph. Nonempty output,
unresolved-placeholder checks and German translation checks remain. The conflict
regression changes only process presence while retaining the same fault state;
live and stopped mounts must receive distinct recovery guidance without fixing
the wording. Technical catalog, plural, fallback and locale-formatting coverage
remains unchanged. No production text, security or accessibility changes.

Verification command:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick
git diff --check
```

Executed with locked Python 3.15.2: **2,551 tests passed in 46.11 seconds**.
Ruff lint/format, strict mypy (104 source files), rclone policy, validation/
compilation of 869 German messages and Bandit (zero medium/high findings) passed.
Evidence: `target/checks/63cb737dc634429f8346be487e9f7616/`.
The initial sandbox attempt stopped after 155 passing tests because an unchanged
Bisync fixture could not create a hardlink (Windows access denied). The complete
local rerun outside the sandbox passed without changing that test or its checks.
Full release coverage/dependency audit, native/package and physical screen-reader
checks were not rerun. Phase 10 remains
**Implementation complete — acceptance pending**.

## Developer-owned wording — 2026-11-03

Remove the two English/German catalog-wide terminology tests, including their
word bans and fixed translation assertions. Wording and terminology are developer
decisions. Pure text changes do not require dedicated tests; text assertions
should protect concrete functionality, security or accessibility rather than
duplicate prose. This supersedes earlier references to required terminology
checks. Technical catalog validation, compiled/source consistency, placeholders,
plural rules, fallback and locale-formatting coverage remain in place.

Verification command:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick
git diff --check
```

Executed with locked Python 3.15.2: **2,551 tests passed in 44.57 seconds**.
Ruff lint/format, strict mypy (104 source files), rclone policy, validation/
compilation of 869 German messages and Bandit (zero medium/high findings) passed.
Evidence: `target/checks/d3ff59d8627e41ac8d410d86df25cb30/`.
The initial sandboxed run stopped after 155 passing tests because the unchanged
Bisync hardlink fixture received Windows access denied. The complete rerun used
the normal local Windows environment outside the sandbox; no assertions were
weakened. No production text, security or accessibility behavior changes; full
release, native/package and physical screen-reader acceptance were not rerun.

## Focused type-checker regressions — 2026-11-03

Remove three subprocess cases for upstream mypy's standard missing-annotation,
invalid-return and Any-return diagnostics. The two remaining real subprocess
tests verify the project's Python/Windows target and local Windows stub
acceptance/rejection from another working directory. Strict production mypy
configuration and the quick/full gate failure-propagation tests are unchanged.
The earlier migration report below retains its historical five-case scope.
No production, security, accessibility or runtime localization behavior changes.

Verification command:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_typechecking_integration.py
git diff --check
```

Executed with locked Python 3.15.2: **2,553 quick tests passed in 46.69 seconds**
and **both remaining checker integration tests passed in 1.57 seconds**. Ruff
lint/format, strict mypy (104 source files), rclone policy, catalog validation/
compilation and Bandit (zero medium/high findings) passed. Evidence:
`target/checks/34c23d3410cc4b0c91c43c62709397e7/`.
The initial sandboxed attempt stopped at an unchanged hardlink test with Windows
access denied (155 tests passed before that failure); the complete rerun above
used the normal local Windows environment outside the sandbox. No assertions or
security checks were weakened. Full release coverage/dependency audit, native UI,
packaging and physical screen-reader acceptance were not rerun. Phase 10 remains
**Implementation complete — acceptance pending**.

## Representative native UI matrices — 2026-11-03

Source-independent UI mechanics now use `native_mount_helpers.UI_CASES`:
default-discovered plaintext and explicitly selected encrypted configurations.
The two transfer-save workflows, Activity logging failure delivery, stopped-mount
editing, live-mount transfer consent and slow background polling retain every
assertion. Polling still covers both completion and cancellation. These six
functions collect 14 cases instead of 42; the native inventory is 513 instead
of 541. This changes repetition, not UI behavior or assertion deadlines.

The full six-pair `MOUNT_CASES` remains in native mount and transfer baseline
workflows. Configuration-change, credential, recovery, restart and other
source/protection-specific matrices remain unchanged. Real non-native
`test_real_transfer_matrix` covers profile persistence, alias upload/download,
preview/confirmed execution and unchanged configuration bytes in every pair;
linked-path and configuration-update integration matrices also remain intact.
No source/protection pair is removed from the suite. German and other catalog
checks, native keyboard/focus assertions and the credential policy are unchanged.
Earlier intermittent native-suite failures remain unresolved; reducing repetition
does not explain their triggers.

Executed with locked Python 3.15.2/wxPython 4.3.2:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked pytest --collect-only -q -m native
uv run --locked python scripts/check.py --quick --tests `
  tests/test_background_polling_native.py tests/test_operation_activity_native.py `
  tests/test_mount_edit_native.py tests/test_transfer_mounts_native.py `
  tests/test_transfer_save_native.py tests/test_mount_native.py `
  tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history `
  tests/test_transfers_integration.py::test_real_transfer_matrix `
  tests/test_transfer_links_integration.py::test_junctions_block_save_existing_preview_and_late_execution
uv run --locked python scripts/test_runner.py --keep-going `
  --report-dir target/native-ui-matrix-validation --tests `
  tests/test_background_polling_native.py tests/test_operation_activity_native.py `
  tests/test_mount_edit_native.py tests/test_transfer_mounts_native.py `
  tests/test_transfer_save_native.py tests/test_mount_native.py `
  tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history
uv run --locked bandit -r src -ll
git diff --check
```

Collection confirmed **513 native / 3,768 total cases**. Ruff lint/format,
strict mypy (104 source files), rclone policy, validation/compilation of 869 German
messages and **2,553 quick tests in 53.50 seconds** passed. The two unchanged
non-native integration matrices passed **12 cases in 183.77 seconds**, covering
all six pairs. Bandit passed separately with zero medium/high findings.

The initial sandboxed attempt stopped at an unchanged hardlink test because
Windows denied link creation; the real Windows runs above used the normal local
desktop outside the sandbox. The first combined focused run stopped after one
native pass and one focus failure in
`test_slow_mount_checks_allow_transfer_completion_and_cancel[False-explicit_path-encrypted-en]`:
wx reported no focused control after completion. The assertions and deadlines
were unchanged. The subsequent complete serial selection passed **27 cases
(26 native plus the matrix-policy check) in 708.96 seconds**, without skips.
The focus failure's trigger remains unknown; this is not a production fix or an
uninterrupted pass of the first combined command.
Evidence: `target/checks/0a4388a941cd48c48193aab4c21269ee/` and
`target/native-ui-matrix-validation/`. Full release coverage, dependency audit,
packaging and physical NVDA/JAWS acceptance were not rerun; Phase 10 remains
**Implementation complete — acceptance pending**.

## Automatic catalog test discovery — 2026-11-03

`scripts/translations.py` discovers every
`src/btclone/resources/locale/*/LC_MESSAGES/btclone.po`. `check`, `update` and
`compile` process all discovered catalogs. Validation uses each locale's Babel
plural rule instead of assuming two German forms, rejects missing/fuzzy messages
and broken placeholders, and checks extraction drift. Compilation validates all
catalogs before writing MO files. An empty catalog inventory is an error.

Non-native localization, branding, dependency/mount guidance, shortcut roundtrip,
Bisync, transfer text and number-formatting tests use the same catalog inventory
plus English source text. A new catalog automatically joins these matrices when
pytest next collects tests. `tests/catalog_helpers.py` loads MO files strictly,
independently of the UI language selector, so missing resources cannot silently
pass through English fallback. Every compiled singular/context message and every
plural form is compared with the PO source. Locale-specific numeric expectations
retain the fixed rounding cases and use Babel for grouping/decimal separators.

Disposable Japanese, Polish, Canadian French and Arabic catalogs exercise one,
three, two and six plural forms, automatic update/check/compile, context lookup,
and failures for missing/untranslated/fuzzy messages, placeholders and plural
headers/rules. Native and packaged workflows remain English-only; existing
German terminology, runtime fallback and language-preference persistence checks
remain targeted checks. Runtime language selection, shipping/package resources,
security policy and native accessibility behavior are unchanged.

Run the bounded verification with:

```powershell
uv run --locked python scripts/check.py --quick
git diff --check
```

Executed in locked Python 3.15.2/wxPython 4.3.2: **2,553 tests passed in
45.51 seconds**. Ruff lint/format, strict mypy (104 source files), rclone policy,
validation/compilation of the current 869-message German catalog and Bandit
(zero medium/high findings) passed. The disposable multi-locale regression file
also passed all **42 cases** in a focused run. Quick evidence:
`target/checks/61ec1ac63e854581bcc72743e9c15c22/`.

Full release coverage/dependency audit, package builds, native workflows and
physical NVDA/JAWS acceptance are not established by this focused test change.
Phase 10 remains **Implementation complete — acceptance pending**.

## English-only native tests — 2026-11-03

Native UI tests and packaged workflow probes now use English only, as requested
by the user. This supersedes older automated EN/DE selections and the language
assignment table in the historical reports below. The native collection shrinks
from **889 to 541 cases**. All six source/protection pairs remain; scenarios
previously coupled to German (including mask-like edited passwords and packaged
Sync transfers) now run in English. CLI startup tests explicitly select English
instead of inheriting the Windows display language.
The Crypt consent regression explicitly covers both protection modes rather
than coupling the encrypted case to German.

German POT/PO/MO validation, translation/fallback, terminology, placeholders,
plurals and locale-formatting tests remain. German-language native startup
variants are removed; damaged-catalog unit tests remain in
`tests/test_localization.py`. The packaged damaged/missing German-resource probe
also remains a catalog test: it verifies recovery to English. Preferences tests
may still save German as a preference value without restarting the English UI.
No production code, runtime translations or credential policy changes.

Executed with locked Python 3.15.2/wxPython 4.3.2:

```powershell
uv run --locked pytest --collect-only -q -m native
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q -m native --no-cov --basetemp target/native-english-validation --junitxml target/native-english-validation.xml --tb=short -x
uv run --locked pytest -q --no-cov --basetemp target/native-english-entrypoint-fix --tb=short -x tests/test_entrypoint.py::test_corrupt_state_startup_reports_error_and_preserves_bytes tests/test_crypt_consent_native.py
uv run --locked pytest -q --no-cov --basetemp target/native-english-remaining --junitxml target/native-english-remaining.xml --tb=short -x '@target/native-english-remaining.txt'
uv run --locked pytest -q --no-cov --basetemp target/native-english-hotkey-diagnostic --junitxml target/native-english-hotkey-diagnostic.xml --tb=short -x 'tests/test_hotkeys_native.py::test_record_shortcut_and_cancel_recording[en]'
uv run --locked pytest -q --no-cov --basetemp target/native-english-remaining-2 --junitxml target/native-english-remaining-2.xml --tb=short '@target/native-english-remaining-2.txt'
uv run --locked pytest -q --no-cov --basetemp target/native-english-failed-diagnostic --junitxml target/native-english-failed-diagnostic.xml --tb=short '@target/native-english-failed.txt'
git diff --check
```

The quick gate passed **2,513 tests in 43.72 seconds**, including the unchanged
translation and locale-formatting tests. Ruff lint/format, strict mypy (104 source
files), rclone policy, validation/compilation of 869 German messages and Bandit
(zero medium/high findings) passed. Quick evidence:
`target/checks/c09763d476f245d0907c317c38d5d60a/`.
The native collection comparison retains every non-language case except the
four removed German catalog-startup variants. The first native run passed 62
cases, then stopped because the damaged-settings startup test still inherited
German system language before the CLI override could take effect. That test now
controls the system-locale query in its disposable child and requires English
error text. No production startup behavior changed. The corrective selection
passed **7 tests in 27.23 seconds**, including both Crypt protection variants.
Of the final 541 native cases, 64 are covered by these passing selections (old
Crypt parameter IDs are excluded); the 477 remaining IDs are selected directly
from the fresh collection and retained in `target/native-english-remaining.txt`.
The first continuation passed 9 cases, then the unchanged key-recording test
`test_record_shortcut_and_cancel_recording[en]` failed: the field retained
`Ctrl+Shift+Alt+C` instead of `Ctrl+Shift+J`. The same node passed in isolation
in **0.88 seconds**. The trigger is unproven; the key/focus assertions remain
unchanged and no production fix is claimed. This is not an uninterrupted green
native suite. After these passing selections, 467 current native IDs remain in
`target/native-english-remaining-2.txt`. That continuation completed with
**464 passed / 3 failed in 3,761.86 seconds**, without skips:

- `test_native_mount_profile_worker_and_exit[managed_private-plaintext-en]`:
  focus was absent after stopping the mount; the native window chain was hidden
  while wx still reported it shown.
- `test_real_preview_reconciles_renewal_and_requires_review_for_changed_paths[token-rclone_default-encrypted-en]`:
  worker result delivery timed out during profile setup, before the preview.
- `test_native_transfer_save_failure_correction_and_cancel[managed_private-encrypted-en]`:
  the final edit/cancel workflow timed out waiting for its modal return.

All three passed in the focused diagnostic selection in **84.45 seconds**,
without changing test assertions, deadlines or production code. Evidence:
`target/native-english-remaining-2.xml` and
`target/native-english-failed-diagnostic.xml`. Together with the earlier passing
selections, every one of the final **541 native cases** has a passing result;
no current native case was left unrun. These separate passes do not establish an
uninterrupted green native suite or explain the four intermittent failures
(including key recording). Their triggers remain unresolved; no automatic
retry, relaxed assertion or production fix was added. `git diff --check` passed.

Full release coverage, dependency audit, fresh packaging and physical NVDA/JAWS
acceptance remain separate. Phase 10 remains
**Implementation complete — acceptance pending**.

## Bisync profile context action — 2026-11-03

The profile context menu shows Initialize / resync Bisync only for Bisync
profiles, immediately after Review and start. Existing action availability,
history/empty-space menus, keyboard/mouse parity and focus remain covered.
The native regression now exercises all four transfer kinds, both languages and
five availability states. The original implementation failed the first Copy
case because it included the disabled Bisync action.

Executed with locked Python 3.15.2/wxPython 4.3.2:

```powershell
uv run --locked pytest -q --no-cov --basetemp target/bisync-context-before --tb=short -x tests/test_transfers_native.py::test_native_transfer_context_parity_and_empty_space
uv run --locked python scripts/check.py --quick --tests tests/test_transfers_native.py::test_native_transfer_context_parity_and_empty_space
git diff --check
```

The first command failed before the fix as expected. After the fix the quick
gate passed **2,513 quick tests** and **40 native EN/DE context-menu cases**.
Ruff lint/format, strict mypy (104 files), policy checks, validation/compilation
of 869 German messages and Bandit (zero medium/high findings) passed.
Evidence: `target/checks/e67b6a9d56cb4b7088dc65a4098ad386/`.
No runtime messages or security/credential policies changed. Full release
coverage, dependency audit, packaging and physical NVDA/JAWS checks were not
rerun. Phase 10 remains **Implementation complete — acceptance pending**.

## Preferences native driver lifecycle — 2026-11-03

The new retained report
`target/checks/fda9fb506a1d4420b8848855b6f377c2/full/serial.xml`
contains the reported `immediate-en` timeout after 34 preceding tests. The same
generic timeout occurred during the investigation in `delayed-de` (37 preceding
tests passed). Neither old error retained the wait that timed out, so its exact
trigger cannot be established from those reports. Subsequent repeated native
and coverage-backed prefix runs passed; passing repeats alone do not diagnose
or resolve a sporadic timeout.

Two deterministic EN/DE regressions expose defects in the shared modal driver:
its 20 ms timer could consume test steps while opening was still dispatching
messages and the dialog was hidden; a failed wait also left its generator
suspended inside a keyboard-modifier scope until garbage collection. All four
regressions failed before the lifecycle correction. The corrected driver starts
steps only when the dialog is modal and visible, and closes the generator and
stops its timer on every exit. The total ten-second deadline and the existing
exact keyboard/focus assertions are unchanged; no input is retried or focus
reassigned by the driver.

Timeouts now retain the waiting callable's source location, pending/busy state,
page/appearance indices and native focus metadata through the existing
`focus_state` helper. Regression coverage verifies modifier restoration with a
retained generator and excludes a private input canary from the full diagnostic.
These are test-only changes; no product accessibility, security or runtime
localization changes are needed.

Executed with locked Python 3.15.2/wxPython 4.3.2:

```powershell
uv run --locked pytest -q --no-cov --basetemp target/preferences-driver-before --tb=short tests/test_preferences_driver_native.py
uv run --locked pytest -q --no-cov --basetemp target/preferences-driver-fixed --tb=short -x tests/test_preferences_driver_native.py tests/test_appearance_native.py tests/test_preferences_native.py tests/test_hotkeys_native.py tests/test_native_keyboard.py
uv run --locked python scripts/check.py --quick --tests tests/test_preferences_driver_native.py tests/test_appearance_native.py tests/test_preferences_native.py tests/test_hotkeys_native.py tests/test_native_keyboard.py tests/test_native_focus_diagnostics.py
$env:COVERAGE_FILE = (Join-Path $PWD 'target/preferences-driver-fixed.coverage')
uv run --locked pytest -q --cov --cov-report= --basetemp target/preferences-driver-fixed-coverage --tb=short -x tests/test_activation_boundaries.py tests/test_activation_client.py tests/test_activity.py tests/test_appearance_native.py tests/test_preferences_driver_native.py
Remove-Item Env:COVERAGE_FILE
git diff --check
```

The first command demonstrates the four lifecycle regression failures before
correction. The second passed **55 native tests in 37.95 seconds**. Native tests
ran on the normal interactive desktop: sandbox mutex/tray/registry denials are
environmental failures and are not included as passed evidence. All state and
registration names are disposable; no production configuration or cloud data
was used.

The final quick gate passed **2,513 quick tests in 44.77 seconds** and
**57 selected native tests in 39.04 seconds**, without failures or skips. Ruff
lint/format, strict mypy (104 source files), policy validation, validation and
compilation of 869 German messages and Bandit (zero medium/high findings)
passed. Evidence: `target/checks/23026fecb4074f47977412a627c9f3fc/`.
The original serial prefix, all appearance cases and the four new driver
regressions also passed with coverage: **50 tests in 23.74 seconds**. Its
isolated coverage file preserves full-gate evidence. `git diff --check` passed.

Full release coverage/thresholds, dependency audit, packaging and physical
NVDA/JAWS acceptance were not rerun. Phase 10 remains
**Implementation complete — acceptance pending**.

## Appearance keyboard test synchronization — 2026-11-03

The retained failing full-run report
`target/checks/f9e02c0bd36143d982a431b6712a60f2/full/serial.xml` identifies
the German failure precisely: after posting Tab, focus was still on the notebook
when the test expected a native RadioButton. An isolated baseline run passed all
ten appearance cases, so it did not reproduce the intermittent failure.

The test used an unconditional yield after posting each key. The modal driver's
next ten-millisecond tick did not establish that native input had completed.
The corrected test waits for notebook focus before posting Tab, then observes
the focus transition and arrow-key selection within the unchanged ten-second
driver deadline. It never retries focus or reissues input. Existing exact
RadioButton, descendant, translated-label, selection, worker-save, cancellation
and reopen checks remain. An additional EN/DE variant delays each owned-window
key post by 75 milliseconds; these two cases fail at the original RadioButton
assertion before the synchronization fix. Test timers are stopped on teardown.
The precise Windows scheduling trigger in the reported full run remains unknown.

Executed locally with the locked Python 3.15.2/wxPython 4.3.2 environment:

```powershell
uv run --locked pytest -q --no-cov --basetemp target/appearance-delay-before-native --tb=short tests/test_appearance_native.py -k delayed
$env:COVERAGE_FILE = (Join-Path $PWD 'target/appearance-fixed.coverage')
uv run --locked pytest -q --cov --cov-report= --basetemp target/appearance-fixed-temp --tb=short -x tests/test_activation_boundaries.py tests/test_activation_client.py tests/test_activity.py tests/test_appearance_native.py
Remove-Item Env:COVERAGE_FILE
uv run --locked python scripts/check.py --quick --tests tests/test_appearance_native.py tests/test_preferences_native.py tests/test_hotkeys_native.py tests/test_native_keyboard.py
git diff --check
```

The first command demonstrates both delayed-input failures before the fix.
After correction, the coverage-backed prefix from the original serial test order
and all appearance cases passed: **46 tests in 22.91 seconds**. Its isolated
coverage path preserves full-gate evidence. Sandbox restrictions on Windows
mutexes, tray and test-only login-registration cleanup required native verification
on the normal interactive desktop; sandbox permission failures are not product
regressions. No production state, configuration or cloud data was used.

The final quick gate passed **2,513 quick tests in 43.19 seconds** and
**51 selected native tests in 38.82 seconds**, without failures or skips.
Ruff lint/format, strict mypy (104 source files), policy validation,
validation/compilation of 869 German messages and Bandit (zero medium/high
findings) passed. Evidence: `target/checks/e00991635ea74f3982919921a891cc1b/`.
`git diff --check` passed.

This correction changes tests and documentation only, with no runtime
accessibility, security or localization changes. Full release coverage,
dependency audit, fresh packaging and physical NVDA/JAWS acceptance were not
rerun. Phase 10 remains **Implementation complete — acceptance pending**.

## Localized shortcut test correction — 2026-11-03

The reported `Appearance.SYSTEM == 'CTRL+SHIFT+ALT+PAGEDOWN'` failure was
reproduced in both English and German (two failures in 1.59 seconds). It was
a stale test assertion: adding appearance made `PreferencesDialog.values()[-1]`
refer to the design setting. Production save already unpacks all six fields
correctly. Both shortcut draft assertions now unpack the complete tuple and
check the canonical shortcut and default appearance separately. Registration,
SQLite persistence, reopen, default/cancel and focus assertions remain intact.

Executed locally:

```powershell
uv run --locked pytest -q --no-cov tests/test_hotkeys_native.py::test_localized_input_apply_registration_and_reopen --tb=short
uv run --locked python scripts/check.py --quick --tests tests/test_hotkeys_native.py tests/test_preferences_native.py
git diff --check
```

The first command reproduced the original defect before correction. After the
fix, the combined quick gate passed **2,513 quick tests** (42.86 seconds) and
**36 EN/DE native tests** (25.98 seconds), with no failures or skips. Ruff
lint/format, strict mypy (104 files), policy checks, catalog validation/compilation
(869 German messages) and Bandit passed. No production behavior, credential
policy, native accessibility rules or runtime translations changed.

Native tests still require a quiet interactive desktop; serial execution does
not isolate physical input or application switching. Use the existing quick
command without native selections during concurrent PC use; see
[test performance](../TEST_PERFORMANCE.md#running-the-checks). Do not classify an
assertion failure as desktop interference without diagnosis. Full coverage,
dependency audit, fresh packaging and physical NVDA/JAWS acceptance were not
rerun. Phase 10 remains **Implementation complete — acceptance pending**.

## mypy migration — 2026-11-03

Current type checking uses locked mypy 2.4.1, replacing Pyright and its Node.js
wheel. `[tool.mypy]` retains the same three source directories, strict checking,
Python 3.15, Windows and the local pywin32 stubs. Stub resolution is relative
to the configuration file, including when a checker subprocess runs elsewhere.
No missing-import ignores, error-code exclusions or per-module relaxations are
introduced. Earlier Pyright/Node.js entries below are historical evidence.

The initial real check reported 29 diagnostics in 15 files. Targeted fixes use
separate variable names for different types, remove redundant list casts, annotate
variable-length arguments and SQLite count results, make decorator receivers
positional-only, import Setup from its owner, type the explicit lazy keyring
factory and explicitly return float retry delays. The strict fresh check passes
all **104 source files**.

Real subprocess tests accept Python 3.15 generics and local Windows stub calls,
and reject missing annotations, invalid/Any returns and invalid native arguments.
They use the actual project configuration from a different working directory.
Quality-gate regressions verify that a mypy error stops both quick and full
commands before tests. Production configuration and credential safety, native
controls and runtime EN/DE messages remain unchanged.

Executed locally on CPython 3.15.2 / Windows x64:

```powershell
uv lock
uv sync --locked
uv run --locked mypy --no-incremental
uv run --locked python -m pytest tests/test_check_script.py tests/test_typechecking_integration.py -q
uv run --locked python scripts/check.py --quick --tests tests/test_typechecking_integration.py tests/test_config_credentials.py tests/test_configurations.py tests/test_remotes.py tests/test_config_recovery.py::test_conflicting_external_writer_never_overwritten tests/test_config_recovery.py::test_cancellation_and_failed_store_preserve_plaintext tests/test_entrypoint.py::test_real_entrypoint_without_rclone_and_without_keyring
uv lock --check
uv run --locked pip-audit --skip-editable
git diff --check
```

The initial focused checker/gate test run passed **22 cases**. The final combined
quick gate passed **2,513 quick tests** in 42.94 seconds and **25 selected tests**
with zero failures or skips: ten parallel real configuration/remote cases in
53.15 seconds, then 15 serial checker/credential/recovery/native cases in
45.51 seconds. The six source/protection pairs, real keyring persistence,
wrong/missing credentials, safe external-writer handling and EN/DE plaintext
startup without importing keyring are covered by that selection.

Ruff lint/format, mypy, policy checks, validation/compilation of **869 German
messages**, and Bandit with no medium/high findings passed. Lock consistency
passed; the dependency audit found no known vulnerabilities (editable btClone
was skipped). Only the intended checker packages changed: Pyright and the Node.js
wheel were removed, mypy and its four dependencies added; existing dependency
versions were preserved. Evidence:
`target/checks/1c9bc401782a4312af9a7c5c1ba1bc46/`.

The full release/coverage gate, fresh packaged build, live-provider and physical
NVDA/JAWS/high-contrast/scaling acceptance were not rerun for this bounded tooling
migration. Phase 10 release acceptance remains pending.

## Pyright Node.js provisioning — 2026-11-03

The `pyright[nodejs]` development extra installs a locked Node.js wheel through
uv, avoiding nodeenv's runtime version selection and its integer-parser failure
on alpha suffixes. Existing package versions, including Pyright 1.1.414, remain
unchanged; only `nodejs-wheel-binaries==24.19.0` is added. Node.js remains a
development-tool dependency.

Executed locally on CPython 3.15.2 / Windows x64:

```powershell
uv lock
uv sync --locked
$env:PYRIGHT_PYTHON_GLOBAL_NODE = 'off'
$env:PYRIGHT_PYTHON_DEBUG = '1'
uv run --locked pyright
Remove-Item Env:PYRIGHT_PYTHON_DEBUG
uv lock --check
uv run --locked python scripts/check.py --quick
Remove-Item Env:PYRIGHT_PYTHON_GLOBAL_NODE
uv run --locked pip-audit --skip-editable
```

With the global Node.js strategy disabled, Pyright logged `Using nodejs_wheel
package for resolving binaries` and completed with zero errors/warnings. The
quick gate also ran with global Node.js disabled and passed **2,511 tests** in
43.62 seconds, Ruff lint/format, strict Pyright, rclone policy checks,
validation/compilation of **869 German messages**, and Bandit with no medium/high
findings. Lock consistency passed; pip-audit found no known vulnerabilities
(the editable btClone project was skipped). Evidence:
`target/checks/96426183351a46f698b810dffe319c58/`.

This bounded tooling change adds no application messages or accessibility,
configuration or credential behavior. Full release/coverage checks, native/manual
NVDA/JAWS acceptance and fresh packaging were not rerun. Phase 10 release
acceptance remains pending.

## Slow serial test acceleration — 2026-11-03

The existing quality command now uses six bounded workers, a larger reviewed
function list (including isolated directory mounts), small dispatch batches and
historical slow-first ordering. Native desktop/focus, OAuth, login and automatic
drive-letter matrices retain serial execution. Test failures stop the current
test group immediately by default; `--keep-going` enables diagnostic continuation.
Successful evidence still requires a fresh complete collection, exactly one
completion per selected ID and fresh combined worker/subprocess coverage.
No tests, source/protection/language matrices, coverage thresholds or production
safety checks are removed. See [policy and commands](../TEST_PERFORMANCE.md).

The paired 18-case measurement passed in both modes: **606.711 seconds serially
versus 177.396 seconds with six workers**, including test-process startup and
teardown. That is **70.76% less time / 3.42 times faster** for this selection.
The 83 measured coverage file records are identical. Fresh final collection has
**4,061 cases**, retaining every one of the 3,958 IDs from the previous complete
gate; the reviewed parallel group grows from **111 to 367** on the current
collection. Timing hints never reuse test results or coverage.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
uv run --locked python scripts/check.py --quick
uv lock --check
# Prepare an explicit selection of every reviewed function and affected serial checks:
uv run --locked python -c "from pathlib import Path; from scripts.pytest_gate import PARALLEL_TESTS; nodes = [p + '::' + n for p, names in PARALLEL_TESTS.items() for n in names]; nodes += ['tests/test_test_runner_integration.py', 'tests/test_transfer_latest_native.py', 'tests/test_remote_dialog_focus_native.py', 'tests/test_history_helpers.py']; Path('target/test-speed-reviewed-selection.txt').write_text('\n'.join(nodes) + '\n', encoding='utf-8')"
uv run --locked python scripts/test_runner.py --coverage --report-dir target/test-speed-reviewed-01 --tests '@target/test-speed-reviewed-selection.txt'
git diff --check
```

Use new report directories on repeats. The quick gate passed **2,511 tests**,
Ruff lint/format, strict Pyright (zero errors/warnings), rclone policy validation,
validation/compilation of **869 German messages**, and Bandit with no medium/high
findings. Lock consistency passed. The quick test step took 56.78 seconds while
the separate coverage investigation was running; it is not a paired performance
measurement. Quick evidence: `target/checks/8e30985f76b74ab68e82c26d3abaedb8/`.
The real fail-fast/diagnostic-continuation regression additionally passed both
cases independently. Collection and paired-run details are retained in
`target/test-speed-inventory-comparison-02.json` and
`target/test-speed-comparison-01.json`.

The complete reviewed selection passed **423 cases with zero failures, errors
or skips**: **367 real integration cases** on six workers in **1,417.181 seconds**,
then **56 serial cases** in **43.715 seconds** (test-process wall times). The
serial group includes **42 native EN/DE cases**, seven runner integration cases
and seven history/fixture regressions. Every selected ID completed exactly once;
combined fresh worker/subprocess/serial coverage JSON and XML were produced.
The invocation's recorded steps total **1,465.364 seconds (24:25)**, including
collection and reports. Its first minute overlapped the separate quick gate,
so this is validation evidence rather than a paired speed comparison.
Evidence: `target/test-speed-reviewed-01/` (plan, argument files, completion
counts, JUnit XML, timings and coverage). `git diff --check` passed.

The full release gate with total coverage thresholds and dependency audit,
fresh packaging, physical NVDA/JAWS and live-provider acceptance were not rerun
for this bounded test-tooling change. Source/protection and EN/DE workflows,
production credentials, native controls and user messages remain unchanged.
Phase 10 release acceptance remains pending.

## Native appearance

Native EN/DE tests cover the labelled Design RadioBox, Tab entry and arrow-key
selection, all three saved choices, pending-save disablement, Apply/OK, Cancel,
reopening and failed-save retry on the serialized worker. Separate real source
processes apply each saved mode before any windows, check wx's successful native
API result and the actual dark/light system appearance for fixed modes, and
verify plaintext startup without importing keyring. These processes use isolated
state and never change the global Windows appearance setting. Migration cases
cover v1–v5 preservation, original backups, backup/schema failure rollback,
invalid input and revision conflicts.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_appearance_native.py tests/test_preferences_native.py tests/test_size_unit_native.py tests/test_mnemonics_native.py tests/test_entrypoint.py tests/test_native.py tests/test_settings.py tests/test_desktop_native.py
git diff --check
```

Final evidence: `target/checks/ad10be4212594e119d95e08a30675812/`. The final-tree
quick gate passed **2,488 fast tests** and all **77 selected native/real cases**,
including ten new EN/DE appearance/startup cases. Ruff lint/format, strict Pyright,
rclone policy checks, validation/compilation of **869 German messages** and
Bandit with zero medium/high findings passed. Fast tests took 42.41 seconds and
the selected stage 67.06 seconds. `git diff --check` passed after normalizing
catalog final newlines. The new group's mnemonics are checked together with its
choices and OK/Cancel/Apply, avoiding an English Appearance/Apply collision.

The first focused run passed 36
cases but two new keyboard tests timed out: wxMSW focuses a RadioButton child
rather than the RadioBox itself. The harness now verifies that native child and
posts arrow input to the group's wx event handler. The corrected keyboard cases
pass in both languages without production workarounds.

Manual NVDA/JAWS speech, high contrast, 100/150/200% scaling and fresh packaged
build acceptance are not established by automated source tests. No full
release/coverage gate or dependency audit is claimed for this bounded change.

## Global Add remote focus restoration

The native keyboard regression reproduces the reported failure before the fix:
Ctrl+N and Escape from Transfers leaves the tab selected but focuses the hidden
Remotes list. The corrected workflow passes **40 native cases** in EN/DE: both
dialog stages from seven origins across all five notebook pages, followed by Tab
navigation, plus hidden/disabled/destroyed origin checks. The tests post keys only
to owned windows and use native modal loops, bounded timeouts and scoped
test-thread modifier state. Catalog delivery is injected in the focus-only tests;
the existing real rclone remote/setup cases are selected separately below.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_remote_dialog_focus_native.py tests/test_remote_menu_native.py tests/test_remote_assistant.py tests/test_remote_native.py tests/test_remote_setup_native.py tests/test_remote_selection_native.py
git diff --check
```

Final evidence: `target/checks/843906e4639a4b2db2e5728c48fc920c/`. The quick gate
passed **2,478 fast tests** and all **127 selected native/real cases**, including
the 40 new focus cases. Ruff lint/format, strict Pyright, rclone policy checks,
validation/compilation of **863 German messages** and Bandit with zero medium/high
findings passed. The fast and selected test steps took 43.38 and 303.76 seconds.
`git diff --check` passed after normalizing generated catalog final newlines.

The real setup selection includes all three configuration sources and both
protection modes. No configuration/credential policy or new user-facing message
is introduced. Manual NVDA/JAWS speech and focus acceptance, scaling/high contrast,
packaged-build and full release-gate checks remain unrun for this bounded fix.

The first quick attempt inside the restricted sandbox stopped with 65 failures
and 2,413 passes, including denied hardlink/junction and temporary-file access
(`target/checks/20e3f548deaf4b9e8bce4640af2c1669/`). The same documented check was
repeated on the ordinary local host, without weakening or excluding those tests.

## Bisync choice defaults

The three native profile choices use defaults queried from the selected
executable's `bisync --help`, without hard-coded fallback values. Fast cases
cover changed upstream choices, malformed/oversized/ambiguous output, a held
bounded configuration-free probe and fresh service/context checks. Native EN/DE
cases cover concrete selections, persistent labels, inherited values, saved
overrides (including explicit values equal to the current default), edits and
returning to the displayed default. Existing native form/save/review/resync
cases remain selected. Real defaults and transfer checks exercise all three
configuration sources with plaintext and encrypted configurations, preserving
the original bytes/binding and the existing plaintext no-keyring checks.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_native.py tests/test_transfers_integration.py::test_real_selected_rclone_defaults_match_public_metadata tests/test_transfer_form_native.py tests/test_transfer_save_native.py
```

Evidence: `target/checks/48ee44de77cb4a9cbeaae400d218e3cc/`. The complete quick
gate passed **2,478 fast tests** and all **51 selected cases** (six parallel real
source/protection cases and 45 serial native cases). Ruff lint/format, strict
Pyright, policy checks, validation/compilation of **863 German messages** and
Bandit with zero medium/high findings passed. Fast tests took 41.54 seconds;
the selected real/native stages took 25.24 and 270.43 seconds respectively.
`git diff --check` passed after normalizing generated catalog final newlines.

The initial fast-only attempt had two pytest setup errors because long/help
parameter values generated unusable filesystem test IDs; explicit short IDs
corrected the test harness. Strict Pyright then required explicit constructor
keywords in the new parser; that was fixed without suppressions. The rerun of
the targeted fast files passed 38 cases before the complete quick gate. Sandbox
execution could not launch rclone (DLL relocation error) and later uv's sandbox
cache denied persistence; the documented gate runs on the ordinary local host.
No package, physical NVDA/JAWS, scaling/high-contrast or live-provider acceptance
was performed. The full release gate was not rerun for this bounded UI change.

## Orchestration complexity

The 2026-11-01 correction addresses code-review problem 5. All 18 original
production C901 diagnostics above 15 are resolved without suppressions. The
ordinary Ruff gate now enforces that budget for production Python; test matrices
and local verification scripts keep their preceding rules. Representative
McCabe counts (Ruff includes nested function branches in their enclosing owner):

| Entry point | Before | After |
| --- | ---: | ---: |
| MountService._start | 27 | 10 |
| Controller.submit | 27 | 14 |
| MountSupervisor._inspect | 24 | 4 |
| Scheduler.tick | 19 | 12 |
| transfer_safety.prepare | 19 | 9 |
| TransferProcess._read | 20 | 6 |
| TransfersPanel.render | 18 | 14 |

The extracted mount preflight/live/recovery stages also fit the same budget.
[ADR 0012](../adr/0012-orchestration-complexity.md) records the stage boundaries,
ownership and required ordering. No configuration schema, credentials, lockfile,
CLI option, native control or reachable user-message change is introduced.

New regressions cover safe Activity outcome classification, login source-failure
precedence, success-event retention before dispatch/busy/review guards and local
endpoint evidence isolation after both successful and failed preparation. The
endpoint regression also verifies that private context repr cannot expose a
synthetic backend password. It failed before repr exclusion and passed after
that final, representation-only adjustment; all 19 transfer-safety cases passed.
The concluding quick gate verifies that adjustment on the final source tree.
The existing launch failure, live-recovery, stream/cancellation, RC error,
FIFO/modal-depth, fair-supervision and source/protection tests remain intact.

Executed commands include:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PATH = 'C:\Users\Adrian Kurz\AppData\Local\Microsoft\WinGet\Packages\Rclone.Rclone_Microsoft.Winget.Source_8wekyb3d8bbwe\rclone-v1.75.2-windows-amd64;' + $env:PATH
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py
uv run --locked python scripts/check.py --quick
git diff --check
```

Initial focused development verification passed 309 cases (three environment
skips), and the final new-regression selection passed 81 cases. These selections
overlap and must not be added together. A one-off differential comparison against
the preceding Git revision passed **960 exact EN/DE detail outputs**, **268 exact
EN/DE mount-guidance outputs** and **192 identical CLI argument vectors**. Babel
catalog comparison confirms the same **863 active messages and translations**;
regeneration updates only references/metadata and compiles the MO resource.
The sandbox could not rebuild editable metadata after the lint configuration
change because its build-dependency DNS access was restricted; the unchanged
locked build succeeded outside the sandbox.

The first full gate passed 105 parallel real cases and stopped on all six
source/protection variants of the unlimited-sync persistence test
(`target/checks/92d5196140f24aa8a234e2f4e916d508`,
`target/complexity-full-check.log`). That test constructed a second idle
TransferService to read profiles, then continued launching through the replaced
first service. The previously corrected workload-owner guard rightly refused it
before transfer preflight. The test now retains the reloaded service as its
current owner, explicitly asserts guard ownership, and keeps every profile,
preview, deletion, data-preservation and configuration assertion. Production
ownership checks are unchanged.

The unchanged full gate completed successfully on 2026-11-02:
**3,949 passed, nine skipped** (111 independent parallel cases and 3,838 serial
cases passed). The nine skips require native file-symlink creation privilege
(Windows error 1314); no failure was treated as a skip. Measured coverage is
**12,420/12,934 statements (96.03%)**, and every non-UI production module meets
the unchanged 95% threshold. Ruff lint/format, strict Pyright, rclone policy,
863-message catalog validation/compilation, Bandit (zero medium/high findings)
and pip-audit (no known vulnerabilities) passed. Fresh evidence is in
`target/checks/f5e6961fba334acaa8cd615b3a06bfe9`, with console output in
`target/complexity-full-final.log`. The final quick result is recorded below;
the only production adjustment after full-test collection was the private
endpoint context's repr exclusion, with no control-flow or line-count change.
Fresh packaging and physical NVDA/JAWS, high-contrast/scaling, clean-machine and
live-provider acceptance remain separate.

The concluding `scripts/check.py --quick` passed on the final source tree:
**2,466 passed**, with Ruff lint/format, strict Pyright, rclone policy, catalog
validation/compilation and Bandit (zero medium/high findings) also successful.
Evidence: `target/checks/63787c0c1ced47bba26f06840e88322b` and
`target/complexity-final-quick.log`. This selection overlaps the full gate;
counts must not be added. `git diff --check` also passed.

## Obsolete remote workflow cleanup

The 2026-11-01 correction removes code-review problem 4's unreachable OAuth
dialog, Phase 4 independence/setup helpers and unused workflow handler. Their
exclusive tests are retired; the active `RemoteGraph` uncertainty/cycle/reference
tests and backend trust checks remain. The production setup assistant's seven
negative paths now run in both English and German: cancel, window close, provider
denial, external writes, expiry, manual-token choice and cancellation after login.
Four native EN/DE cases check publication already in progress, both before and
after timer delivery: Cancel cannot close the assistant or cancel the commit,
and the labelled selectable status continues to await the actual outcome.
Existing real OAuth creation and reauthorization cover all three configuration
sources and both protection modes, including plaintext without keyring.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PATH = 'C:\Users\Adrian Kurz\AppData\Local\Microsoft\WinGet\Packages\Rclone.Rclone_Microsoft.Winget.Source_8wekyb3d8bbwe\rclone-v1.75.2-windows-amd64;' + $env:PATH
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_remote_setup_native.py tests/test_remote_reauthorization_native.py tests/test_phase5_native.py tests/test_phase5_oauth.py
git diff --check
```

Catalog regeneration retires three dialog-only messages (866 to 863 active
German messages), retaining translations shared with the current assistant and
compiling the MO resource. A catalog comparison confirms no added active messages
and no changed surviving translations. Source-reference checks find no remaining imports or
calls to the removed symbols. Developer download/hash/archive/trust utilities
remain intentionally used by fixture scripts/tests and excluded from portable
runtime collection under ADR 0002; legacy discovery still reads installation
metadata without resuming work.

The locked quick gate passed **2,444 tests** in **42.08 seconds** and all **59
selected real/native cases** in **640.52 seconds**, outside the sandbox with
isolated repository temporary roots and controlled local OAuth peers. Ruff
lint/format, strict Pyright, rclone policy, validation/compilation of all **863
German messages** and Bandit (zero medium/high findings) passed. Evidence:
`target/checks/ffc80ed279fe401f8291ad4f891c4d76`; console output:
`target/dead-remote-code-check.log`. The five-case quick-count reduction removes
only tests of the obsolete independence helper; the provider-question boundary
test remains. Four obsolete dialog-only native cases are replaced by four
publication-state cases on the current assistant, and seven current failure
cases gain German coverage. The final `git diff --check` passed.

The unchanged full release gate, fresh packaging,
live-provider and physical NVDA/JAWS/scaling/high-contrast acceptance are separate
and were not rerun for this cleanup.

## Visible Bisync preview files

The 2026-11-01 correction exposes the report in the initial Summary and preserves
structured relative operation paths that diagnostic redaction previously hid.
The new long-filename unit regression failed against the original implementation
with `[redacted identifier].txt` in place of the actual filename. Tests cover all
recognized file/directory operations, long/quoted/German paths, redaction of
free-form secrets and unknown objects, rejection of unsafe path framing and
loss of review authority on parser failure. The six real-rclone cases cover all
source/protection pairs with changes, new files and deletions on both sides,
unchanged data/configuration/baseline during preview, revoked Start on Cancel,
retained readable reports until explicit session disposal,
and plaintext without keyring. Native EN/DE cases check the initially focused,
selectable Summary, the dedicated report tab, truncation disclosure, default
Cancel, disposal and real resync/start/focus restoration.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PATH = 'C:\Users\Adrian Kurz\AppData\Local\Microsoft\WinGet\Packages\Rclone.Rclone_Microsoft.Winget.Source_8wekyb3d8bbwe\rclone-v1.75.2-windows-amd64;' + $env:PATH
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_preview_integration.py tests/test_bisync_native.py tests/test_bisync_check_only.py tests/test_bisync_recovery.py
git diff --check
```

The initial selected run passed all **24 existing real/native cases**, including
the strengthened seven native EN/DE cases, in **472.30 seconds** overall. Its six
new cases reached and passed the file-display and preservation assertions, then
failed an incorrect test expectation that cancelling immediately clears the
readable report. `revoke_review` deliberately retains it; the corrected tests
verify that Start is revoked while the report remains readable, and explicit
`discard_preview` subsequently clears it. No production change was needed for
this lifecycle correction. Initial evidence:
`target/checks/144bbd04bbd749e98c54834ed12f8bb1`, output:
`target/bisync-preview-check.log`.
The separate existing real backup selection passed **two cases** in **32.46
seconds**, output `target/bisync-preview-backup-check.log`:

```powershell
uv run --locked pytest -q --no-cov tests/test_bisync_integration.py::test_real_backups_on_both_sides_and_overlap_rejection --basetemp=target/bisync-preview-backup-temp
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_preview_integration.py
```

The final gate passed **2,449 quick tests** in **40.09 seconds**, all **six
corrected real cases** in **91.43 seconds**, Ruff lint/format, strict Pyright,
rclone policy, validation/compilation of **866 German messages** and Bandit
with zero medium/high findings. Evidence:
`target/checks/fda3d461064542ab8501cb9baba9a2a7`, output:
`target/bisync-preview-final-check.log`. Together with the earlier 24 passing
cases and separate two-case backup selection, **32 selected real/native cases**
passed on the unchanged production implementation. Quick selections overlap
and are not added together. The final `git diff --check` passed.
The initial direct-rclone sandbox probe failed with Windows error 623 before
exercising Bisync; successful real/native checks ran outside the sandbox using
isolated repository temporary roots. The initial standalone unit invocation
also encountered sandbox temporary-directory setup errors; its repository-root
repeat passed 103 tests before the final parser-failure test was added, and
the final quick gate includes that additional test.
Full release/coverage/dependency-audit, fresh packaging, live-cloud accounts and
physical NVDA/JAWS/high-contrast/scaling acceptance are not claimed by this
bounded fix. No new gettext messages; the existing 866 German messages are
validated and compiled.

## Bisync access-check guidance

The 2026-11-01 correction explains the existing `--check-access` prerequisite in
the native editor and failed-run details. Fifteen focused unit cases cover
EN/DE, default/custom filenames, preview/execution history round-trips, retained
critical diagnostics, and negative cases that must not receive this guidance.
Original redacted diagnostics and saved safety options remain intact.

Six real rclone 1.75.2 cases cover all three configuration sources and both
protection modes, using disposable local/alias endpoints. Default `RCLONE_TEST`
and custom `ACCESS_OK` files are tested. Initialization previews fail with no
markers, only one side, mismatched relative locations and excluded markers;
correctly placed visible markers allow reviewed initialization and actual copy.
A later missing marker blocks ordinary sync without recreating it or requesting
automatic resync. Configuration bytes remain unchanged throughout. Plaintext
fixtures fail on credential-backend access. Existing native EN/DE editor/review/
cancel and selectable-error-dialog tests also pass.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PATH = 'C:\Users\Adrian Kurz\AppData\Local\Microsoft\WinGet\Packages\Rclone.Rclone_Microsoft.Winget.Source_8wekyb3d8bbwe\rclone-v1.75.2-windows-amd64;' + $env:PATH
uv run --locked pytest -q --no-cov tests/test_bisync_access.py tests/test_bisync.py tests/test_transfer_text.py --basetemp=target/bisync-access-unit-temp
uv run --locked pytest -q --no-cov tests/test_bisync_access_integration.py --basetemp=target/bisync-access-real-unrestricted-temp
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_native.py tests/test_transfer_failures_native.py
git diff --check
```

The focused unit selection passed **113 tests** in 1.83 seconds. The real matrix
passed **six cases** in 147.68 seconds outside the sandbox, recorded in
`target/bisync-access-real-unrestricted.log`. Its initial sandbox attempt failed
all six cases during external-rclone validation, before exercising Bisync
(`target/bisync-access-real.log`); that attempt is not passing evidence.
The documented selected gate passed **2,411 quick tests** in 42.52 seconds and
**nine native cases** in 53.98 seconds, Ruff lint/format, strict Pyright, rclone
policy, validation/compilation of **866 German messages**, and Bandit with no
medium/high findings. Evidence:
`target/checks/3096b0523d264040b380375e1d63a5d0`, output:
`target/bisync-access-check.log`. Catalog trailing blank lines were trimmed for
the final diff check. No production configuration/data changes, full release
gate, dependency audit, fresh packaging, live-cloud transfer or physical
NVDA/JAWS acceptance are claimed by these checks.

## Explicit rclone rediscovery

The 2026-11-01 focused fix distinguishes startup revalidation of a saved rclone
from a deliberate Installations recheck. Unit regressions cover ready, missing,
invalid and failed selections, duplicate PATH results, rejected invalid choices,
fresh results on each scan and explicit persistence. The new native matrix moves
an isolated copy of the real rclone executable and exercises Check again with
each underlying main-window tab in EN/DE. It verifies missing-path retention,
new PATH discovery, stale-row removal, focus restoration, explicit adoption and
restarted settings. Other tab services are isolated test doubles; executable
discovery/validation, SQLite, worker delivery and native controls are real.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
# Expose the existing external installation only to this test process.
$env:PATH = 'C:\Users\Adrian Kurz\AppData\Local\Microsoft\WinGet\Packages\Rclone.Rclone_Microsoft.Winget.Source_8wekyb3d8bbwe\rclone-v1.75.2-windows-amd64;' + $env:PATH
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked pytest -q --no-cov tests/test_services.py -m 'not integration' --basetemp=target/dependency-rescan-unit-temp
uv run --locked pytest -q --no-cov tests/test_dependency_rescan_native.py -x --basetemp=target/dependency-rescan-native-focus-temp
uv run --locked python scripts/check.py --quick --tests tests/test_dependency_rescan_native.py tests/test_services.py tests/test_dependencies.py tests/test_native.py tests/test_ui_layout.py tests/test_mnemonics_native.py
git diff --check
```

The five focused unit cases passed in 0.61 seconds. The corrected eight-case
native matrix passed in 24.03 seconds against installed rclone 1.75.2. The first
sandbox native attempt could not launch its copied executable. An initial
outside-sandbox run exposed an incomplete tab-service fixture; after completing
that fixture, the focus assertion exposed a real recheck focus jump. Production
completion now restores the initiating control while focus remains in the open
selector. The standalone sandbox quick attempt was stopped after making no
pytest progress; it is not passing gate evidence. The combined gate is run
outside the sandbox to allow real executable probes.

The combined gate passed **2,392 quick tests** in 44.02 seconds and **55 selected
tests** in 50.54 seconds, including all eight relocation cases, saved-choice
startup, browsing/cancellation, native layout and mnemonic checks. It also passed
Ruff lint/format, strict Pyright, rclone policy, catalog validation/compilation
and Bandit (zero medium/high findings). Evidence:
`target/checks/9b2821b9a69c447894dc5ca71778e35b`; output:
`target/dependency-rescan-selected.log`. The standalone eight-case pass overlaps
the combined selection. Final catalog refresh/validation/compilation and
`git diff --check` also passed.

Catalog extraction/update, validation and compilation cover all 864 German
messages, with one replaced EN/DE guidance message. No dependency, schema,
configuration-protection or credential-policy change. Search uses the process's
inherited PATH; it neither changes nor reloads Windows environment settings.
Full release coverage/audit, fresh packaging, physical NVDA/JAWS, scaling and
high-contrast acceptance remain separate and were not run for this fix.

## Order-independent workload guards

The 2026-11-01 focused correction addresses code-review problem 3. Deterministic
tests construct the actual mount/transfer services in both orders with isolated
SQLite stores. They cover active preparation and owned processes, real-vs-dead
mount evidence, saved source/destination/both-backup references, retained mount
recovery, configuration-ID isolation, owner replacement and query failures.
Active same-kind reconstruction must fail before storage recovery/cleanup.
Replaced idle instances must also reject new previews, execution and mount starts,
so an old reference cannot launch work outside the current owner's observation.
Existing native harnesses no longer inject a separate transfer-to-mount callback.

The new real-rclone matrix covers both construction orders, all three source
modes and both protection modes. An owned real dry-run blocks source/protection
changes and mount starts without modifying configuration bytes or destination
content. After child completion, saved profile references still block deleting
the referenced remote; removing the profile permits the explicit remote deletion.
Plaintext cases fail if the credential backend is accessed.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
# Make the existing external rclone installation available only to this test process.
$env:PATH = 'C:\Users\Adrian Kurz\AppData\Local\Microsoft\WinGet\Packages\Rclone.Rclone_Microsoft.Winget.Source_8wekyb3d8bbwe\rclone-v1.75.2-windows-amd64;' + $env:PATH
uv run --locked pytest -q --no-cov tests/test_workload_guards.py tests/test_transfer_mounts.py tests/test_transfers.py tests/test_transfer_completion.py tests/test_transfer_failures.py tests/test_transfer_restart.py tests/test_preview_catalog.py --basetemp=target/workload-guards-unit-temp
uv run --locked pytest -q --no-cov tests/test_workload_guards_integration.py --basetemp=target/workload-guards-real-installed-temp
$env:COVERAGE_FILE = Join-Path $PWD 'target/workload-guards.coverage'
uv run --locked pytest -q tests/test_workload_guards.py --basetemp=target/workload-guards-coverage-temp --cov=btclone.application.workload_guards --cov-report=term-missing --cov-report=json:target/workload-guards-coverage.json
Remove-Item Env:COVERAGE_FILE
uv run --locked python scripts/check.py --quick --tests tests/test_workload_guards_integration.py tests/test_transfer_mounts_native.py tests/test_transfers_integration.py::test_real_transfer_matrix tests/test_foreground_queue_native.py tests/test_login_entrypoint.py
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q --no-cov tests/test_workload_guards_integration.py --basetemp=target/workload-guards-final-matrix-temp
git diff --check
```

The focused unit selection passed **192 tests** in 4.88 seconds outside the
sandbox (`target/workload-guards-unit-rerun.log`). The initial sandbox attempt
failed during temporary-directory setup (89 passed, 103 setup errors), and the
first integration attempt skipped all 12 cases because rclone was absent from
PATH. Neither attempt is passing integration evidence.
The first real matrix then failed all 12 cases in 75.12 seconds because the new
fixture incorrectly supplied an absolute Windows path as a remote-relative
endpoint (`target/workload-guards-real-installed.log`). The fixture now uses a
local alias rooted at the source and an empty relative endpoint; production path
validation was preserved. The final selected gate below uses that correction.
The separate **21-test** coverage run passed in 1.47 seconds and measured all
**25/25 statements (100%)** in `application/workload_guards.py`; evidence:
`target/workload-guards-coverage.log` and `target/workload-guards-coverage.json`.
This focused report does not replace the full coverage gate.

The final ownership checks add two more regression cases. An intermediate quick
run exposed eight older `__new__`-based mount unit fixtures that had not registered
their manually constructed owner (2,376 passed, eight failed, four skipped without
the test rclone PATH). Those fixtures now supply the owner just as production
construction does; all their existing safety assertions remain. A subsequent
format check required trailing commas in the two modified fixtures. The final
unchanged quick gate passed **2,388 tests** in 43.71 seconds, Ruff lint/format,
strict Pyright, policy checks, validation/compilation of **864 German messages**
and Bandit (zero medium/high findings). Output:
`target/workload-guards-complete-quick.log`; evidence:
`target/checks/9ebb65714db54f33b9809019414e9d31`.

The broader selected run passed **34 real/native cases**: six existing transfer
matrix cases in 93.40 seconds and 28 serial cases in 504.81 seconds. The latter
include the 12 new construction-order/source/protection cases, six real WinFsp
mount-consent cases with EN/DE focus checks, eight native foreground-queue cases
from problem 2 and two real main-entry-point/login cases. Output:
`target/workload-guards-final-check.log`; selected evidence:
`target/checks/2780d478aa6d4a0c8fa8e3e38fc5b38e/focused`.
Its quick stage passed 2,386 tests before the two stale-owner regression cases
were added; the final 2,388-case quick run above includes those cases and the
updated manual-owner unit fixtures. The twelve new real cases are repeated
separately after the final owner checks; those results overlap this selection.
That final repeat passed **all 12 cases** in 178.53 seconds with the installed
external rclone 1.75.2 (`target/workload-guards-final-matrix.log`). It confirms the
final source/protection/remote-delete behavior in both construction orders; do
not count these cases again as distinct coverage. The final `git diff --check`
passed.

No new gettext messages, UI controls, schema changes or credential policies are
introduced. Full release coverage/dependency audit, fresh packaging and physical
NVDA/JAWS/scaling/high-contrast acceptance are separate.

## Foreground action queue

The 2026-11-01 focused correction addresses code-review problem 2. Deterministic
tests use production submit/result delivery with the existing controlled worker
fixture. They verify three accepted requests in FIFO order, priority over later
supervision, completion follow-ups, typed/unexpected failures and redaction,
nested modal delivery and a modal Save waiting behind status work, eight-entry
saturation with rejection cleanup, a nested overflow error loop and shutdown
reference release. Existing failure/configuration delivery and fair-supervision
regressions are retained.

New native EN/DE cases use the actual worker, timer, native controls and isolated
SQLite settings. Three queued saves must finish in order, including when the
first fails; persisted settings, worker/GUI thread ownership and native focus are
checked. Saturation presents a real selectable read-only error dialog and rejects
only the ninth request, preserving every accepted request and its order.
An additional real modal-loop case queues its own SQLite save behind background
work while an older outer request waits; Save must close the modal before the
outer request runs.

Focused verification passed **40 deterministic/delivery/schedule cases**.
The initial native smoke passed six cases; after adding modal-Save coverage,
all **eight new native cases** passed in 5.41 seconds. Output:
`target/foreground-queue-modal-smoke.log`. Commands:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
uv run --locked pytest -q --no-cov tests/test_foreground_queue.py tests/test_background_polling.py tests/test_operation_failure_delivery.py tests/test_schedule_ui_guards.py
uv run --locked pytest -q --no-cov -o faulthandler_timeout=30 tests/test_foreground_queue_native.py
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_foreground_queue_native.py tests/test_mount_edit_native.py tests/test_desktop_native.py tests/test_remote_setup_native.py tests/test_background_polling_native.py tests/test_phase10_native.py::test_real_native_worker_schedule_copy_and_visible_status
git diff --check
```

The new issue has complete English/German text; Babel extraction, catalog update,
validation and compilation are performed with `scripts/translations.py`.
No configuration/schema, credential policy or external dependency changes are
introduced. Physical NVDA/JAWS, scaling/high contrast, fresh package and full
release coverage/dependency-audit acceptance remain separate.

An initial combined gate passed 2,364 quick tests, then was deliberately stopped
before native results when review identified the modal-Save admission edge case.
It is not final evidence. The depth-tagged queue and dedicated deterministic/
native regression above cover that case; final gate evidence is recorded below.

The final combined gate passed **2,365 quick tests** (38.86 seconds) and all
**46 selected real/native cases** (595.82 seconds), including eight new native
cases, six source/protection mount-editor cases, two desktop cases, 16 remote
assistant cases, all 12 slow-supervision cases from problem 1 and two real native
schedule cases. Ruff lint/format, strict Pyright, rclone policy,
validation/compilation of **864 German messages** and Bandit (zero medium/high
findings) passed. Final output: `target/foreground-queue-final-check.log`;
evidence: `target/checks/79be9450d8234dc592076c9e06455f91`. These selections overlap
the earlier unit/native smoke runs; do not add them as distinct tests.
Final `git diff --check` passed. The full release gate, dependency audit, package
and physical assistive-technology acceptance were not rerun. Phase 10 remains
**Implementation complete — acceptance pending**.

## Fair mount and transfer supervision

The 2026-11-01 focused correction addresses code-review problem 1. Deterministic
timer/worker regressions make every batch exceed both dispatch intervals and
exercise the production Controller.submit/_drain and supervisor polling methods.
They cover alternating progress, mount failure, idle schedule dispatch, absent
and not-due supervisors, foreground priority, closing and single-worker bounds.
The alternating-progress test failed against the original `_drain` method
(eight mount batches, no transfer polls), then passed with fair dispatch.

The new native cases use a real owned WinFsp mount and real rclone copy children
in all three source modes, both protection modes and English/German. Mount
observation receives an injected 2.1-second delay on the worker; the native timer
must still deliver successful copy completion or cancellation of a throttled
copy. Tests verify retained source bytes, exact successful destination content,
durable terminal history, the still-live mount and unchanged native focus.
Plaintext fixtures reject credential-backend access. Existing mount fault,
queued editor, desktop, parallel-transfer consent and schedule workflows are
included in the selected gate. All data is disposable/local and credentials use
isolated test namespaces.

Executed commands (locked CPython 3.15.2 / wxPython 4.3.2):

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
uv run --locked pytest -q --no-cov tests/test_background_polling.py tests/test_operation_failure_delivery.py tests/test_schedule_ui_guards.py
uv run --locked pytest -q --no-cov -o faulthandler_timeout=45 tests/test_background_polling_native.py -k 'explicit_path and plaintext'
uv run --locked python scripts/check.py --quick --tests tests/test_background_polling_native.py tests/test_mount_activity_native.py tests/test_mount_edit_native.py tests/test_desktop_native.py tests/test_transfer_mounts_native.py tests/test_phase10_native.py::test_real_native_worker_schedule_copy_and_visible_status
uv run --locked python scripts/check.py --quick --tests tests/test_background_polling_native.py
git diff --check
```

The deterministic/delivery/schedule selection passed **31 tests**, including
all eight new deterministic cases. The initial real/native smoke selection
passed both copy-completion and cancellation cases (31.75 seconds). Original
regression output: `target/background-polling-before.log`; native smoke output:
`target/background-polling-native-smoke.log`.

The first broader selection passed all **24 existing native cases** plus four
new cases; eight new cases timed out during their composite fixture preparation
before the delayed-supervision checks began. Four also produced teardown errors
because the worker still held fixture files. Output:
`target/background-polling-check.log`, evidence:
`target/checks/348f0d2c6d5f4491ab6b0b7a3b4009d8`.
The fixture helper now accepts an explicit preparation budget while retaining
its eight-second default for existing callers. The new composite preparation
uses 45 seconds; the functional completion/cancellation deadline remains
25 seconds. Initial polling is held until native focus is established, avoiding
timer preemption of the test's intended first slow batch. No production timeout,
poll interval, safety condition or test outcome assertion was relaxed.

The final quick gate passed **2,354 tests** and all **12 new real/native cases**
(279.16 seconds for the native matrix), Ruff lint/format, strict Pyright, rclone
policy, validation/compilation of **863** German messages and Bandit (zero
medium/high findings). Final output: `target/background-polling-final-check.log`;
evidence: `target/checks/0a4f45939663417eb2a0175b6b032d5d`.
Together with the first selection's **24 passing existing native cases**, this
covers 36 distinct real/native cases. The four earlier new-case passes and the
smoke/unit selections overlap these results and must not be added again.
Final `git diff --check` passed.

No new user-facing strings or native controls are introduced. Configuration
identity, credential policy and safety/review authorization are unchanged.
The full release coverage/dependency-audit gate, fresh package and physical
NVDA/JAWS/scaling/high-contrast acceptance are not established by this focused
verification. Cancellation still waits for a currently executing bounded batch;
the correction prevents an endless succession of competing batches.

## Free drive-letter selection

The 2026-11-01 focused UI change lists free D:–Z: letters in manual mount-target
mode. Namespace tests cover logical-drive occupancy, disconnected DOS mappings,
unknown device-query errors, all-free/all-occupied states and probe failure.
Native EN/DE checks cover real namespace enumeration, modal save, labels,
separate folder controls, selection preservation, occupied saved letters,
refresh focus, empty/error recovery and closing during a pending bounded query.
Existing mount form/preset and real profile-edit/mount workflows are included
to check unchanged persistence and source/protection behavior.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_free_drive_letters.py tests/test_mount_boundaries.py tests/test_mount_drive_choice_native.py tests/test_mount_form_native.py tests/test_mount_presets_native.py
uv run --locked pytest --no-cov -q -o faulthandler_timeout=30 tests/test_mount_edit_native.py 'tests/test_mount_native.py::test_native_mount_profile_worker_and_exit[rclone_default-encrypted-de]'
git diff --check
```

The final quick gate passed **2,346 quick tests** and **103 selected cases**,
Ruff lint/format, strict Pyright, rclone policy, validation/compilation of **863**
German messages and Bandit (zero medium/high findings). Evidence:
`target/checks/8aec682082bc4175aa1b32e1e1a74d34`; console output:
`target/mount-letter-final-check.log`. The separate real/native rerun passed
**seven cases** in 159.56 seconds: all six source/protection edit cases and the
German encrypted-default live-mount case. Output:
`target/mount-letter-edit-rerun.log`. These selections overlap quick tests;
do not sum them as distinct coverage.

The initial broader selection passed 109 cases and failed seven
(`target/mount-letter-check.log`). Six failures came from the test's old
synchronous modal timing: it now waits inside the modal for the background
letter query and waits for the saved row before ending the outer event loop.
One existing live-mount focus assertion failed initially and passed on the
selected rerun; no production focus workaround was added. Intermediate hung
retries were interrupted for stack capture and are not passing gate evidence.
The other five real live-mount source/protection cases passed in the initial
selection. The final `git diff --check` passed.

Full release coverage, dependency audit, fresh package and physical
NVDA/JAWS/scaling/high-contrast acceptance were not rerun. No production
configuration, credential entry or cloud data is used by these regressions.

## Bisync check-only preview isolation

The 2026-11-01 correction addresses audit problem 3 without changing the prior
recovery fix. The new real regression failed against the original code because
a check-only preview renamed the retained counterpart to `.lst-err`
(`1 failed, 5 deselected in 12.74s`). The same case passed after isolation
(`1 passed, 5 deselected in 15.86s`). Real cases cover all three source modes
and both protection modes, healthy actual check-only execution, missing and
mismatched listings, unchanged original bytes/names, disposal, stale Start
rejection and plaintext without keyring. File tests cover private independent
copies, cancellation before/during copying, changed source evidence, existing
destinations, hard links, cleanup after completion/failure and startup, and
preservation of unexpected directories/names. The initial focused file/domain
run passed **82 tests**.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_check_only.py tests/test_bisync_recovery.py tests/test_bisync_native.py
$env:COVERAGE_FILE = Join-Path $PWD 'target/bisync-check-only.coverage'
uv run --locked pytest -q --cov=btclone.infrastructure.bisync_preview_files --cov=btclone.infrastructure.bisync_runtime --cov-report=term-missing --cov-report=json:target/bisync-check-only-coverage.json tests/test_bisync_check_only_files.py tests/test_bisync.py tests/test_bisync_recovery_files.py
git diff --check
```

The separate **82-test** focused coverage run passed, measuring **56/57**
statements in bisync_preview_files.py and **112/113** in bisync_runtime.py
(98.25% and 99.12%). Its isolated data/report does not replace overall coverage;
output: `target/bisync-check-only-coverage.log`.

The final quick gate passed **2,342 tests** and all **22 selected real/native
cases** (six new check-only source/protection cases, eleven existing recovery
cases and five existing native EN/DE cases). Ruff lint/format, strict Pyright,
rclone policy, validation/compilation of **855** German messages and Bandit
(zero medium/high findings) passed. The selected run took **406.58 seconds**.
Evidence: `target/checks/9f60088dc4a548f4a5526a15aa682883`; console output:
`target/bisync-check-only-final-check.log`. `git diff --check` also passed.
The selections overlap with focused file/domain coverage; do not sum the counts.

This bounded change does not establish full coverage/release evidence, a fresh
package or physical NVDA/JAWS/scaling/high-contrast/live-account acceptance.
Dependency audit was not rerun. No new gettext messages or UI controls.

## Bisync recovery preview correction

The 2026-11-01 correction supplies private disposable dry recovery backups only
for explicitly enabled recovery. The new real regression failed against the
previous code (`FAILED` instead of `REVIEW`, 1 failed in 14.90s). Tests use all
three source modes and both protection modes; plaintext cases reject keyring
access. They cover absent current listings, preview refresh/dismissal, unchanged
retained backups, changed review evidence and actual bidirectional recovery
without resync. Negative cases cover absent/corrupt backup pairs, recovery not
enabled, one missing current listing and a backup changed during preparation.
File tests cover private copies, exclusive creation, cancellation before/during
copy, stale-partial retirement, retained locks and hard-linked sources.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_recovery.py tests/test_bisync_integration.py tests/test_bisync_native.py
git diff --check
```

The final command passed **2,331 quick tests** (including five new file-policy
cases) and **33 selected real/native cases** (including eleven new recovery
cases). Ruff lint/format, strict Pyright, rclone policy, validation/compilation of
**855** German messages and Bandit (zero medium/high findings) passed. The real
and native selection took 585.38 seconds. Evidence:
`target/checks/2c71f3bda2dd4cf5b0528b051820b771`; console output:
`target/bisync-recovery-final-check.log`. `git diff --check` also passed.
No new UI or gettext text is introduced; native EN/DE review/options are covered.
Full coverage/release gate, dependency audit, a fresh package, live cloud accounts
and physical NVDA/JAWS/scaling/high-contrast acceptance were not rerun for this
bounded correction. Check-only preview isolation has separate evidence above.

## Activation deadline correction

The 2026-11-01 focused correction replaces the unbounded activation client
transaction and handles the real pywin32 ERROR_PIPE_CONNECTED return path.
Tests use isolated same-user/session pipe names and no production configuration,
cloud data or credential entries. Real regressions cover a silent primary,
cancellation, a client opened before ConnectNamedPipe, invalid/oversized replies,
malformed requests and subsequent listener reuse. Fault tests retain native
buffers when cancellation completion is delayed and prohibit further allocation
until it is observed. Existing English/German desktop tests and actual hidden
primary/quiet duplicate login/explicit secondary-start composition still pass.

Executed with locked CPython 3.15.2, pywin32 and wxPython 4.3.2:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_activation_client.py tests/test_activation_boundaries.py tests/test_instance_errors.py tests/test_instance.py tests/test_desktop_native.py tests/test_login_entrypoint.py
$env:COVERAGE_FILE = Join-Path $PWD 'target/activation-fix.coverage'
uv run --locked pytest -q --cov=btclone.infrastructure.activation_pipe --cov=btclone.infrastructure.instance --cov-report=term-missing --cov-report=json:target/activation-fix-coverage.json tests/test_activation_client.py tests/test_activation_boundaries.py tests/test_instance_errors.py tests/test_instance.py
git diff --check
```

The final quick gate passed **2,326 tests** and all **37 selected cases**, Ruff
lint/format, strict Pyright, rclone policy, validation/compilation of **855**
German messages and Bandit (zero medium/high findings). Evidence:
`target/checks/85e795a3992f48158d2403db195cc945`, with console output in
`target/activation-fix-final-check.log`. The selections overlap; do not sum them
as distinct tests. The separate **33-test** focused coverage run passed and
measured **79/80 statements** in activation_pipe.py and **100/101** in instance.py
(98.75% and 99.01%). Its isolated coverage data/report does not replace the
previous overall coverage evidence; output: `target/activation-fix-coverage.log`.

The preceding audit's full gate hung in the old malformed-activation CallNamedPipe
test and was stopped after stack capture. This focused verification fixes that
client deadline and deterministically covers the listener's early-connect race;
it does not claim a new complete full-gate result. Dependency audit, fresh package,
physical NVDA/JAWS/scaling/high-contrast and release acceptance were not rerun.
Existing same-user/session ACLs, focus restoration, selectable translated errors
and plaintext-without-keyring startup behavior remain unchanged.

## Bisync

The 2026-11-01 focused feature adds real Bisync to transfer profiles, preserving
rclone behavior defaults and a separate one-time initialization/resync action.
The [safety specification](../BISYNC.md) and [ADR 0011](../adr/0011-bisync.md) describe
review, state isolation, conflict/deletion overrides, backups and recovery.

Executed locally with CPython 3.15.2, wxPython 4.3.2 and the selected external
rclone **1.75.2** (the executable's containing folder retains an older version
name; the reported executable version is authoritative). All data/configuration
tests use disposable roots and isolated credential namespaces. Plaintext source
matrix cases fail if a credential backend is accessed.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
# Translate/review new messages, then validate/compile.
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_integration.py tests/test_bisync_native.py tests/test_transfers_integration.py tests/test_scheduling_integration.py tests/test_transfer_links_integration.py tests/test_transfer_config_target.py tests/test_transfers_native.py
uv run --locked python scripts/check.py --quick --tests tests/test_bisync_integration.py tests/test_bisync_native.py tests/test_transfer_links_integration.py tests/test_transfer_config_target.py tests/test_transfers_native.py tests/test_scheduling_integration.py::test_without_automation_no_files_change
uv run --locked pytest -q tests/test_bisync.py tests/test_bisync_integration.py --basetemp=target/pytest-bisync-scope-final
uv run --locked pytest -q tests/test_bisync_integration.py::test_local_alias_repointing_never_reuses_the_old_baseline tests/test_transfer_configuration.py tests/test_transfer_namespace.py --basetemp=target/pytest-bisync-alias-identity-final
uv run --locked pytest -q tests/test_bisync_native.py --basetemp=target/pytest-bisync-native-final --junitxml=target/bisync-native-final.xml
git diff --check
```

Final quick checks passed **2,316 tests**, Ruff lint/format, strict Pyright,
compatibility policy, validation/compilation of **855** German messages and Bandit
with no medium/high findings. Evidence:
`target/checks/2c0f3aff1bfa425a802e69c442c81b75`.
The broader selected regression run passed 64 real transfer/schedule cases and
found one incorrect newly expanded Bisync test fixture: changing its only
baseline file correctly triggered rclone's all-files-changed guard. The test now
retains an unchanged baseline file and keeps the production guard enabled.
The remaining selected native/integration gate passed all **74 cases** (four
reviewed parallel cases and 70 serial cases, including native EN/DE), plus its
2,316 quick tests and static/catalog/security checks. Evidence:
`target/checks/2ec4339e702b48acbc8b09e1f2c0ff7d`. This includes the corrected case
and the existing local-link/configuration-target protection and native form,
review, cancellation, focus and context-menu workflows. The final worker-only
local-root binding correction then passed **83 tests** (66 Bisync unit and 17
real Bisync cases). The stronger alias-repointing test with retained modification
times and both protection modes, plus existing configuration/namespace unit
regressions, passed another **83 tests**. These selections overlap; their totals
are not added as unique coverage. Ruff and strict Pyright also passed after the
local-root correction.
The final native Bisync rerun passed **5 tests** in 51.45 seconds, including real
EN/plaintext and DE/encrypted starts on the final local-root scope, selectable
reports, cancellation, correction focus, wrapped German labels and preview-only
statistics. JUnit evidence: `target/bisync-native-final.xml`. Final catalog,
Ruff lint/format and `git diff --check` passed after these checks.

New tests cover old/new profile/run decoding; every Bisync override and malformed
options; native EN/DE labels, keyboard navigation and selectable reports; separate
one-shot resync/review/cancel/start; actual source/protection initialization and
two-way changes/deletions after restart; default conflicts keeping both versions;
explicit resync preference; upstream deletion/all-files-changed guards and Force;
changed filters; backups on both sides through aliases; state ACLs; invalid JSON;
changed baseline revoking review; real cancellation without automatic resync; and
scheduled initialization failure, pause/re-enable and ordinary automatic Bisync.
Additional both-mode alias-repointing regressions bind the work scope to actual
local source/destination trees while keeping backup selections out of that scope.

Initial experiments also exposed stale rclone dry listings after a resync preview.
Production now retires only disposable dry listings before fresh previews and
the full source/protection matrix verifies an ordinary preview cannot bootstrap
from them. Separate final alias/local backup checks passed both protection modes,
and native report keyboard/state checks passed both languages.

This is focused development evidence. The unchanged full coverage/dependency-
audit gate, a fresh packaged build, physical NVDA/JAWS, scaling/high contrast,
live-cloud-provider and clean-machine acceptance were not run for this extension.
Phase 10 release acceptance remains unchanged.

## Test runner performance

This records the initial 2026-10-28 rollout. The current six-worker policy and
directory-mount review supersede its default/serial-mount boundaries; see
[the 2026-11-03 acceleration](#slow-serial-test-acceleration--2026-11-03).

The current local runner and commands are described in
[Local test performance](../TEST_PERFORMANCE.md). The full command still checks every
test and the unchanged coverage/security thresholds; three workers run only
reviewed independent integration functions. Native and unreviewed/shared-resource
cases follow serially. Use `--workers 1` to run everything serially.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_test_runner_integration.py tests/test_remotes.py tests/test_configurations.py tests/test_phase10_native.py::test_schedule_information_follows_selection
uv run --locked python scripts/test_runner.py --coverage --workers 3 --tests tests/test_remotes.py tests/test_configurations.py tests/test_preview_integration.py tests/test_preview_metadata_integration.py tests/test_scheduling_integration.py tests/test_schedule_atomicity_integration.py tests/test_schedule_clock_recovery_integration.py tests/test_transfer_review_release_integration.py tests/test_transfers_integration.py tests/test_test_runner_integration.py tests/test_phase10_native.py::test_schedule_information_follows_selection
git diff --check
```

Regressions cover default/full/quick/explicit selection, worker bounds and serial
fallback; malformed/duplicate inventories and missing/repeated completions;
collection/test/worker/report failures and retained stale evidence; inherited
pytest filter/coverage isolation; actual pytest workers followed by native-marked
and new unreviewed serial cases; and merged worker, serial and Python child
coverage with an intentionally unexecuted line remaining uncovered. History setup
is compared with individual production writes, including rollback. Unexpected
external process/vault work fails in the unit fixture. The dynamically generated
uppercase-UUID validation input keeps its behavior with a stable test ID.

Final verification completed on 2026-10-29:

- The selected quick gate passed 2,244 quick tests, 10 real configuration/CRUD
  cases on three workers and 20 subsequent serial runner/native EN/DE cases.
  After adding the fixture classification guard, the final quick gate passed
  **2,246 tests in 44.41 seconds**, versus the 2,205-test 69.03-second baseline.
  The final quick runner including its collection/process overhead took 48.86s.
  These measurements overlapped the separate coverage investigation and are
  local observations, not a statistical full-suite speed guarantee.
- The entire reviewed parallel list passed **110 real integration cases under
  coverage in 626.21 seconds**, followed by **20 serial runner/native EN/DE cases
  in 15.14 seconds**. The run verified exact completion of all 130 selected IDs
  and produced combined worker, helper/subprocess and serial coverage reports.
  An additional actual worker-crash regression passed separately in 5.04s,
  verifying failure without restart, serial continuation or stale-report publication.
- Ruff lint/format, strict Pyright (zero errors/warnings), lock consistency,
  compatibility policy, validation/compilation of 805 German messages, Bandit
  (zero medium/high findings) and pip-audit (no known vulnerabilities) passed.
  The lock adds only pytest-xdist 3.8.0 and execnet 2.1.2; existing versions stay intact.
- A full collection comparison retains all 3,575 original cases, normalizing only
  the explicitly stabilized credential identity IDs. There are 46 additional
  regression cases, for 3,621 collected tests in total.
  Evidence: `target/test-speed-final-quick3-20261029.log`,
  `target/checks/e862796207d64bf7b642ec4495056ad9`,
  `target/test-speed-real-coverage-20261028`,
  `target/test-speed-worker-crash-20261029.log` and
  `target/test-speed-inventory-comparison-20261029.json`.

The initial unit-fixture experiment exposed one remaining real capability probe,
which is now explicitly test-only in that harness. The first runner quick attempt
correctly rejected a stale random UUID parameter ID; explicit IDs fixed the
collection instability without changing its values/assertions. Final runs passed.

No production modules, application gettext messages or native UI changed. The
complete release gate/coverage thresholds over all tests were not rerun; the
full collection and focused coverage evidence above do not establish those
thresholds. Package, live-account and physical keyboard/NVDA/JAWS acceptance
remain separate. Phase 10 acceptance is unchanged.

## Transfer help for automatic schedules

The 2026-10-28 correction for audit problem 5 aligns the reachable F1 transfer
help in English and German with unattended copy/move/sync. Manual confirmation
and mount consent are explicitly scoped to manual starts. Scheduled execution
explains overwrites, source removals, extra destination deletions and permission
to run alongside mounts, while retaining background previews/checks, filters,
backups, deletion limits, manual scheduled review and pause/recovery guidance.
The existing native read-only selectable dialog and execution policy are unchanged.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-transfer-help-quick'
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
# Review and translate the changed help message, then validate and compile.
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py --quick --tests tests/test_transfers_native.py::test_native_recorded_errors_are_selectable_after_history_reopen tests/test_phase10_native.py::test_schedule_information_follows_selection
uv run --locked python target/verify_transfer_help.py
git diff --check
```

The ordinary-host quick gate passed **2,186 fast tests** (71.77 seconds) and all
**18 selected native EN/DE cases** (3.48 seconds). Ruff lint/format, strict
Pyright, rclone policy, validation/compilation of **805 German messages** and
Bandit passed (zero medium/high; 14 low). The temporary native inspection script
under `target/verify_transfer_help.py` invoked the production help-menu route in
both languages. It verified the revised manual/automatic authority text, absence
of the former additions-only/mandatory-interactive claims, read-only selection,
the preceding native label and focus restoration. No transfer, configuration,
credential or Windows setting was changed by that inspection.

Catalog generator trailing blank lines were normalized; `git diff --check`
passed. No execution or persistence code changed. Full coverage/dependency audit,
a fresh package, physical F1/keyboard/NVDA/JAWS/scaling/high-contrast, live accounts
and actual Windows-login acceptance were not rerun; the previously recorded
live-mount focus instability remains separate.

## Consumed schedule deadline recovery

The 2026-10-28 focused correction for audit problem 4 advances a consumed time
deadline inside the existing claim transaction. Interval/daily regressions first
complete an occurrence, correct the supplied clock backwards and enable/Save
again. They require no duplicate preview/transfer, a future persisted deadline
and a genuine subsequent run, including restart before/after cursor recovery and
late dispatch. The original two regression cases failed on the prior code at
the unchanged deadline assertion, then passed with the correction.

Real SQLite cases cover all retained terminal states, preserving history/rules/
approval, active global reservations, stale or revoked schedules, mismatched
keys, login/event deduplication, invalid future deadlines, corrupt retained
occurrences, refused/ignored UPDATE and failed COMMIT. Failed transactions leave
the original cursor/history and allow retry. Existing atomic-completion and
manual-review-release regressions protect the preceding corrections.

The real-rclone matrix covers both time triggers, all three configuration
sources and both protection modes. A completed copy is followed by a clock
rollback/Save/restart, a consumed deadline without new run history or writes,
another restart and a real transfer of changed/new data at the next deadline.
Configuration bytes/binding, occurrence history, actual results and authority
must remain intact; normal startup still expires old preview authority.
Plaintext fixtures reject keyring access. Only injected scheduler timestamps
move: no Windows clock, login settings, production configurations or cloud data
are changed. No new UI/gettext text or accessibility tree is introduced.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-clock-quick'
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q --no-cov --basetemp=target/pytest-clock-real tests/test_schedule_clock_recovery_integration.py -x --tb=short
uv run --locked pytest -q --no-cov --basetemp=target/pytest-clock-guards tests/test_schedule_clock_recovery.py tests/test_scheduling.py tests/test_scheduler_service.py tests/test_schedule_atomicity.py tests/test_transfer_review_release.py --tb=short
uv run --locked pytest -q --no-cov --basetemp=target/pytest-clock-existing tests/test_windows_clock.py tests/test_phase10_native.py::test_schedule_form_native_labels_validation_cancel_and_pending tests/test_schedule_atomicity_integration.py --tb=short
git diff --check
```

The ordinary-host quick gate passed **2,186 fast tests** (70.26 seconds), including
37 new clock-cursor regressions. Ruff lint/format, strict Pyright, rclone policy,
validation/compilation of **805 German messages** and Bandit passed (zero
medium/high; 14 low). The targeted scheduler/store/atomicity/manual-review unit
selection passed **192 cases** (6.56 seconds). All **12 new real source/protection
cases** passed (230.47 seconds), and all **19 existing Windows-clock/native
EN-DE/atomic-completion cases** passed (71.52 seconds). The first real test run
exposed an incorrect test expectation that old preview authority survived
startup; the assertion now explicitly preserves the existing recovery behavior,
then verifies no additional history mutation or child at the consumed deadline.
No production assertion or safety check was weakened. `git diff --check` passed.

Full coverage/dependency audit, a fresh package, physical NVDA/JAWS/scaling/
high-contrast, live cloud accounts and actual Windows login acceptance are not
established by these focused checks. The previously recorded live-mount focus
instability remains separate; audit problem 5 is outside this correction.

## Manual review release

The 2026-10-28 focused correction for audit problem 3 revokes only the discarded
run's manual authority, on the serialized application worker. Unit regressions
cover stale run IDs, empty/repeated revocation, retained preview catalogs,
unexpired/expired review guards, deferred automatic previews, declined/cancelled
mount consent, failed checks/starts and successful explicit execution.

The new native real-rclone matrix covers all three configuration sources and
both protection modes, with Cancel, native Escape dispatch and window close in
EN/DE. Each case cancels one manual profile, verifies focus restoration, readable
preview/history and invalid old authority without writes, then runs another
enabled automatic profile through the real worker and verifies exact output.
The real expiry matrix retains a fresh manual guard, ages only its session
timestamp and completes a new scheduled preview/transfer. Plaintext fixtures
reject keyring access. No production config/cloud data or Windows settings are
changed. Existing review/refresh/confirmation and atomic-completion regressions
remain part of the focused selection. There are no new messages or widgets;
catalog references are refreshed and existing German resources compiled.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-review-release-quick-final'
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q --no-cov --basetemp=target/pytest-review-release-native-smoke tests/test_transfer_review_release_native.py -x --tb=short
uv run --locked pytest -q --no-cov --basetemp=target/pytest-review-release-regressions tests/test_transfer_review_release_integration.py tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history tests/test_transfer_completion_native.py tests/test_preview_native.py::test_real_review_list_search_details_expiry_refresh_cancel_and_start tests/test_transfer_mounts_native.py tests/test_transfer_preview_native.py tests/test_scheduling_integration.py::test_completed_preview_waits_for_modal_then_runs_without_review tests/test_schedule_atomicity_integration.py --tb=short
git diff --check
```

The final ordinary-host quick gate passed **2,149 fast tests** (67.63 seconds),
including 17 new review-release regressions. Ruff lint/format, strict Pyright,
rclone policy, validation/compilation of **805 German messages** and Bandit passed
(zero medium/high; 14 low). The new native cancellation matrix passed all six
source/protection cases (133.97 seconds). The broader real/native selection is
**50 passed, one failed** (988.99 seconds): all six new expiry cases and all six
existing atomic-completion cases passed, along with review refresh, confirmation,
preview cancellation and deferred automatic execution. The encrypted/default/DE
live-mount case lost native focus after declining consent (`FindFocus` returned
None; Windows `SetFocus` reported error 87). Its unchanged assertions were kept.
The isolated current-workflow rerun passed (67.73 seconds):

```powershell
uv run --locked pytest -q --no-cov --basetemp=target/pytest-review-release-focus tests/test_transfer_mounts_native.py::test_live_mount_requires_yes_each_time_and_stopped_mount_needs_no_warning[rclone_default-encrypted-de] --tb=short
```

A temporary local plugin under `target/review_release_baseline_plugin.py`
substituted only the committed review workflow from
`d33d5e9792d35d423b5819ce49b4e42fd4ceee11`, without replacing working files.
The same case also lost native focus with that earlier workflow, at its later
post-unmount focus assertion (69.30 seconds). This demonstrates focus instability
with the earlier workflow too; it does not establish its root cause or close
accessibility acceptance. Failure-only metadata now records native handles and
window state, never text/values. No focus assertion was weakened or skipped.
`git diff --check` passed after normalizing the catalog generator's trailing
blank lines.

Full coverage/dependency audit, fresh packaging, physical NVDA/JAWS/scaling/
high-contrast, live cloud accounts and actual Windows login acceptance were not
run. The separate live-mount focus instability remains unresolved; audit problems
4–5 remain outside this correction.

## Atomic schedule completion

The 2026-10-28 focused fix for audit problem 2 commits terminal occurrence
history and its required pause together. SQLite fault tests cover occurrence and
schedule writes (including ignored updates), history pruning and COMMIT refusal,
missing/mismatched schedule rows, preview/execution failures, preparation errors,
and retained live-child ownership. A disposable Python child exits abruptly after
the occurrence UPDATE and before the pause UPDATE; reopening the actual SQLite
journal must preserve the active intent and recover it as Interrupted/Paused.
Current approved revisions and rules are preserved; success remains enabled
unless the supervisor is suspended. No production files or Windows settings are
changed. No new UI or gettext messages are introduced; existing EN/DE storage
and interrupted-result messages are reused.

The real rclone regression uses SYNC with a deletion limit of zero and an extra
destination file introduced after preview. All three source modes and both
protection modes must fail safely, then survive an injected pause-write error
and restart without another launch or loss of retained data. Plaintext fixtures
reject keyring access. The existing remote-authority cases protect audit fix 1.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-atomic-quick'
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q --no-cov --basetemp=target/pytest-atomic-real tests/test_schedule_atomicity_integration.py tests/test_scheduling_integration.py tests/test_schedule_authority_integration.py tests/test_phase10_native.py tests/test_schedule_authority_native.py tests/test_ui_errors.py --tb=short
git diff --check
```

The ordinary-host quick gate passed **2,132 fast tests** (67.35 seconds), including
24 atomicity/ownership/crash regressions. Ruff lint/format, strict Pyright, rclone
policy, validation/compilation of **805 German messages** and Bandit passed
(zero medium/high; 14 low). The real/native selection passed **92 cases**
(802.80 seconds), including the six new SYNC/storage-failure source/protection
pairs, existing scheduler and remote-authority regressions, and native EN/DE
editing/status/reapproval. `git diff --check` passed.

Full coverage/dependency audit, a fresh package, physical NVDA/JAWS/scaling/
high-contrast, live cloud accounts and actual Windows login acceptance were not
run. Audit problems 3–5 remain outside this correction.

## Scheduled remote authority

The 2026-10-28 correction covers explicit approval, nested remote retargets through
btClone/external rclone plus Reload, source/backup dependency changes, changes
after preview, restart with changed/unchanged revisions, access-token renewal,
unrelated edits, changed grants, timing-only Save and explicit reapproval. Unit
tests additionally cover legacy plans, failed approval saves, CAS conflicts with active claims,
bounded evidence and invalid persisted revisions. The native EN/DE warning is
labelled/selectable and re-enablement is deliberate. Plaintext still fails tests
if it accesses keyring. No production config/cloud data or Windows settings are used.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/review-uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-authority-final-save'
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q --no-cov --basetemp=target/pytest-authority-real tests/test_schedule_authority_integration.py tests/test_scheduling_integration.py tests/test_phase10_native.py tests/test_schedule_ui_guards.py --tb=short
uv run --locked pytest -q --no-cov --basetemp=target/pytest-authority-save-real tests/test_schedule_authority_integration.py::test_changed_targets_never_bootstrap_or_reuse_preview_authority tests/test_schedule_authority_integration.py::test_verified_renewals_survive_restart_but_new_grants_require_reapproval tests/test_schedule_authority_native.py tests/test_ui_errors.py --tb=short
git diff --check
```

The final ordinary-host quick gate passed **2,108 fast tests** (62.22 seconds),
Ruff lint/format, strict Pyright, rclone policy, validation/compilation of **805
German messages**, and Bandit (zero medium/high; 14 low). The initial quick run
stopped on the existing German connection-terminology rule; the new translation
was corrected and all final checks passed. The real scheduling/native selection
passed **82 cases** (719.94 seconds), including all three sources and both
protection modes. After adding the timing-only Save guard, the focused final
selection passed **13 cases** (55.39 seconds), covering restart/review/Save,
verified renewal through completion and restart, changed grants, reapproval,
native EN/DE checkbox reset and selectable errors. `git diff --check` passed.

These are bounded development checks. Full coverage/dependency audit, a fresh portable package,
physical NVDA/JAWS/scaling/high-contrast, live cloud accounts and actual Windows
login acceptance are not established. Audit problems 2–5 are not corrected here.

## Conditional overview guidance

The 2026-10-28 follow-up hides the generic dependency hint until discovery reports
unselected/missing rclone or missing WinFsp. Native EN/DE regressions cover every
pair of dependency states, initial checking, immediate updates on rclone selection,
missing WinFsp after selection, focus, silent updates and no blank placeholder.
Specific invalid/failed statuses remain independent of the setup hint.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-overview-guidance-host'
uv run --locked python scripts/check.py --quick --tests tests/test_ui_layout.py tests/test_native.py
git diff --check
```

The ordinary-host quick gate passed **2,087 fast tests and all 21 selected native
cases** (24.24 seconds), Ruff lint/format, strict Pyright, rclone policy, checks
and compilation of **804 German messages**, and Bandit (zero medium/high; 14 low).
`git diff --check` passed. Evidence: `target/overview-guidance-host-check.log`.
Full coverage/dependency audit, fresh packaging and physical NVDA/JAWS/scaling/
high-contrast acceptance were not rerun.
No security or credential policy changes; existing English/German messages are
reused and catalogs re-extracted, checked and compiled. Phase 10 remains
**Implementation complete — acceptance pending**.

## Selectable overview information

The 2026-10-28 change uses one labelled native read-only multiline field for
overview information, preserving selection bounds and focus during updates.
English/German regressions cover the native label/name, read-only state,
selection, configuration updates, silent unchanged rendering, details dialog
and focus restoration. WinFsp text tests cover every dependency state and retain
failure evidence while removing the mounting-not-tested notice.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-overview-host'
uv run --locked python scripts/check.py --quick --tests tests/test_dependency_text.py tests/test_ui_layout.py tests/test_native.py tests/test_config_native.py
git diff --check
```

The ordinary-host quick gate passed **2,087 fast tests** and all **33 selected
cases** (59.91 seconds), including real native dependency discovery/selection,
configuration/protection workflows and focus checks in both languages. Ruff
lint/format, strict Pyright, rclone policy, validation/compilation of **804 German
messages**, and Bandit passed (zero medium/high findings; 14 low). Evidence:
`target/overview-host-check.log`. `git diff --check` passed. The first restricted
focused run was stopped after native failures and a stall; it is not acceptance
evidence. The ordinary-host run above completed the same selection plus the
configuration cases successfully.

Full coverage/dependency audit, a fresh package, physical NVDA/JAWS and
scaling/high contrast were not rerun. No security or credential policy changes.
Phase 10 remains **Implementation complete — acceptance pending**.

## Contextual schedule information

The 2026-10-27 schedule-editor change limits trigger explanations to the current
selection and shows the applicable automatic/manual execution guidance. Native
regressions cover all four initial triggers, both checkbox states and EN/DE,
choice/checkbox event bindings, removal of unrelated text, read-only labelled
controls, focus preservation and no save caused by changing the selection.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-schedule-information-focused'
uv run --locked pytest -q --no-cov tests/test_phase10_native.py::test_schedule_information_follows_selection tests/test_phase10_native.py::test_schedule_form_native_labels_validation_cancel_and_pending tests/test_phase10_native.py::test_missing_predecessor_is_not_replaced_by_first_available_profile
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-schedule-information-quick'
uv run --locked python scripts/check.py --quick --tests tests/test_phase10_native.py
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-schedule-information-host'
uv run --locked python scripts/check.py --quick --tests tests/test_phase10_native.py
git diff --check
```

The focused native selection passed **20 cases**. Babel extraction/update and
compilation validated **804 active German messages**, with neutral German wording.
The restricted quick run passed 2,001 fast tests but failed 76 existing Windows
file/link/process-access cases. The same gate with ordinary local host rights
passed **2,077 fast tests and all 22 selected native/integration cases**, including
real transfers with explicit-path/plaintext and managed-private/encrypted sources.
Ruff lint/format, strict Pyright, rclone policy, catalog checks and Bandit
(zero medium/high findings) passed. `git diff --check` passed. Evidence:
`target/schedule-information-check.log` and
`target/schedule-information-host-check.log`.
Full coverage/dependency audit, package rebuilding and physical NVDA/JAWS,
scaling/high-contrast checks were not rerun. Phase 10 remains
**Implementation complete — acceptance pending**.

## Local Windows schedule time

The 2026-10-27 change removes the native zone field and uses read-only Windows
dynamic/yearly rules for daily HH:MM. Regression cases cover gaps/folds, northern
and southern DST, fractional offsets, year boundaries, disabled DST/fixed rules,
API failures without UTC fallback, legacy migration, changed-zone rebasing and
restart deduplication. Real daily copies cover all three source modes and both
protection modes with unchanged config bytes; plaintext fixtures forbid keyring.
Native EN/DE tests check labels, removed controls, validation, disabling, pending
Save and real worker dispatch. Windows timezone settings are never modified.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-local-windows-schedule-host'
uv run --locked python scripts/check.py --quick --tests tests/test_windows_clock.py tests/test_phase10_native.py tests/test_scheduling_integration.py::test_real_daily_windows_time_and_restart
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-local-windows-schedule-final'
uv run --locked python scripts/check.py --quick
git diff --check
```

The initial restricted run could not create pytest's default temporary folder;
using a repository basetemp resolved that issue. The restricted quick run then
passed 1,996 fast tests but failed 76 existing Windows access/link/process cases.
The ordinary-host rerun passed 2,072 fast tests and all **23 selected cases**.
The final quick gate, including the last migration/error regressions, passed
**2,077 fast tests**, Ruff lint/format, strict Pyright (zero errors/warnings),
rclone policy and validation/compilation of **798 active German messages**.
Bandit reports zero medium/high findings (14 low). `git diff --check` passed.
Evidence: `target/local-windows-schedule-quality.log`,
`target/local-windows-schedule-host.log`, `target/local-windows-schedule-final.log`.
Full coverage/dependency audit, package rebuilding and physical NVDA/JAWS,
scaling/high-contrast acceptance are separate and were not rerun for this fix.
Phase 10 remains **Implementation complete — acceptance pending**.

## Neutral German schedule wording

The 2026-10-27 wording correction removes informal direct address from the German
schedule information, input validation and missing/circular-predecessor guidance.
The source message IDs and POT remain unchanged. Catalog validation checks
extraction drift, missing/fuzzy entries and placeholders; compilation updates
the generated runtime MO. Native controls and security behavior are unchanged.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-schedule-wording-host'
uv run --locked python scripts/check.py --quick --tests tests/test_phase10_native.py::test_schedule_form_native_labels_validation_cancel_and_pending tests/test_phase10_native.py::test_missing_predecessor_is_not_replaced_by_first_available_profile
uv run --locked pytest -q --no-cov tests/test_localization.py tests/test_phase10_native.py::test_schedule_form_native_labels_validation_cancel_and_pending tests/test_phase10_native.py::test_missing_predecessor_is_not_replaced_by_first_available_profile
git diff --check
```

The local host quick gate passed **2,051 fast tests and all four selected native
EN/DE cases**, Ruff lint/format, strict Pyright, rclone policy, validation and
compilation of **798** active German messages and Bandit (zero medium/high).
The initial restricted run failed 76 Windows file/link/process-access cases;
the same selection passed with ordinary local host rights. Evidence:
`target/schedule-wording-check.log` and `target/schedule-wording-host-check.log`.
The separate focused localization/native selection passed all **19 tests**.
Full coverage/dependency audit, packaging and physical NVDA/JAWS acceptance were
not rerun for this text-only correction. Phase 10 remains
**Implementation complete — acceptance pending**.

## Desktop and recovery help removal

The 2026-10-27 focused removal deletes the separate Help entry, event binding,
dialog and its three English/German messages, including obsolete PO copies.
The existing native EN/DE desktop regression checks the remaining Help menu and
continues to cover tray restoration, preferences and safe window lifetime.
Its Tools expectation also reflects the already removed maintenance commands.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-remove-desktop-help-host'
uv run --locked python scripts/check.py --quick --tests tests/test_desktop_native.py tests/test_native.py
git diff --check
```

The local host run passed **2,051 fast tests and all 11 selected native tests**,
Ruff lint/format, strict Pyright, rclone policy, validation/compilation of all
**798** active German messages and Bandit (zero medium/high findings).
`git diff --check` passed after normalizing catalog final newlines.
Evidence: `target/remove-desktop-help-host-check.log`. The initial restricted
run encountered 76 sandbox file-access/link failures; its static checks passed,
and the complete same selection then passed with ordinary local host rights.

No configuration, credential, mount or recovery-service behavior changes.
Packaging, the full coverage/dependency-audit gate and physical NVDA/JAWS checks
are not rerun for this removal. Phase 10 remains
**Implementation complete — acceptance pending**.

## Dependency detection only

The 2026-10-27 focused change removes all product rclone/WinFsp installation,
update/maintenance/rollback actions and installer helpers. The scope is detection,
validation, selection of an existing rclone, native file browsing and rechecking.
Legacy installation records are read-only discovery hints. Regression tests cover
multiple actual executables, selection/restart, invalid/missing candidates,
file-picker cancellation and focus in English/German, unknown legacy installer
runs/staging preservation, fresh startup without installation databases, removed
CLI helper flags, unchanged boot observation and configuration workflows.
The native tests inject only file-picker choices and keep the actual worker,
settings, file validation and external rclone. No dependency installer is run.

Commands:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-dependency-host-final'
uv run --locked python scripts/check.py --quick --tests tests/test_dependencies.py tests/test_services.py tests/test_native.py tests/test_ui_layout.py tests/test_entrypoint.py tests/test_install_journal.py tests/test_logon.py tests/test_config_native.py
uv run --locked python scripts/package.py --output-dir "$PWD/dist/dependency-detection-20261027"
uv run --locked python scripts/package.py --check-only "$PWD/dist/dependency-detection-20261027/btClone"
uv run --locked python scripts/verify_config_package.py --package "$PWD/dist/dependency-detection-20261027/btClone"
git diff --check
```

The final quick stage passed **2,051 fast tests**, Ruff lint/format, strict Pyright,
compatibility policy and validation/compilation of **801** active German messages.
All **57 selected cases passed** (106.32 seconds), including
real rclone/WinFsp, both-language native selection and configuration/protection
flows, restart and legacy-evidence preservation. Bandit reported zero medium/high
findings (14 low). A final Ruff lint/format and catalog check also passed after
a test-format-only cleanup.
An initial quick run exposed two outdated package-fixture file-count expectations:
removing the installation-source manifest reduces those counts by one. Corrected
expectations preserve all package resource, hash and forbidden-payload checks.
The initial restricted run was stopped after sandbox file-access/hardlink failures;
actual Windows checks use local host rights and disposable repository test paths.

A fresh **1,990-file onedir and verified portable ZIP** was built without `--smoke`.
Separate targeted package checks passed English/German startup/discovery with an
empty PATH, no new installation database or staging, no installer Activity, and
module-archive inspection: all 17 removed installer/developer-fixture modules are
absent while the encrypted password helper and boot-observation module remain.
No installer/source manifest is included. The unchanged
`verify_config_package.py` also passed with real rclone 1.75.2: four plaintext and
four encrypted starts, four metadata probes and four identity restarts, private
helper delivery and cross-identity routing, rejection of a deleted credential,
and the unlock-secret disk scan. Only this run's isolated credential references
were created and cleaned. Evidence:
`target/dependency-detection-check-final.log`,
`target/dependency-detection-package.log`,
`target/dependency-detection-package-smoke.json`,
`target/dependency-detection-package-config.log`,
`target/phase3-package-3b91719f-3e93-4c6a-b005-ef23fdae6231/package-config-evidence.json` and
`dist/dependency-detection-20261027/package-evidence.json`.

The unchanged full coverage/dependency-audit gate, full packaged release probes,
physical NVDA/JAWS, scaling/high contrast, actual Windows login and clean-machine
portable acceptance were not rerun for this focused removal. Historical installer/
UAC/driver/reboot acceptance is outside the revised product scope. Phase 10 remains
**Implementation complete — acceptance pending**. No commit or publication.

## Unattended schedule execution

The 2026-10-27 focused change replaces additions-only consent with automatic
COPY/MOVE/SYNC execution of the exact saved profile. Regression cases cover
overwrites, source removal and destination deletion, continued enabled state,
restart without replay, legacy consent, modal deferral, error pausing, deletion
limits, absent consent, source/profile conflicts, protection conversion and
missing credentials. Native EN/DE checks cover the checkbox label, accessible
name, mnemonic uniqueness, saved value, worker execution and focus preservation.

Commands (the local cache/temp paths keep test artifacts in the repository):

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'target/uv-cache'
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-schedule-quality'
uv run --locked python scripts/check.py --quick --tests tests/test_scheduling_integration.py tests/test_phase10_native.py tests/test_transfer_mounts.py
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-schedule-final-quick'
uv run --locked python scripts/check.py --quick
$env:PYTEST_ADDOPTS = '--basetemp=target/pytest-schedule-final-integration'
uv run --locked pytest -q --no-cov tests/test_scheduling_integration.py tests/test_phase10_native.py tests/test_transfer_mounts.py
git diff --check
```

The final quick run passed **2,162 fast tests**, Ruff lint/format, strict Pyright,
rclone policy, all **838** catalog messages and MO compilation, and Bandit with
zero medium/high findings. An earlier focused run passed 101 scheduler/UI-guard
cases. The corrected real deletion-limit and modal-deferral cases also passed
in isolation (two tests). The initial combined run stopped after 39 selected
passes and one deletion-limit test-setup failure: the extra destination file
was created before preview and was correctly rejected by the preview limit.
The revised case creates it after preview to verify the real child's limit.
The final selected run passed **41 tests in 392.29 seconds**, including the full
real source/protection COPY/MOVE/SYNC matrix, error and deferral cases, six native
EN/DE cases and the four unchanged manual mount-consent regressions. Evidence:
`target/schedule-final-quick.log` and `target/schedule-final-integration.log`.
Initial sandbox-only attempts could not use uv's default cache/temp locations
or validate the real external executable; successful local checks ran outside
that sandbox with disposable test configurations and credential namespaces.
Full coverage/dependency audit, a rebuilt package, physical NVDA/JAWS,
scaling/high contrast, actual login and live-account checks were not rerun for
this focused change. Historical full-gate/package evidence predates it. Phase 10
remains **Implementation complete — acceptance pending**.

## Phase 10 scheduling and maintenance

Use the locked CPython 3.15.2 / wxPython 4.3.2 environment. Public production
services prepare all disposable sources, profiles and schedules; package probes
start the ordinary executable, without scheduler verification switches.

```powershell
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q tests/test_scheduling.py tests/test_scheduler_service.py tests/test_schedule_ui_guards.py tests/test_notification_settings.py tests/test_dependency_maintenance.py tests/test_maintenance_ui.py tests/test_vfs_diagnostics.py tests/test_logon.py tests/test_preview_release_faults.py
uv run --locked pytest -q tests/test_scheduling_integration.py tests/test_dependency_maintenance_integration.py tests/test_phase10_vfs_integration.py tests/test_phase10_native.py tests/test_maintenance_native.py
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir "dist/phase10-1.0.0rc1-final"
uv run --locked python scripts/verify_scheduling_package.py --package "dist/phase10-1.0.0rc1-final/btClone"
uv build --no-sources
git diff --check
```

The final standalone verifier is for rechecking retained packages; `--smoke`
already includes it. It covers the full source/protection matrix with both
languages, actual additions, restart without replay, native schedule status/history
and unchanged configuration bytes. Existing config/helper/desktop/transfer probes
remain. Runtime tzdata resources are included. Reviewed maintenance uses the
existing disposable 1.75.1/1.75.2 archives, never production program directories.
VFS cases observe real pending uploads and verify blocked/clear metadata actions.
Native processes run sequentially. Exact current results and separate physical
screen-reader/login/clean-machine release gates: [Phase 10](../PHASE10_VALIDATION.md).

## Stable dependency refresh

The authorized 2026-10-26 refresh covers runtime, development, isolated build
backend and external dependency offers. All 103 external lock records were
compared against PyPI's current stable release metadata; all now match. The
installed-environment `uv pip list --outdated --format json` returned `[]`.
Prereleases were excluded, including HTTPX 1.0 development releases and
Python 3.16 alphas. wxPython 4.3.2, PyInstaller 6.22.3, cryptography 50.0.2 and
uv 0.13.5 were already current. The isolated build backend is now pinned to
Hatchling 1.32.4, replacing the unbounded build requirement.

| Locked distribution | Before | After |
|---|---|---|
| certifi | 2026.10.19 | 2026.10.23 |
| chardet | 7.6.0 | 7.7.0 |
| coverage | 7.16.2 | 7.17.0 |
| distlib | 0.4.3 | 0.4.4 |
| filelock | 4.2.1 | 4.2.4 |
| hypothesis | 6.169.0 | 6.170.12 |
| jsonpointer | 3.2.1 | 3.6 |
| more-itertools | 11.1.0 | 11.2.1 |
| msgpack | 1.2.3 | 1.2.4 |
| paramiko | 5.0.0 | 5.1.0 |
| pip | 26.2.1 | 26.2.2 |
| platformdirs | 4.13.0 | 4.13.5 |
| pluggy | 1.6.0 | 1.7.0 |
| pycparser | 3.11 | 3.12 |
| pyinstaller-hooks-contrib | 2026.8 | 2026.9 |
| pytest-mock | 3.16.0 | 3.17.0 |
| python-dateutil | 2.9.0.post0 | 3.0.0 |
| python-discovery | 1.6.2 | 1.6.4 |
| ruff | 0.17.0 | 0.17.2 |
| setuptools | 84.1.0 | 84.2.1 |
| types-pywin32 | 312.0.0.20261006 | 312.0.0.20261024 |
| virtualenv | 21.14.10 | 21.14.13 |

The [Python 3.15.2 security release](https://www.python.org/downloads/release/python-3152/)
replaces the 3.15.0 repository pin and the previously used 3.15.1 interpreter.
Because uv's download catalog did not yet contain 3.15.2, the official Python
install manager 26.3 verified its signed release index and extracted the x64
runtime into a new independent directory. It did not replace the existing
Python installation or register new global aliases. Actual verification runtime
is CPython 3.15.2 x64, wxPython 4.3.2/wxWidgets 3.3.4, OpenSSL 3.5.9 and
SQLite 3.53.4. Ordinary `uv run --locked` now selects the matching project venv
without a persistent interpreter override.

Executed setup, resolution and independent checks (PowerShell, repository root):

```powershell
py install --target "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.2" 3.15.2-64
$env:UV_PYTHON = "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.2/python.exe"
$env:UV_PYTHON_DOWNLOADS = 'never'
uv lock --upgrade
uv sync --locked
Remove-Item Env:UV_PYTHON
uv lock --check
uv pip check
uv pip list --outdated --format json
uv run --locked pip-audit --skip-editable --format json --output target/dependency-refresh-audit-2026-10-26.json
Set-Content -LiteralPath target/dependency-build-requirements-2026-10-26.txt -Value 'hatchling==1.32.4' -Encoding utf8
uv run --locked pip-audit --requirement target/dependency-build-requirements-2026-10-26.txt --format json --output target/dependency-build-audit-2026-10-26.json
uv build --no-sources --out-dir dist/dependencies-2026-10-26-python-distributions
uv run --locked python scripts/verify_dependency_sources.py --download-dir target/dependency-review-1.75.2-2.1.25156
```

The audit reports zero known vulnerabilities across 100 audited external
distributions; the editable application is explicitly skipped. `uv pip check`
finds all 101 installed distributions compatible. Lock consistency, the isolated
sdist/wheel build and both official artifact download/hash/trust checks passed.
The separate isolated-backend audit also reports zero known vulnerabilities:
Hatchling 1.32.4, pathspec 1.1.1, pluggy 1.7.0, tomlkit 0.15.2 and
trove-classifiers 2026.9.21.13. These five resolved build requirements are
audited separately from the project's installed environment.
The closing outdated-package check found jsonpointer 3.6, newer than the 3.5
available during the first resolution. A targeted lock refresh updates that one
record without changing application dependencies. Real JSON Pointer escape/
array lookup, mutation, missing/out-of-range rejection and JSON Schema format
validation passed. The renewed installed-environment audit reports zero known
vulnerabilities in `target/dependency-refresh-audit-2026-10-26-final.json`.
The long full run below used jsonpointer 3.5; the final isolated-build/package
evidence is regenerated against the final 3.6 lock. This is a development-tool
transitive dependency; no application module imports it.
Local before/after inventory and audit evidence live under target with the
`dependency-inventory-2026-10-26-*` and `dependency-refresh-audit-2026-10-26`
names. These checks do not substitute for the full regression/package results.

A disposable toolchain experiment also passed real cross-process FileLock
contention and reacquisition with filelock 4.2.4. Running virtualenv 21.14.13
with `--no-download --no-periodic-update --app-data <private-cache> --python
<project-python> <disposable-environment>` produced an independent CPython
3.15.2 environment whose interpreter imported seeded pip 26.2.2. Evidence is
`target/dependency-toolchain-smoke-2026-10-26.json`.

The installed external rclone binary reports 1.75.2 amd64, despite its older
WinGet directory name, and the installed WinFsp x64 DLL reports 2.1.25156.0.
These match the current stable [rclone release](https://rclone.org/downloads/)
and [WinFsp release](https://github.com/winfsp/winfsp/releases/tag/v2.1);
no reinstall, update, PATH change or elevation was needed.
The missing-dependency rclone offer now selects 1.75.2. Its official ZIP has
31,634,900 bytes and SHA-256
`8a9db2bad1dc79a65b3348fd857069598e2aab7cf4d118b77b1df23055aff818`.
Git's GPG verified the upstream clearsigned SHA256SUMS using the independently
checked [official release-signing fingerprint](https://rclone.org/release_signing/)
`FBF737ECE9F8AB18604BD2AC93935E02FF3B54FA`; the ZIP digest and six-member allowlist
were checked before refreshing the manifest. WinFsp's offer/hash stay unchanged,
and its downloaded MSI passed the existing Windows publisher/trust validation.
Neither installer was executed. Old caches are retained; default integration
fixtures now select a cache named for both approved versions, retaining the
explicit `BTCLONE_REVIEW_DIR` override. Real extraction checks derive the expected
version from the approved offer rather than a stale test constant. Retained-write
upgrade regressions separately retain the signed/reviewed historical 1.75.1 ZIP
and require a genuinely different version/hash before exercising in-place
replacement with 1.75.2 in both protection modes and journal schemas. That fixture
defaults to `target/phase2-review/rclone.zip`; `BTCLONE_PREVIOUS_RCLONE_ZIP` can
select another copy with the same pinned hash. Missing historical bytes skip
those four cases explicitly. An initial full run was interrupted during the
early configuration cases to separate this historical fixture before validation.

```powershell
uv run --locked pytest -q --no-cov tests/test_install_manifest.py tests/test_installations.py::test_reviewed_rclone_real_extract_probe_commit_and_restart tests/test_mount_recovery_identity.py::test_real_in_place_rclone_update_resumes_retained_writes
uv run --locked pytest -q --no-cov tests/test_remote_connections.py -k '(sftp and EXPLICIT_PATH) or untrusted_https'
uv run --locked bandit -r src -ll
uv run --locked python scripts/package.py --output-dir dist/dependency-refresh-2026-10-26-build
uv run --locked python scripts/package.py --check-only dist/dependency-refresh-2026-10-26-build/btClone
```

The focused selection passed all 14 cases in 132.94 seconds: nine malformed
policy rejections, actual current-archive installation/probe/journal restart,
and four real retained-write upgrades across protection modes/journal schemas.
The additional six SFTP/TLS cases passed in 66.49 seconds (20 deselected):
real password/key authentication, incorrect credentials, changed host trust and
untrusted HTTPS certificate rejection in both protection modes. Paramiko 5.1.0
therefore works with the disposable protocol servers; this establishes no live
provider-account acceptance. Independent Bandit passed with zero medium/high
findings (15 low); nothing is suppressed.
The initial standalone build and independent check-only command passed with
1,990 files, a matching Python 3.15.2/lock manifest, SBOM/license notices and a
verified portable ZIP. This initial build deliberately records zero GUI smoke
runs; package GUI verification must run separately from the full suite's native
focus tests.

The unchanged full command `uv run --locked python scripts/check.py` completed
its pytest stage with **3,179 passed, nine failed and nine skipped in 11,270.16
seconds (3:07:50)**. Its early Ruff/format, strict Pyright, policy and catalog
stages passed. The script stopped after pytest; subsequent full-script coverage,
Bandit and audit stages were not run. The independent security results above
remain separate. Final diagnostics and coverage console output are retained in
`target/dependency-full-gate-tail-2026-10-26.log`; its early console portion is
not captured. The nine skips are native symlink cases requiring unavailable
Windows privilege 1314 (one direct-use case and eight storage-leaf cases).

Three native failures were timeouts: German preferences arrow-navigation
(10-second modal driver) and both token/path encrypted-default transfer
completion cases (eight-second fixture worker wait during profile setup).
All three passed unchanged under the same coverage instrumentation in a fresh
isolated process: **three passed in 68.26 seconds**. Separate coverage storage
preserves the full report. No timeout, assertion, focus rule or production
behavior was changed; the full-run timing failures remain unclosed acceptance
evidence rather than a demonstrated dependency incompatibility.

```powershell
$env:COVERAGE_FILE = (Join-Path (Get-Location) 'target/dependency-native-investigation.coverage')
uv run --locked pytest -q --cov --cov-report=term --cov-report=json:target/dependency-native-investigation-coverage.json 'tests/test_preferences_native.py::test_notebook_arrow_navigation_keeps_tab_header_focus[de]' 'tests/test_transfer_completion_native.py::test_real_preview_reconciles_renewal_and_requires_review_for_changed_paths[token-rclone_default-encrypted-de]' 'tests/test_transfer_completion_native.py::test_real_preview_reconciles_renewal_and_requires_review_for_changed_paths[path-rclone_default-encrypted-de]'
Remove-Item Env:COVERAGE_FILE
uv run --locked python scripts/check_coverage.py
uv run --locked pytest -q --no-cov -rs tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change
uv run --locked pytest -q --no-cov tests/test_transfer_overlap_integration.py tests/test_transfer_failures.py
uv run --locked python scripts/check.py --quick
```

The six WebDAV failures already rejected every unsafe save/preview before
launch, but asserted an empty history. Existing services intentionally retain
safe preparation failures, as covered by the failure-history regressions. The
overlap test now verifies the exact failed profile, issue, preview flag,
completion, absent child exit code, empty path-bearing fields and unchanged
older history. Its final profile-edit scenario expects the existing immutable
review guard's `transfer_review` refusal and explicitly forbids a child launch.
No production guard or service changed. An intermediate focused run was stopped
after exposing that second stale review expectation. The corrected six-mode
WebDAV matrix and existing failure-history tests passed **23 cases in 206.95
seconds**. This also exercises actual safe sibling copy/sync and exact readback.
The quick gate at that point passed all **1,974 fast tests**, Ruff/format (452 files),
strict Pyright, policy, all 782 catalog checks/compilation and Bandit (zero
medium/high, 15 low). The WebDAV corrections do not retroactively make the
original full run pass.

Independent validation of the full report measures **11,318/11,834 lines
(95.64%) overall**, but fails the per-module 95% requirement for
`infrastructure/preview_catalog.py` (170/191, 89.01%) and
`infrastructure/preview_report.py` (40/43, 93.02%). These production modules are
unchanged by this refresh. The report is retained as `target/coverage.json`
and `coverage.xml`; quick/isolated runs do not replace it. No threshold or
coverage inventory is weakened. A successful full gate and resolution of
these coverage gaps remain open.

```powershell
uv lock --upgrade-package jsonpointer
uv sync --locked
uv run --locked pip-audit --skip-editable --format json --output target/dependency-refresh-audit-2026-10-26-final.json
uv run --locked python scripts/check.py --quick
uv run --locked pytest -q --no-cov tests/test_transfer_package.py
uv run --locked python scripts/package.py --smoke --output-dir dist/dependency-refresh-2026-10-26-verified
uv run --locked python scripts/package.py --check-only dist/dependency-refresh-2026-10-26-verified/btClone
```

The first jsonpointer-3.6 package passed build/start/catalog/configuration/
desktop stages but its transfer driver queried an invalid sibling handle
immediately after detecting the label (GetClassName, Windows error 1400).
`transfer_table` now observes the label and its native sibling together through
the existing bounded wait. An absent sibling or an expired handle (1400 only)
requires a new observation; a wrong native class still fails label association,
and all other native errors propagate. No timeout extension, sleep, forced UI
state or production change is added. Six new regressions cover delayed label/
sibling construction, expiration during either sibling/class lookup, wrong
association, access denial and the existing construction deadline. All twelve
package-driver tests passed (0.46 seconds), and the final quick gate passed all
**1,980 fast tests** in 66.80 seconds plus the unchanged static/catalog/security
stages. The failed `dist/dependency-refresh-2026-10-26-jsonpointer36` output and
its incomplete marker are retained; the final package uses a fresh directory.

The final fresh Onedir and portable ZIP passed the complete package smoke and
independent check-only gate with **1,990 files**. Evidence includes two EN/DE
starts, three missing/corrupt-catalog recovery cases, four plaintext/four
encrypted starts, helper rejection/cross-identity delivery, four metadata probes
and four identity restarts. Both-mode desktop checks passed login-mount
activation, hidden restore, second-instance activation, exact payload and safe
Exit. All four packaged transfers passed native explicit review, exact readback
and durable history (EN/plain copy, DE/plain sync, EN/encrypted move and
DE/encrypted sync). Runtime, lock hash and embedded dependency-offer bytes match
the current source; no incomplete marker remains. External binaries are excluded.
`dist/dependency-refresh-2026-10-26-verified/package-evidence.json` links all detailed
configuration/desktop/transfer evidence. These successful package checks do not
close the full-suite timing/coverage items above or constitute release acceptance.
The earlier `dist/dependency-refresh-2026-10-26-final` smoke also passed but
describes the preceding jsonpointer-3.5 lock; it is retained as earlier evidence.

No application UI or gettext messages changed. Fresh physical NVDA/JAWS,
scaling/high contrast, fresh-login, clean-machine installation and live-cloud
acceptance remain separate. Phase 9 remains Implementation complete — acceptance
pending; Phase 10 is not started.

## Development/build dependency security updates

Review problem 6 (2026-10-26) upgrades filelock 4.1.1 to 4.2.1,
setuptools 84.0.0 to 84.1.0 and virtualenv 21.14.9 to 21.14.10. Resolver
constraints keep future resolutions above those security floors. These packages
enter through the development/build toolchain (pre-commit, python-discovery,
virtualenv and PyInstaller); the audit findings do not by themselves establish
an exploitable GUI workflow. No audit finding is ignored or suppressed.

Upstream patched-version references:
[filelock Windows SQLite side files](https://github.com/tox-dev/filelock/security/advisories/GHSA-9vhv-jxww-xfm5),
[setuptools wheel namespace paths](https://github.com/pypa/setuptools/security/advisories/GHSA-xmj3-9gf7-h52w),
[virtualenv temporary seed links](https://github.com/pypa/virtualenv/security/advisories/GHSA-4f8h-vr72-p32c).
The filelock update also covers the other five filelock findings in the original
audit. The earlier virtualenv and certifi security constraints remain effective.

The initial package smoke built successfully and passed EN/DE startup, catalog
fallback, configuration/helper and desktop/mount checks, then timed out waiting
for a transfer result. Its isolated history retained a successful REVIEW with no
error or mutating run. The driver did not wait for the asynchronous preview list
to enable Start; an early native click can be ignored while disabled.
`verify_transfer_package.start_review` now uses the existing
bounded `wait_for` to require the native enabled state before clicking. No sleep,
retry, forced enablement, test timeout extension or production change is added.
The second package run completed the formerly blocked transfer, then exposed
another driver construction race in the German case: the dialog window existed
before its native Edit child, causing StopIteration. Both summary lookup and
Start lookup now wait for actual native controls, and dialog discovery requires
the review to be visible. Six regressions cover delayed
summary creation, summary timeout, two Start captions, disabled Start and
missing Start; unavailable controls never produce a click. The failed builds
and their build.incomplete markers remain in
`dist/security-dependencies-2026-10-26` and
`dist/security-dependencies-2026-10-26-verified`.

Executed locked-environment commands (PowerShell, repository root):

```powershell
$env:UV_PYTHON = (Resolve-Path .venv/Scripts/python.exe).Path
$env:UV_PYTHON_DOWNLOADS = 'never'
uv sync --locked
uv lock --check
uv run --locked pip-audit --skip-editable --format json --output target/security-dependencies-2026-10-26.json
uv run --locked python scripts/check.py --quick --tests tests/test_entrypoint.py
uv run --locked python scripts/package.py --smoke --output-dir dist/security-dependencies-2026-10-26-final
uv run --locked python scripts/package.py --check-only dist/security-dependencies-2026-10-26-final/btClone
```

Package output must be new; choose another fresh directory for a later rerun.

The explicit interpreter selection records a host limitation, not a runtime-pin
change: the installed interpreter reports CPython 3.15.1 x64, while
`.python-version` remains 3.15.0. An initial ordinary uv resolution attempted a
3.15.0 download and failed to find its expected minor-version-link target.
Additional Python downloads were disabled for the successful commands above.

Results: 101 audited distributions, zero known vulnerabilities; lock consistency
passed; 1,974 fast tests and eight selected native startup cases passed. The
combined quick gate also passed Ruff lint/format, strict Pyright, rclone policy,
all 782 catalog messages/compilation and Bandit (zero medium/high findings,
15 low). A parsed before/after lockfile comparison confirmed that only the
three intended package records changed; all other runtime/build versions remain.

An additional isolated toolchain smoke used disposable directories under target.
A second interpreter timed out when the first held a real native FileLock, then
acquired it successfully after release. `python -I -m virtualenv --no-download
--no-periodic-update --app-data <private-test-cache> --python <project-python>
<new-test-environment>` created a working environment without package downloads;
its own interpreter successfully imported seeded pip 26.2.1. The local evidence
is `target/security-toolchain-smoke-2026-10-26.json`.

The final fresh `dist/security-dependencies-2026-10-26-final` build passed the
complete package smoke and the independent check-only command: 1,985 files,
two EN/DE starts and three corrupt/missing-catalog recovery cases. Packaged
configuration checks passed four plaintext/four encrypted starts, helper
rejection/cross-identity delivery and four remote metadata/identity-restart
probes. Desktop checks passed both-mode login-mount activation, restore, exact
write/readback and safe Exit. All four packaged transfer cases passed (both
languages and protection modes, covering copy, move and one-way sync), with
native explicit review, exact payload readback and durable history. The final
build manifest records all three patched versions and the current lock hash;
no incomplete marker remains. The portable candidate ZIP was created and
validated. `dist/security-dependencies-2026-10-26-final/package-evidence.json`
links the detailed disposable configuration, desktop and transfer evidence.

`git diff --check` passed. No full-suite/coverage or physical accessibility
acceptance is inferred from these focused and package checks.

These focused checks do not establish full-suite coverage, physical NVDA/JAWS,
fresh-login, clean-machine or live-cloud acceptance. Application logic, UI and
English/German strings are unchanged; Phase 9 acceptance remains pending.

## Last result per transfer profile

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_latest_integration.py tests/test_transfer_latest_native.py tests/test_transfer_failures_native.py tests/test_size_unit_native.py tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history tests/test_transfers_native.py::test_native_start_failure_refreshes_durable_history_without_f5
```

Fast regressions cover independent page/profile reads, clean last-run retention,
older failures/cancellations/interruptions, UUID-based profile rename/removal,
clock changes and in-place run updates. Corrupt results, missing indexes, excess
profiles and failed result reads must fail closed without losing completed
results. SQLite migration tests verify exact v1 payloads/private backups,
idempotent reopen, index-backed seeks and rollback on backup/deadline/index
failure; quota exhaustion preserves all backups. The three original controller
and clean-retention regressions failed before the correction.

The six real source/protection pairs create an actual completed rclone copy
and preparation failure, add explicitly test-only newer history records, then
verify paging, a v1 upgrade and service restart. Source/configuration bytes and
binding remain exact; plaintext fixtures prohibit keyring. Native EN/DE cases
verify old profile states/counters, selectable labeled error details, preserved
selection/focus, and the honest empty-record wording. Existing size preferences
must preserve independent latest results after Apply/OK. Existing real native
transfer cases cover worker delivery, review/start/cancel and launch failure.
No physical NVDA/JAWS, packaged/live-cloud, dependency-audit or full coverage/
release acceptance follows from this focused selection.

On 2026-10-26 the final documented combined quick command passed Ruff lint/
format, strict Pyright, rclone policy, 782-message catalog validation/compilation,
1,968 fast tests and all 23 selected cases (221.39 seconds for the selection).
The fast set includes 21 new regressions; selected cases include six new real
source/protection pairs, two new EN/DE native cases and 15 existing native cases.
Bandit reported zero medium/high findings (15 low), and `git diff --check` passed.
The initial combined command passed both test stages but failed Bandit B608 on
SQL assembled from constant parts. Rewriting both queries as static SQL removed
the finding without suppression; the identical complete quick command passed
again. Before the correction, all three initial controller/retention cases failed.
An earlier sandbox attempt could not create pytest temporary storage, and direct
Pyright invocation lacked the uv dependency-resolution context; the documented
uv checks outside the sandbox passed. Runtime was actual CPython 3.15.1 x64 and
wxPython 4.3.2, while the 3.15.0 pin remains unchanged. No fresh full gate/coverage,
dependency audit, package, physical NVDA/JAWS, fresh-login or live-cloud acceptance
is claimed. Phase 9 remains Implementation complete — acceptance pending.

## File property changes in transfer previews

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_metadata_integration.py tests/test_preview_integration.py tests/test_preview_metadata_native.py tests/test_preview_native.py tests/test_preview_table_native.py
```

Fast regressions cover modification-time and generic metadata events for
copy/sync/move, independent stdout/stderr ordering, duplicate events, ancestor
groups, file/action filtering, missing/invalid/conflicting sizes and separation
from copied content/backup sizes. Missing rows/evidence, wrong side/type and
malformed paths must refuse complete executable review. The new matched-file
test and the real default/plaintext timestamp test both failed before the
correction: each found an empty list incorrectly marked complete.

The real rclone matrix covers all three sources and both protection modes.
Copy and sync compare identical file contents with different timestamps. A
visible destination file-property row is required; dry-run preserves bytes and
timestamps, and only explicitly confirmed execution updates the timestamp.
Plaintext fixtures forbid keyring access. Original configuration bytes/binding,
source data and path-free durable history remain checked. Native EN/DE tests
cover property columns, item-specific selectable details, labels and retained
focus; the existing real review matrix covers search, expiry, refresh, Cancel
and explicit Start. Physical NVDA/JAWS, packaged/live-cloud acceptance and the
full release/coverage gate remain separate checks.

On 2026-10-26 the documented combined quick command passed Ruff lint/format,
strict Pyright, rclone policy, 782-message catalog validation/compilation,
1,947 fast tests and all 23 selected cases (391.61 seconds for the selection).
The fast set contains 30 new file-property regressions. The selection includes
all six new real timestamp source/protection pairs, six existing preview pairs,
two new EN/DE native property cases and nine existing native review/table cases.
An earlier focused run of the new fast cases, existing catalog tests and new
real timestamp matrix passed all 91 cases in 93.99 seconds. Before production
changes, the targeted fast and real default/plaintext regressions each failed
on `complete=True` with zero file-property rows. A prior sandbox-only attempt
could not create pytest temporary storage; that setup failure is not regression
evidence. Bandit reported zero medium/high findings (15 low); `git diff --check`
passed. Runtime was actual CPython 3.15.1 x64 and wxPython 4.3.2, while the 3.15.0
repository pin remains unchanged. No fresh full gate/coverage, dependency audit,
package, physical NVDA/JAWS or live-cloud acceptance is claimed. Phase 9 remains
Implementation complete — acceptance pending.

## Configuration journal capacity

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_storage_integration.py tests/test_config_metadata.py tests/test_config_recovery.py tests/test_remote_repository.py::test_real_v1_migration_preserves_bindings_backups_and_new_ids tests/test_ui_errors.py
```

Fast storage regressions reproduce the original 16-MiB overflow with complete
4,096-remote journal snapshots. Real SQLite capacity failures cover begin,
update, identity writes and finalization, with 1/4/64-KiB database pages. Reopen
checks require retained bindings, exact history/pending bytes, remote identities
and required credential references. Tight-capacity completion/abandonment must
reuse journal pages; failed archival must restore the exact pending record.

The real rclone matrix covers all three configuration sources and both protection
modes. Exhaustion at remote publication blocks the live write, preserves exact
file bytes, identity, credentials and candidate, and publishes recovery state.
Explicit reconciliation then archives the retained intent within the same quota
without replaying a file write. Archival can still need B-tree/index pages;
when these cannot fit, its failure must preserve exact readable pending/history
until capacity is available. A migration-capacity regression retains schema v1
and its private backup. Plaintext fixtures forbid keyring access.
Existing metadata, interrupted-write, migration and selectable EN/DE native
error cases cover the shared boundary. No UI/catalog or schema changes are
introduced. Full release coverage, packaged and physical NVDA/JAWS acceptance
remain separate; already oversized production state is not automatically repaired.

On 2026-10-26 the documented combined quick command passed Ruff lint/format,
strict Pyright, rclone policy, 781-message catalog validation/compilation,
1,917 fast tests and all 32 selected cases (86.73 seconds for the selection).
The fast set includes 17 new real-SQLite storage regressions; the selection
includes all six source/protection capacity cases, existing metadata/recovery
and v1 migration integration, plus seven native error cases with EN/DE delivery.
Bandit reported zero medium/high findings (15 low), and `git diff --check` passed.
Actual runtime was CPython 3.15.1 x64, SQLite 3.53.4 and wxPython 4.3.2; the
repository's 3.15.0 pin remains unchanged. No fresh full gate/coverage, dependency
audit, package, physical NVDA/JAWS, fresh-login or live-cloud acceptance is claimed.

Before the production change, the original large-journal regression failed at
17,092,608 committed bytes. The first new matrix run passed 17 cases and failed
four because its artificial quota equaled the current file length, leaving no
B-tree/index-page headroom. Corrected tests leave 64 KiB of bounded headroom while
still requiring actual `SQLITE_FULL` for the prospective large identity payload.
A separate zero-headroom regression proves failed archival preserves exact
readable recovery intent. Those initial failures are not acceptance evidence.

## Password-helper import isolation

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_password_helper_isolation.py tests/test_config_credentials.py tests/test_config_helpers.py tests/test_configurations.py tests/test_config_copy.py tests/test_transfers_integration.py::test_real_transfer_matrix tests/test_mount_native.py::test_native_mount_profile_worker_and_exit
```

The source helper must use the installed Python environment independently of the
configuration working directory. Harmless `btclone.py`, `btclone/`, `sqlite3.py`
and `sitecustomize.py` fixtures detect imports by an exact marker; unregistered
references fail silently without stdout/stderr. Separate subprocesses poison
`PYTHONPATH` and `PYTHONHOME`. The frozen-command test retains application
`--config-password` dispatch and Windows/Go quoting with Unicode/spaced paths.

Real RC and CLI reads preserve exact file bytes, identities and references in
all three source modes and both protection modes despite a shadow package in
the approved cwd. Encrypted cases rotate to a new generation under the same
attack directory; plaintext fixtures forbid helper and keyring access. Existing
pipe/refusal, wrong/missing credential, import/export, transfer and native mount
cases cover the shared launch policy and EN/DE delivery. Only isolated test
credentials and disposable files are used. Physical NVDA/JAWS, a fresh packaged
build, live cloud accounts and full release coverage remain separate checks.

Before the production correction, the four-case cwd subprocess regression
intentionally failed three cases (`btclone.py`, `btclone/`, `sqlite3.py`): each
executed its harmless marker code. The startup fixture already passed. These
failures establish the original defect and are not passing acceptance evidence.

On 2026-10-26 the documented combined quick command passed Ruff lint/format,
strict Pyright, rclone policy, 781-message catalog validation/compilation,
1,900 fast tests and all 48 selected cases (552.98 seconds for that selection).
The selection includes all 13 isolation cases, actual credential/pipe and
configuration copy/recovery operations, all six transfer pairs and all six
native mount source/protection pairs with English/German delivery. Bandit found
zero medium/high findings (15 low); `git diff --check` passed. Actual runtime was
CPython 3.15.1 x64 with wxPython 4.3.2; the 3.15.0 repository pin remains unchanged.
No fresh full gate/coverage, dependency audit, packaged, physical screen-reader,
fresh-login or live-cloud acceptance is claimed.

## Wrapped transfer namespace protection

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_namespace_integration.py "tests/test_transfer_config_target.py::test_linked_configuration_target_blocks_save_preview_and_execution[rclone_default-plaintext]"
uv run --locked pytest -q --no-cov tests/test_transfer_namespace_integration.py tests/test_ui_errors.py
uv run --locked pytest -q --no-cov --maxfail=1 tests/test_transfer_config_target.py tests/test_transfer_links_integration.py
```

Fast regressions reject extended/device/UNC spellings before filesystem
inspection, retain local-drive/component restrictions, check post-resolution
namespaces and stop an unsafe final process scan before Popen. Nested
alias/Crypt/chunker and local-remote cases cover source/destination roots hiding
approved/physical configuration paths, state and private storage.
An absolute wrapper suffix cannot hide a configured namespace during joining;
an ordinary configured drive root with a safe relative subdirectory stays usable.
The real rclone matrix covers all three sources and both protection modes:
reject Save, preview of an older persisted unsafe profile, and Start after a
dependency changes; retain safe terminal errors and preserve the source bytes,
UUID, protection and credential generation. An ordinary alias still copies a
real disposable payload afterward. Plaintext fixtures forbid keyring access.
Linked config and descendant-link regressions preserve the existing exclusions.
Native EN/DE error tests deliver an actual namespace rejection through the
existing selectable dialog and restore focus. No new UI/catalog strings or
database migration are required. Physical NVDA/JAWS, packaged/live-cloud checks
and the full release gate remain separate acceptance evidence.
The new protected-config alias regression fails as expected with the unchanged
`4dd089a` implementations loaded only in an isolated test process. An initial linked
config test also reproduced an obsolete no-history assertion with those baseline
implementations. The affected older tests now require retained terminal failures
and revoked review for changed profiles, preserving child-launch and exact-file
protection assertions.

On 2026-10-26 the final quick command passed Ruff lint/format, strict Pyright,
rclone policy, 781-message catalog validation/compilation, 1,899 fast tests,
seven selected real integration cases and Bandit (zero medium/high findings).
The seven cases repeat all six source/protection namespace pairs and the linked
default/plaintext configuration case after the final pre-join guard. Earlier,
the second command passed six real namespace and seven native cases; the third
passed all 18 linked-config/descendant-link cases before the final pre-join
hardening. The HEAD comparisons above intentionally failed and are not green
acceptance runs. `git diff --check` passed. Actual runtime was CPython 3.15.1 x64
with wxPython 4.3.2; the repository's 3.15.0 pin was not changed or re-established.
No fresh full gate/coverage, dependency audit, package, physical screen-reader
or live-cloud acceptance is claimed.

## Transfer configuration renewal

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_configuration_integration.py tests/test_transfer_completion_native.py tests/test_transfers_integration.py tests/test_transfer_text.py
```

Unit regressions verify complete source/destination/backup dependency capture,
same-source identity/protection/access and executable checks, token normalization,
readback races, pending transactions and non-persistent session evidence.
The real rclone matrix covers all three source modes and both protection modes:
access-token renewal, unrelated remote edits and changed refresh grants between
review and explicit execution. Native EN/DE cases change real same-mode files
at preview completion and verify review availability, non-failure history,
absence of spurious failure dialogs, rejection of changed paths and fresh retry.
Existing Copy/Move/Sync, deletion-limit, backup, cancellation, credential and
WebDAV/Crypt integration tests remain part of the affected selection. Physical
NVDA/JAWS, live-account renewal, packaging and the full release gate remain
separate. See [focused evidence](../TRANSFER_CONFIG_RENEWAL_VALIDATION.md).

## Reported-issue visibility for mount recovery

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_menu_native.py tests/test_mount_actions_native.py tests/test_mount_native.py tests/test_native.py
```

Resolve problem uses the same non-NONE observation issue as the selected-row
warning. Native EN/DE cases verify removal/restoration in both menus, original
order and caption, repeated fault/healthy transitions, missing observations,
empty selection and unavailable/busy/shutdown states. A reported issue keeps
the item visible even when temporarily disabled. Direct and stale event dispatch
cannot open the dialog without a current issue. Restoring the item preserves
its original handler, selectable guidance and focus. Real mount workflows cover
all six source/protection pairs; no-service composition hides the item too.
Physical screen readers, packaging and the full release gate remain separate.

## Selection-aware list context menus

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_remote_menu_native.py tests/test_remote_native.py tests/test_mount_menu_native.py tests/test_mount_native.py tests/test_transfers_native.py
```

Native English/German regressions cover selected rows, empty-space invocation,
empty lists and keyboard invocation with a focused but unselected row. Without
a selection, Remotes offers only Add and Reload; Mounts and transfer profiles
offer only Add; transfer history offers no row menu. Add/Reload retain existing
availability restrictions. Review and start precedes every other transfer-profile
context action, including when disabled; selected-row actions retain main-menu
enablement and dispatch. Mount runtime availability remains state-dependent.
Real disposable remote/mount/transfer workflows retain their existing protection
and source cases. Physical NVDA/JAWS, scaling/high contrast, rebuilt packaging
and the full release gate remain separate acceptance checks.

## Storage leaf and SQLite sidecar validation (R4)

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_storage_leaf.py tests/test_safety.py tests/test_storage_boundaries.py tests/test_configurations.py tests/test_config_credentials.py tests/test_config_helpers.py tests/test_transfer_config_target.py tests/test_operation_activity.py tests/test_operation_failure_delivery.py tests/test_ui_errors.py
```

The storage regressions inspect the main file and `-wal`, `-shm`, `-journal`
without following links, including dangling leaves. Real privilege-free junctions
cover all five stores and prove rejection before SQLite opens; hardlink and
current/rotated log cases preserve targets. Fault injection covers non-symlink
reparse metadata, denied/unavailable metadata and exclusion of following queries.
Ordinary files, absent sidecars and existing databases remain usable. Real file
symlink cases run when Windows permits creation; error 1314 is an explicit skip.
Native EN/DE cases deliver a real junction rejection through the existing
selectable error dialog. Configuration/credential/helper and R2/R3 cases retain
mode/source identity, plaintext without keyring and exact operation delivery.
The check is not an atomic namespace lock or a permission change. Physical
screen-reader, package and the unchanged full gate remain separate acceptance.
See [actual evidence](../STORAGE_LEAF_VALIDATION.md).

## Operation results and Activity persistence (R3)

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_operation_activity.py tests/test_operation_failure_delivery.py tests/test_mount_configuration_delivery.py tests/test_activity.py tests/test_mount_activity.py
uv run --locked pytest -q --no-cov tests/test_operation_activity_native.py tests/test_preferences_native.py tests/test_ui_errors.py tests/test_transfer_save_native.py
```

The focused checks separate real outcomes from logging faults, preserve exact
configuration-before-callback delivery and original typed/unexpected errors,
and retain bounded safe events with original timestamps. Real log files cover
permission/handler faults, delayed retry, overflow, bounded batches and uncertain
write deduplication in the history view. The new real native transfer-save matrix
covers all six source/protection pairs and EN/DE: durable profile readback, no
configuration changes, no operation replay, pending history reload and idle log
recovery. Native Preferences cases verify successful modal completion, SQLite
reopen and the committed Windows hotkey despite failed logging. Existing native
error/save/correction/cancellation checks remain included. All logging I/O stays
on the worker; warning text is selectable and focus is retained. Physical
NVDA/JAWS, packaging, live accounts and the unchanged full gate remain separate.

## Phase 9 transfers

For selectable failure dialogs, persistent preparation/start errors, readback
failure delivery, retained-history paging and real WebDAV/Crypt failures:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_failures.py tests/test_transfer_failures_native.py tests/test_transfer_completion.py tests/test_transfer_completion_native.py tests/test_transfer_diagnostics.py tests/test_transfers.py tests/test_transfers_native.py tests/test_transfers_integration.py tests/test_transfer_preview_native.py tests/test_transfer_recovery.py
```

Dialog tests cover English/German selectable labeled text, focus restoration and
once-only delivery during nested modal polling. Failure retention exceeds 200
subsequent successful runs, survives profile removal/reopen and exposes earlier
pages. Real loopback WebDAV/Crypt failures cover preview and execution for all
configuration source/protection pairs. Physical NVDA/JAWS, scaling/high contrast,
live cloud accounts and rebuilt packages remain separate acceptance checks.

For real remaining-time observations during a running transfer:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_eta_integration.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfers.py
```

The disposable bandwidth-limited copy must expose a positive, decreasing ETA
before success in all six source/protection pairs, retain the exact payload and
configuration, and persist the final counters. Plaintext fixtures forbid keyring
access. Native EN/DE cases check initial Unknown, positive/updated/zero estimates
and return to Unknown without stale values or loss of focus/selection. An ETA
of zero alone never proves success. Physical screen readers, packaged and live
provider acceptance remain separate; see [evidence](../PHASE9_VALIDATION.md).

For preview file sizes using the saved display unit:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_catalog.py tests/test_preview_integration.py tests/test_preview_native.py tests/test_preview_table_native.py tests/test_transfer_completion_native.py tests/test_transfer_metrics.py tests/test_size_unit_settings.py
uv run --locked pytest -q --no-cov tests/test_transfers_integration.py::test_real_sync_preview_limits_overwrites_backup_and_explicit_retry
```

Cases cover real copy/overwrite/delete/move sizes in all six source/protection
pairs, all five display units in native EN/DE lists, zero/unknown/directory cells,
invalid counters, conflicting observations across batches, report arrival order,
old backup sizes distinct from incoming sizes, focus/selection and bounded pages.
Review expiry, refresh, cancellation and final configuration guards remain
covered. Physical screen-reader, package and full-gate acceptance remain separate.

For searchable preview items, structured report validation and native scale:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_catalog.py tests/test_preview_integration.py tests/test_transfers_integration.py::test_real_sync_preview_limits_overwrites_backup_and_explicit_retry tests/test_transfer_mounts.py
uv run --locked pytest -q --no-cov tests/test_preview_native.py tests/test_preview_table_native.py tests/test_transfer_completion_native.py --tb=short
```

Catalog cases cover 10,000+ items, all indexed sort orders, literal Unicode
search, filters, duplicate/ambiguous reports, structured path evidence, bounds,
private ACLs, cleanup and path exclusion from history. Native virtual-list cases
exercise 100,000 rows with bounded caches/requests. The six real source/protection
pairs verify copy/sync/move sides, directory operations, unchanged config bytes,
expiry, explicit refresh, cancellation and final exact content readback. EN/DE
native reviews check Name first, side column, preceding labels, selectable fields,
details, default Cancel and focus. Physical NVDA/JAWS, scaling/high contrast,
fresh packaging, live providers and the unchanged full gate remain separate.
See [actual evidence](../PREVIEW_LIST_VALIDATION.md).

For readable review and history details:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_text.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfer_diagnostics.py tests/test_transfers_native.py tests/test_transfer_form_native.py tests/test_transfer_preview_native.py tests/test_transfer_restart.py tests/test_transfer_completion_native.py
```

EN/DE assertions check UUID omission, deletion counts at the end of their file
section (including zero and unknown), Ready to transfer after validated preview,
separate preview estimates for copy/move/sync, future wording for planned work,
no preview runtime speed/ETA or completed-transfer labels, retained actual metrics
and unknown totals, retained filters,
review without exit-code lines (including zero/unknown/nonzero codes), retained
error messages and history codes,
limits/backups/diagnostics and localized numbers/dates. Native review checks retain
selectable read-only text, its preceding label, Cancel as the default and focus
restoration. The real six-source/protection workflow still requires fresh review
and permits no writes after cancellation. Physical NVDA/JAWS, packaged scaling/
high-contrast and live-provider acceptance remain separate.

For physical configuration-target protection (R2):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_safety.py tests/test_transfer_local.py tests/test_transfer_config_target.py
uv run --locked pytest -q --no-cov tests/test_transfer_save_native.py
```

Real junctions cover all six source/protection pairs without file-symlink
privileges. A configuration accepted through a junction cannot be transferred
through its actual directory or an ancestor, whether source, destination or
backup, direct or alias-wrapped, for copy/move/sync. Unsafe Save preserves saved
profiles; pre-existing profiles fail before preview/child/history creation and
final execution rechecks profiles changed after review. Same-byte junction
retargeting remains a configuration conflict. Real safe sibling copies preserve
exact bytes and the linked configuration UUID/path/protection. Plaintext fixtures
reject keyring access. Unit cases also distinguish lexical prefixes from actual
containment. Existing native EN/DE save/error tests cover selectable errors,
editable drafts and focus; physical screen-reader/package/full-gate acceptance
remain separate.

For local descendant junction containment (R1):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_local.py tests/test_transfer_safety.py tests/test_transfers.py tests/test_transfer_completion.py tests/test_transfer_mounts.py tests/test_transfer_links_integration.py tests/test_transfers_integration.py::test_real_transfer_matrix
uv run --locked pytest -q --no-cov tests/test_transfer_save_native.py
```

Real directory junctions require no file-symlink privilege. All six source/protection
pairs cover source/destination/backup descendants, copy/move/sync, unsafe Save and
existing-profile preview rejection, links introduced after review, local settings
through wrappers and links introduced after application preflight immediately
before the real process adapter. Unsafe cases preserve payloads/config bytes and
start no transfer child. Clean operations still copy exact bytes, move source files
and use backups. Unit cases cover dangling links, unreadable/changing trees,
cancellation/closed enumerators and entry/queue/depth/time limits. Native EN/DE
save-error cases retain the same editable draft and profile identity across a real
descendant-junction error, then save after removing only the fixture link.
Physical screen-reader/package/full-gate acceptance remains separate. These tests
do not establish containment against independent writers planting links during
an already running transfer; users must keep those writers stopped.

For effective remote-root collision checks:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_paths.py tests/test_transfer_safety.py tests/test_transfers.py tests/test_transfer_overlap_integration.py tests/test_transfers_integration.py::test_real_transfer_matrix
uv run --locked pytest -q --no-cov tests/test_transfer_save_native.py
```

The WebDAV regression uses a real loopback server and all six source/protection
pairs. Identical and nested URL roots reject copy/move/sync at Save and preview,
including pre-existing unsafe profiles, with no transfer child or history entry.
Backups cannot overlap the source through a differently rooted definition.
Disjoint paths still copy/sync with exact byte readback; the existing real matrix
retains move source-removal and local/remote directions. Final execute rechecks
an unsafe profile changed after a safe preview. Original configuration bytes,
source payloads and backup directories remain preserved; plaintext rejects any
keyring access. Unit cases cover normalized/escaped URL roots, changed credentials
or defaults, wrapper chains, malformed URLs, unknown encodings, socket routing
and conservative refusal of ambiguous same-backend definitions. Native save/error
tests retain selectable EN/DE errors, editable drafts and focus checks. Physical
screen-reader, package and the unchanged full gate remain separate acceptance.

For adaptive decimal KB/MB/GB size/rate display:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_transfer_text.py tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history
```

Conversion cases distinguish SI from binary units and cover zero, small files,
exact half-up rounding, KB/MB/GB boundaries (including promotion after rounding),
the largest supported counter, fractional rates and English/German formatting.
Saved bandwidth limits retain their existing precision. Native cases check units
in cells, unit-free captions, unknown values, selection/focus and real
1,234,567-byte transfers across all six source/protection pairs, including the
controller's selectable detail text. Physical screen-reader and packaged
acceptance remain separate.

For the saved size-unit preference and schema v4 migration:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_size_unit_settings.py tests/test_size_unit_native.py tests/test_settings.py tests/test_desktop_services.py tests/test_hotkeys.py tests/test_preferences_native.py tests/test_hotkeys_native.py tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py tests/test_mnemonics_native.py tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history
```

These cases cover all five choices, fixed-unit conversion/rounding, immediate
list application, reopen persistence, native label order and unchanged selection,
OK/Apply/Cancel, pending saves, failed-save drafts/retry and registry compensation.
Migration cases cover original v1/v2/v3 backups, retained settings/revisions,
backup/transaction failures, invalid units and stale-writer refusal. Real transfer
cases distribute all five display modes across all six source/protection pairs
and inspect list/review/detail output. Full gate, package and physical
keyboard/NVDA/JAWS/scaling/high-contrast acceptance remain separate.

For concurrent running-mount consent:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_mounts.py tests/test_transfers.py tests/test_transfer_completion.py tests/test_transfers_integration.py
uv run --locked pytest -q --no-cov tests/test_transfer_mounts_native.py tests/test_transfers_native.py tests/test_transfer_preview_native.py
```

The real WinFsp matrix uses all six source/protection pairs and both languages.
It downloads and uploads through the same remote that remains mounted, declines
without writes, accepts with exact payload readback, prompts again on the next
attempt and omits the warning after stopping the mount. Checks preserve process
identity/context, source identity, mutation guards and focus. Native Yes/No
responses are automated at the MessageDialog boundary; physical keyboard,
NVDA/JAWS and packaged dialog acceptance remain separate. Unit cases cover dead
processes/retained state, late mount starts, expiry and missing transfer consent.

For the combined Review and start workflow:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfers.py tests/test_transfer_safety.py tests/test_transfer_completion.py tests/test_transfer_restart.py
uv run --locked pytest -q --no-cov tests/test_transfer_preview_native.py tests/test_transfers_native.py tests/test_transfer_completion_native.py tests/test_transfer_restart_native.py tests/test_mnemonics_native.py
```

Run native selections serially. The real six-source/protection matrix covers a
fresh preview and automatic review, cancelled review without writes, a second
fresh preview before execution, retained history, failed final validation,
execution failure and recovery after restart. English/German progress cases cover
selectable observed counts after a delay, persistent status without a gauge,
button/Escape/window-close
cancellation and waiting for completion. Held worker cases cancel preparation
without review or launch and reject duplicate activation. Native focus and main/
context menu parity remain checked. This is bounded development evidence; the
unchanged full gate, fresh package and physical screen-reader acceptance are
separate.

For redacted error retention and native details:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_diagnostics.py tests/test_transfers.py tests/test_transfers_integration.py tests/test_transfers_native.py tests/test_transfer_completion.py tests/test_transfer_completion_native.py
```

Regression cases cover secrets in URLs/credentials/response bodies, malformed
records, duplicate/count/text/line/UTF-8 limits, complete byte counts with a genuine
failure, legacy JSON decoding, SQLite reopen and interrupted-run recovery.
Real rclone Crypt/WebDAV cases exercise HTTP 503 errors in all six source and
protection pairs and verify persisted redacted error text. Native EN/DE dialogs
verify the reopened messages, selectable read-only text and focus restoration.
Physical NVDA/JAWS and packaged acceptance remain separate.

For blocked startup recovery, expired previews and configuration prerequisites:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_recovery.py tests/test_transfer_restart.py tests/test_transfer_restart_native.py tests/test_transfer_completion_native.py tests/test_transfers_native.py tests/test_mnemonics_native.py tests/test_config_discovery.py
```

Restart cases use a fresh real GUI/controller and transfer service after an actual
dry-run and a same-mode rclone configuration update. All six source/protection
pairs cover automatic recovery without selection, removed menu/button actions,
unchanged config bytes/UUID, new profile creation and a fresh preview without
executing a transfer. Both languages cover keyboard focus. Real missing-file and
changed-default failures during editor preparation automatically open the existing
Configuration dialog, retain the original binding and recover through Reload.
Dismissal does not reopen recovery; explicit F5/Ctrl+R can retry. Unit cases cover
deferred checks during active transfers, modal input, startup, another page and
hidden/minimized windows, bounded readback failures and missing rclone. They also
preserve preview metrics/timestamps and actual-transfer outcome warnings, reject
recovery during an active job and revoke review on failed readback. Native menu
mnemonics and empty-space/context parity remain checked.

For preview completion, configuration changes and native retry:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_completion.py tests/test_transfer_completion_native.py tests/test_transfers_integration.py tests/test_transfers_native.py
```

The native matrix performs real empty-directory dry-runs and changes an isolated
same-mode configuration through rclone immediately before final validation.
All six source/protection pairs cover the terminal failure in both native lists,
selectable translated status, invalid old review, current configuration metadata
and an explicit fresh preview. No live provider account or production config is
used. Unit negative paths cover changed context, credentials and remote identity;
active processes retain ownership without reloading their configuration.

For profile save-error correction and cancellation:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_save_native.py tests/test_transfer_form_native.py tests/test_transfers_native.py
```

The real native worker cases cover all six source/protection pairs and both
languages. A genuine missing-source preflight failure and an injected storage
failure retain the same modal editor, every draft value and the profile UUID.
Real error-dialog dismissal restores editable focus; correction persists to a
fresh SQLite read. Cancelling after failure preserves the previous profile.
A held worker checks duplicate OK, Cancel, Escape and window-close rejection.
No transfer starts and no production configuration or cloud data is used.

The same selection also covers remote `/test` to `/` with no backup, saving and
reopening through real rclone alias fixtures in all six source/protection pairs.
Both languages cover selectable directory-error dialogs, correction focus,
retained unsafe input, backup-location mismatch and removal of the validation
text field. Local numeric and worker errors each display one separate dialog.
Physical keyboard/screen-reader and packaged acceptance remain separate.

For local folder picker visibility and endpoint switching:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_form_native.py tests/test_transfers_native.py
```

Native English/German cases cover new and saved remote profiles, independent
source/destination/backup selection, remote-to-remote and local switching,
retained directory text, focus and traversal past hidden buttons. Remote endpoints
cannot open a local picker; local picker acceptance/cancellation preserves the
expected directory and restores focus. No configuration or credential adapter
changes are involved.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_defaults.py tests/test_transfers.py tests/test_transfer_safety.py tests/test_transfers_integration.py tests/test_transfers_native.py tests/test_transfer_form_native.py tests/test_config_rc_validation.py
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir dist/phase9-next
```

The unchanged full gate is required for final phase evidence. The quick selection
is development feedback. Real rclone tests cover every configuration source and
protection pair, local/remote directions, moves, destructive sync limits, version
backups, filters, Crypt/WebDAV, unavailable counters, network failure, cancellation,
credentials and stale previews. Native EN/DE cases use the real serialized worker;
context/review/label/mnemonic tests supplement the source/protection matrix.
Tuning regressions compare live `options/info` defaults in all six source/protection
pairs, simulate changed upstream defaults, reject missing/duplicate/unsupported
metadata, restrict the new RC route, and verify worker failure without a guessed
dialog. Native EN/DE cases cover filled required numbers, changed initial values,
checksum defaults, preserved legacy 2/4 values and SQLite reopen. Earlier unset
records remain readable and are filled only when edited; history is not migrated.
Default filters and backup options are omitted; fixed connection/idle
timeouts, backlog, low-level retries and deletion timing must remain absent.
Required reporting and single-attempt job safeguards remain explicit exceptions.
Deletion-limit regressions cover delegation to rclone's unlimited default, saved zero/positive
limits, rejected values below -1, SQLite reopen, real sync deletions including
destination files added after preview in every source/protection pair, and the
English/German native field label and default. Finite-limit/backup tests retain
explicit zero-deletion review blocking and rclone enforcement after preview.
Package smoke includes `verify_transfer_package.py`, which drives the actual
packaged menus against isolated UUID-owned fixtures. It neither adds an automatic
production transfer command nor changes production state. Details, results and
separate physical screen-reader/live-provider acceptance are recorded in
[Phase 9 evidence](../PHASE9_VALIDATION.md).

## Global window shortcut

For localized shortcut key names:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_hotkey_text.py tests/test_hotkeys.py tests/test_hotkeys_native.py tests/test_preferences_native.py tests/test_mnemonics_native.py
```

English/German cases round-trip every supported special key, letters, digits,
function and opaque VK tokens through display/input without changing their
portable identity. Negative cases retain duplicate/ambiguous/reserved-key
rejection; missing catalogs retain parseable English fallback. Native cases
verify translated opening/recording/default values, lowercase localized input,
actual registration, canonical SQLite storage, Apply/Cancel/reopen, unchanged
Apply state and restart-only language changes. Existing field labels, focus,
conflict handling and failed-save assertions stay covered. Physical keyboard,
NVDA/JAWS and packaged-language checks remain separate.

For the bounded recording-focus correction:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_hotkeys_native.py tests/test_preferences_native.py
```

The English/German recording regression asserts focus on Record shortcut after
native key capture and WM_HOTKEY capture, then posts Tab to verify navigation to
Use default shortcut. Escape/Tab recording cancellation retains its checks.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_hotkeys.py tests/test_hotkeys_native.py tests/test_settings.py tests/test_desktop_services.py tests/test_preferences_native.py tests/test_desktop_native.py tests/test_mnemonics_native.py tests/test_ui_layout.py tests/test_native.py tests/test_installation_ui.py
```

Use real Windows registrations against separate owned test windows for conflicts,
replacement, rollback and release. Native English/German cases route WM_HOTKEY
to the owned frame, test hide/show/minimize restoration, selected page/focus,
modal/shutdown guards, editable-field labels, native recording keys, recording
cancellation/navigation, Apply/Cancel/reopen, failed SQLite saves and retry of an
unavailable saved binding. Parser tests cover stable serialization and invalid
input; SQLite tests preserve and reread original v1/v2 backups and settings.
The fast registration test injects only the Win32 calls to inspect transaction
ownership and MOD_NOREPEAT. Posted key/hotkey messages do not prove physical
system-wide delivery, held-key behavior or foreground activation from another
application. No global keyboard injection is used by the driver.

The shortcut does not consume source/config-protection modes and must not probe
configuration files, credentials or cloud accounts. Existing settings/desktop
tests retain worker, registry and persistence checks. Manually verify the default
and an edited shortcut from another application, holding/releasing the key,
German/English layouts (including an OEM key), recording, tray restoration,
modal dialogs and safe Exit with active mounts. Check NVDA/JAWS, scaling/high
contrast and packaged behavior separately. The full gate/audit/package/manual
acceptance remains separate from focused development checks.

## Separate preferences dialog

For the bounded native tab-focus correction:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preferences_native.py tests/test_hotkeys_native.py tests/test_mnemonics_native.py
```

Native English/German tests post Right/Left to the focused notebook, assert
header focus through repeated page changes, then verify Tab enters the selected
page and Shift+Tab returns to the headers. Explicit error-field focus, initial
dialog focus, recording cancellation and existing Ctrl+Tab behavior stay covered.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preferences_native.py tests/test_hotkeys_native.py tests/test_ui_layout.py tests/test_native.py tests/test_installation_ui.py tests/test_desktop_native.py tests/test_mnemonics_native.py tests/test_desktop_services.py
```

The native English/German cases open Tools > Preferences and post Ctrl+, to the
native Activity text control. They cover initial focus, native labels, unique
mnemonics, Enter/Escape/window-close/Cancel, OK versus Apply, saved-value reopening,
failed-save correction, dismissal guards while saving, foreground/background
worker coordination and explicit startup-registration mismatch repair. Notebook
cases verify General/Keyboard shortcuts (Allgemein/Tastenkürzel), native Ctrl+Tab,
first-input focus, drafts shared across pages, cancellation of hidden recording,
visible save status on both pages and Apply/Cancel/reopen persistence. Shortcut
validation/conflict cases switch from General to the visible editable field;
mnemonic checks inspect both pages with shared dialog buttons. Actual
SQLite rereads and a UUID-scoped Windows Run value verify persistence; save
failure and delayed workers are injected only in tests. No production Run value,
configuration, credentials or cloud data are touched. Existing startup/installation
and tray tests retain their former focus/worker/lifetime assertions on the
remaining main-window pages. The preferences workflow does not consume source
or config-protection mode; the existing service/storage policy is reused.
Manual physical keyboard, NVDA/JAWS, scaling/high contrast and package checks
remain required separately.

## Mnemonic collisions

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mnemonics_native.py tests/test_config_native.py tests/test_config_password_native.py tests/test_mount_form_native.py tests/test_mount_presets_native.py tests/test_mount_actions_native.py tests/test_mount_menu_native.py tests/test_remote_menu_native.py tests/test_desktop_native.py
```

The mnemonic regression reads real native English/German captions, checks
case-insensitive uniqueness per window/menu and includes native stock buttons,
the menu bar with each main-window page, all remote-assistant steps (including
Crypt), and notification-area menus. Literal `&&` is display text. Problem-dialog
workflow tests check both active and interrupted mounts. Fixed Ctrl/function-key
bindings retain their existing tests. These checks do not establish physical
Alt-key or NVDA/JAWS/package acceptance.

## Configuration password validation

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_password_native.py tests/test_config_native.py tests/test_configurations.py
```

The password tests drive real native modal dialogs and button/key dispatch in
English/German. Invalid/empty submissions must retain the same editable dialog,
focus the appropriate masked field and support correction or cancellation.
They also cover existing-password entry, native labels and clearing controls
before destruction. Generated passwords open a real native preview once per
generation in English/German; its read-only value is selected and labeled.
OK/Escape return focus to the masked form. A second generation must show a new
value once; invalid submissions and correction must not reopen the preview.
Submission/cancellation and clearing both preview/form controls are asserted.
Only the error MessageBox acknowledgment
is injected; manual screen-reader announcement/focus and packaged checks remain
separate. Existing config tests exercise actual rclone/Windows credential-store
conversion, rotation, restore and plaintext operation with disposable fixtures.

## Independent mount profile editing

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_menu_native.py tests/test_mount_edit_native.py tests/test_mount_actions_native.py
```

The menu regression covers English/German main and context menus with stopped,
running and retained profiles during background or foreground work and shutdown.
The real native test uses all six source/protection pairs and both languages.
It holds a background observation on the serialized worker, dispatches Edit from
the context menu, then saves and rereads the stopped profile. The other mount's
PID, readiness, run record and configuration bytes must remain unchanged; direct
edits to that running profile must still fail. Safe stop completes the fixture.
Manual keyboard/NVDA/JAWS and packaged checks remain separate acceptance gates.

## Tray default activation

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_desktop_native.py
```

On 2026-10-21 this passed 1,172 fast tests and two native cases (English/German).
The native cases dispatch wx taskbar activation events and verify restoration
of a hidden window, selected page and focus, plus shutdown rejection. Static,
585-message catalog and security checks passed. These event-dispatch checks do
not establish physical Enter delivery through Explorer's notification area.
Manually focus the btClone notification icon and press Enter, then verify Show
btClone from its context menu and mouse double-click, including NVDA/JAWS and
the packaged build. Those manual/package checks and the full gate were not rerun.

## Phase 8 desktop integration

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_desktop_services.py tests/test_activity.py tests/test_login_mounts.py tests/test_desktop_native.py tests/test_login_native.py tests/test_login_entrypoint.py tests/test_mount_exit_safety.py tests/test_mount_menu_native.py tests/test_portable.py tests/test_tls_bundle.py tests/test_install_downloads.py tests/test_remote_connections.py::test_real_untrusted_https_certificate_is_rejected
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir dist/phase8-candidate
```

Use a fresh output directory for each build. Keep native and package smoke serial
to isolate focus and deadlines. New real tests cover all source/protection pairs,
exact backend payloads, changed/missing defaults, no plaintext keyring access,
retained-run rejection, hidden GUI startup, restoration and blocked pending-write
Exit. Registry tests create/remove UUID-scoped test values only. Migration tests
verify the retained logical v1 database and preservation on failure. Activity tests
retain rotated-history validation and exclusion of arbitrary log fields.
Portable tests detect changed payloads and refuse overwriting existing outputs.
The HTTP trust test checks the actual CA fingerprints and required hostname/
certificate validation; it must run after a trust-store dependency update.
See [release gates and evidence](../PHASE8_VALIDATION.md); direct `--login` launches
do not replace actual logout/login or packaged physical screen-reader acceptance.

## Focused native mount matrix

For the mount form and real controller lifecycle, select both files:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_form_native.py tests/test_mount_native.py
```

`test_mount_form_native.py` checks native labels, initial focus, target/mode
constraints, presets and a real modal Save separately in English and German,
without external processes. These controls consume remote identity and locale;
they do not consume configuration source or protection mode.

`test_mount_native.py` retains real profile creation, worker delivery, token
refresh, conflicting edits, safe problem-action stop, stale-editor rejection,
Details redaction, remount and graceful Exit for every source/protection pair.
The language assignment covers every source/language and protection/language
pair without repeating the entire lifecycle in both languages for each pair:

| Configuration source | Plaintext | Encrypted |
|---|---|---|
| Rclone default | English | German |
| Explicit path | English | German |
| Managed private | German | English |

A fast selection-contract test rejects missing pairs or duplicate lifecycle
cases. Focus checks and real worker/process/credential behavior remain enabled.
Source/protection-specific integration suites and the full quality gate remain
unchanged. Run native tests serially; this selection is development evidence,
not fresh package or physical NVDA/JAWS acceptance. Historical full Cartesian
source/protection/language results below retain their original scope and date.

### Verification — 2026-10-20

Before extraction, the unchanged twelve-case file was measured with:

```powershell
uv run --locked pytest -q --no-cov tests/test_mount_native.py --durations=0 --junitxml=target/native-mount-split-before.xml
```

Result: **11 passed, one failed in 360.12s**. The managed-private/plaintext/German
case failed the post-refresh mount-table focus assertion; its trigger remains
unestablished. This is not a clean successful baseline or a measured full-suite
speedup. Evidence: `target/native-mount-split-before.log` and its JUnit file.

The documented quick command above then passed **1,154 fast tests in 45.06s**
and **nine selected tests in 183.16s**: two native form cases, six real native
mount cases and the fast selection-contract test (also present in the fast run).
`PYTEST_ADDOPTS` added `--durations=0` and
`--junitxml=target/native-mount-split-after.xml` in the measurement shell. Ruff,
strict Pyright, compatibility policy, 558-message catalog validation/compilation
and Bandit passed; Bandit retained twelve low findings and zero medium/high
findings. Evidence: `target/native-mount-split-check.log` and the after JUnit file.

The previously failing case is included and passed with the same focus assertion.
An AST comparison against the original lifecycle confirmed all its statements,
including 49 assertions, are unchanged beyond formatting and extraction.
The twelve expensive workflows become six; language-only form checks take about
0.4s combined. No percentage reduction for the entire suite is claimed.
Full coverage/dependency-audit, package, physical keyboard and NVDA/JAWS checks
were not rerun. Production code, catalog messages and phase acceptance are unchanged.

## Workflow selections

For automatic configuration refresh, include `tests/test_live_configuration.py`,
`tests/test_mount_configuration_unit.py`, `tests/test_mount_configuration_refresh.py`,
`tests/test_mount_supervision.py`, `tests/test_mount_process.py`,
`tests/test_mount_launch_failures.py`, `tests/test_mount_exit_safety.py`,
`tests/test_mount_readiness.py` and the real/native Phase 7 selections. The new
real matrix covers every source/protection combination, same-PID/cache writes,
retained payload readback, unchanged retry accounting and rejected mounted-option
changes. `tests/test_mount_native.py` additionally covers background refresh,
configuration-before-result delivery and stable focus in English/German.
Include `tests/test_remote_selection_native.py` and
`tests/test_remote_menu_native.py` for temporary-unavailability selection recovery,
stale-action disabling, source changes and removed/recreated remote IDs.
The real refresh suite also restores a configuration in place after a blocked
refresh, including its original observation, and requires fresh ready metadata
without silently regranting automatic-recovery authority.
See [refresh verification](../MOUNT_CONFIG_REFRESH_VALIDATION.md).

For actionable mount diagnostics, include `tests/test_mount_guidance.py`,
`tests/test_mount_actions_native.py`, `tests/test_mount_menu_native.py`,
`tests/test_mount_native.py`, `tests/test_phase7_native.py`,
`tests/test_mount_recovery_details.py` and `tests/test_mount_status.py`.
Cover localized instructions for safe issue codes, live-versus-inactive
configuration review, modal labels/focus/close, guarded action dispatch and
background hint updates. The real native pair-covering matrix described above
rewrites a disposable config, observes the live conflict, checks its instructions,
then uses the problem action's safe-stop route and verifies fresh remount.
See [problem-action evidence and diagnosis](../MOUNT_ACTIONS_VALIDATION.md).

For saved automatic recovery, include `tests/test_mount_recovery_preference.py`,
`tests/test_mount_recovery_details.py`, `tests/test_mount_menu_native.py`,
`tests/test_mount_presets_native.py`, `tests/test_mount_native.py`,
`tests/test_phase7_mounts.py` and `tests/test_phase7_native.py`. Verify stopped
enable/disable, save/reopen, legacy defaults, five-attempt accounting, failed
persistence, cancelled/accepted interrupted-write review after rebuilding the
manager, exact retained payloads, maintenance and both languages. Keep the
readiness, live-only retry and foreground Exit regressions in the selection.
See [saved preference evidence](../MOUNT_RECOVERY_PREFERENCE_VALIDATION.md).

Use the exact uv lock on Windows x64. Run the documented quality, integration
and packaging commands locally by hand. No hosted workflow is required.

The current runtime is CPython 3.15.0 x64 with wxPython 4.3.2. After updating
the checkout, `uv sync --locked` recreates an older `.venv` using the installed
interpreter selected by `.python-version`. See [runtime update verification](../RUNTIME_UPDATE_VALIDATION.md)
for current evidence; earlier dated results below retain their original runtime.

## Development feedback

Phase 7 focused matrix:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_supervision.py tests/test_mount_maintenance.py tests/test_phase7_mounts.py tests/test_phase7_native.py tests/test_mount_menu_native.py tests/test_mount_restart.py tests/test_mount_recovery_identity.py
```

Policy/store tests cover corrupted state, persistent attempt limits, monotonic
backoff, live RC faults, low cache space and manual reset. Real isolated mounts
cover killed owned processes with exact retained payload readback and protection
conversion with blocked open writers and fresh helper modes, across all sources
and both protection modes. Native recovery tests cover English/German consent,
pause/retry and focus. Keep the unchanged full gate and package smoke as separate
phase evidence. See [recorded checks and physical/manual limits](../PHASE7_VALIDATION.md).
Add `tests/test_phase7_outages.py` for real HTTP 401/503 upload failures and
recovery in both protection modes. Add `tests/test_mount_readiness.py` for a
responsive RC endpoint with a missing filesystem: bounded health checks,
monotonic timing, fault retention, explicit reset and real retained-payload
verification across all configuration sources and both protection modes. Its
real-mount matrix injects only a readiness-probe failure; it does not establish
physical WinFsp volume loss or suspend/reboot acceptance.
Add `tests/test_mount_live_retry.py`,
`tests/test_mount_maintenance_consent.py`, `tests/test_mount_exit_safety.py` and
`tests/test_mount_workload_native.py` for queued-action consent and launch-lifetime
boundaries, including actual retained-payload readback. Run native suites and package smoke serially
to keep native focus and smoke deadlines isolated.

Native posted-key tests use `native_keyboard_helpers.py`: the intended modifier
state is scoped to the test thread and restored even on failure. Native key-up
delivery is required by the Ctrl+F2/Shift+F2 negative cases. Do not replace this
with global keyboard injection, foreground activation or focus retries. Run
`tests/test_native_keyboard.py` and `tests/test_remote_menu_native.py` together
when changing the driver.
Settings navigation also uses a native one-shot timer as an event boundary:
CallAfter alone can precede already-posted Windows input. The ordering regression
requires native key-up before the check. Never replace strict focus checks with
repeated SetFocus, polling for focus, or an arbitrary sleep. Native Next and Back
are exercised across separate message turns with bounded modal cleanup.

Phase 6 focused selection (real WinFsp mounts use disposable local/WebDAV/Crypt
backends, all source/protection modes and fixed/network/folder targets):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mounts.py tests/test_mount_native.py tests/test_mount_launch_failures.py tests/test_mount_process.py tests/test_mount_boundaries.py tests/test_mount_status.py
```

Mount tests require a usable separately installed WinFsp and an unelevated session.
They must fail honestly when these development prerequisites are absent. Never run
them against production configurations, cloud accounts or caches. The full unchanged
gate remains required for phase evidence. See [Phase 6 verification](../PHASE6_VALIDATION.md).
The status regressions also exercise actual native cache handles and their release,
unknown probes, retained upload counters, and English/German table/Details/focus.
For mount context-menu changes, select `tests/test_mount_menu_native.py` and
`tests/test_mount_native.py`. The former checks English/German action visibility
and enabled states across stopped, starting, mounted, degraded, blocked, failed
and busy operations, missing prerequisites, mouse/keyboard row targeting and
empty-space invocation. The latter also checks the menu on real fixture mounts.
Mount or Unmount must precede Edit and Remove whenever available. Add mount stays
visible with or without a selected profile, with the same caption, Ctrl+M shortcut
and enabled state as the main menu. Missing configuration, initial loading, busy
work and shutdown disable it; missing WinFsp alone does not block profile creation.
Native regressions cover both languages, mouse/keyboard dispatch to the new-profile
workflow and focus restoration. Remote Add also stays visible with or without
a selection, matching the main-menu caption, Ctrl+N shortcut and enabled state.
Read-only/unavailable configurations, busy work and shutdown disable it. Include
`tests/test_remote_menu_native.py` and `tests/test_remote_native.py` when changing
this shared selection behavior; both languages and mouse/keyboard invocation
are covered, including selected-row creation and cancellation without changing
configuration bytes or the existing selection in both protection modes.
For VFS preset changes, also select `tests/test_mount_presets_native.py`. It checks
every directed preset transition, all visible VFS values, native edit events,
focus preservation, modal Save, reconstructed SQLite stores and reopened forms
in English/German. Custom values, invalid edits, cancellation and unselected
choice events are covered using disposable profiles, without production data.
For interrupted profile reconstruction and confirmed resume, also select
`tests/test_mount_restart.py` and `tests/test_mount_restart_native.py`. The former
terminates a disposable child manager while a real VFS write is queued and proves
that a new service resumes it from the same cache. See
[restart evidence and limits](../MOUNT_RESTART_VALIDATION.md).
For retained-cache identity or remote-rename changes, also select
`tests/test_mount_identity.py` and `tests/test_mount_recovery_identity.py`.
The real source/protection matrix preserves a measured queued payload across
blocked direct/dependent manager renames and actual namespace changes, then
resumes after token/unknown-field updates without a historical fingerprint gate.
The update matrix replaces an isolated rclone 1.75.1 executable with the currently
validated version at the same path, in both protection modes and schema-v1/v2
retained runs. It verifies the actual backend payload and clean recovery. The
older ZIP fixture is hash-verified against the reviewed manifest before extraction;
no installed executable is replaced. Unit tests cover missing legacy observations,
ignored old hashes, corrupt/missing namespaces and false zero-counter observations.
The final-stop configuration-delivery regressions are in
`tests/test_mount_configuration_delivery.py` and `tests/test_mount_native.py`:
the native matrix rewrites a disposable configuration through real rclone while
mounted, then checks immediate Details, selection/focus and remount revision
delivery for every source/protection pair with both languages as mapped above. See
[executed evidence and limits](../MOUNT_CONFIGURATION_DELIVERY_VALIDATION.md).
Fixture configuration rewrites and stale-editor readbacks in that native matrix
run through the same serialized worker while the native event loop stays active.
Initial focus is verified after page transitions; final focus checks retain
sanitized failure-only metadata. See the [full-gate follow-up](../FULL_GATE_VALIDATION_2026-10-18.md).

For background mount Activity changes, include `tests/test_mount_activity.py`,
`tests/test_mount_activity_native.py`, `tests/test_activity.py`,
`tests/test_mount_configuration_delivery.py`, `tests/test_mount_native.py`,
`tests/test_mount_status.py` and `tests/test_mount_boundaries.py`. These cover
coalescing/recovery, bounded persistence failure handling, actual owned-process
exit, RC failure injection, English/German focus/selection stability and retained
cache/run records. See [executed checks](../MOUNT_ACTIVITY_VALIDATION.md).

For exceptional mount-start delivery, include
`tests/test_operation_failure_delivery.py`, `tests/test_mount_start_failure_native.py`,
`tests/test_mount_launch_failures.py`, `tests/test_mount_configuration_delivery.py`
and `tests/test_mount_menu_native.py`. These cover deferred worker callbacks,
configuration-before-error ordering, pre-process exceptions, exited processes with
retained recovery, live-process ownership, idle row refresh, English/German focus
and action availability. See [executed checks](../MOUNT_START_FAILURE_VALIDATION.md).

Use the quick checks while developing a focused change:

```powershell
uv run --locked python scripts/check.py --quick
```

This runs Ruff lint/format, strict Pyright, rclone policy validation, catalog
validation/compilation, pytest excluding both `integration` and `native`, and
Bandit. It skips coverage generation/acceptance and the network dependency audit.
`--no-cov` prevents inherited pytest-cov options from replacing the full coverage
data; quick checks never validate an old coverage report. The completion message
identifies the remaining full checks. Runtime includes static checks and catalog
compilation as well as the fast test layer; explicitly selected integration/native
tests add their own runtime.

Add the affected integration/native files or individual pytest node IDs explicitly:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_configurations.py::test_direct_plaintext_rc_and_restart_no_keyring tests/test_config_native.py
```

The selected tests run in a second runner invocation without marker exclusions,
after the fast test layer. Reviewed independent integration cases use the selected
workers; native and other cases remain serial. Selected files run in full, including any fast cases
already covered by the first invocation; use node IDs to narrow a selection.
Both test invocations disable coverage. Paths are relative to the repository
root, even when the script is launched by absolute path from another directory.
Quote node IDs containing spaces or shell metacharacters. `--tests` requires
`--quick`; no selection is silently applied to the full gate. Failures, missing
test paths and empty selections stop execution with pytest's nonzero exit code.

For remote action confirmations, select `tests/test_remote_native.py`,
`tests/test_phase5_native.py` and `tests/test_remotes.py`. These exercise real
duplicate/rename/remove workflows without generic configuration consent,
cancelled name/removal dialogs, retained Crypt-duplication and dependent-graph
confirmations, and CRUD across all source/protection modes. Include
`tests/test_remote_setup_native.py` and
`tests/test_remote_reauthorization_native.py` when changing the shared workflow
confirmation boundary; they verify that creation/editing/authorization still use
explicit Save without repeated configuration consent.

Their shared fixture lives in `tests/native_setup_helpers.py` and remains
re-exported by the setup test module. Provider/editor preparation happens before
the frame is shown. Rclone/repository readbacks use the existing serialized
worker; independent fixture snapshots/writes use a bounded observer worker while
authorization waits. Browser HTTP peers keep the GUI event loop running. Exact
focus, source/protection, cancellation/conflict and explicit-Save assertions stay
enabled. The existing `save_when_ready` modal helper remains unchanged.

For native F2/menu dispatch, select `tests/test_remote_menu_native.py`. The
rename dialog runs its real modal lifecycle and is cancelled automatically.
The driver verifies focus and posts native key-down/up messages to the test
control's Windows queue, preserving native accelerator translation without
global keyboard input or foreground-lock workarounds. Manual physical-key/NVDA
acceptance remains separate. See the [full-gate follow-up](../FULL_GATE_VALIDATION_2026-10-18.md).

For additional provider questions, select
`tests/test_remote_question_defaults_native.py`, `tests/test_remote_assistant.py`,
`tests/test_remote_setup_native.py`, `tests/test_phase5_password_steps.py` and
`tests/test_crypt_boolean_safety.py`. Fast completion-boundary regressions live in
`tests/test_remote_advanced_completion.py`; they cover applicable/hidden options,
empty answers, private/required omissions, provider selection and backend retries.
The question-default regressions check
metadata-driven applicable/default/empty values, deferred private/required inputs,
invalid edits and both languages. Real-rclone Crypt cases cover every source and
protection mode and changed/unchanged filename settings. Completed advanced fields
must omit the Yes/No round question and retain form values through explicit Save
and final readback. Real partial Crypt continuations still offer open fields;
their final accepted answer must finish without another round question in both
protection modes. Basic form answers remain skipped. Separate Back/recollection
and mid-question Cancel cases retain
the original bytes and remove the owned draft in both protection modes. Native
choice selection and Next dispatch are exercised in English and German.
Additional local OAuth cases prove that form defaults leave browser authorization
and explicit Save intact in both protection modes.

For rename-name initialization, `tests/test_remote_native.py` also checks that
the real native text field contains the selected name, remains editable and
passes the changed name to a real committed rename in English/German and both
protection modes. Cancelling after editing leaves the configuration unchanged;
duplication retains its initially empty field.

For F2 renaming, select `tests/test_remote_menu_native.py` and
`tests/test_remote_native.py`. The menu tests cover English/German captions,
native F2 dispatch, cancellation and blocked actions for read-only/unavailable
configurations, missing selection, busy/closing state and native text editing.
The real-rclone workflows rename and cancel through F2 in both languages and
protection modes, retaining UUID identity and verifying unchanged bytes on cancel.

Choose tests by the behavior affected, not just the edited filename:

| Change | Additional focused verification |
|---|---|
| Pure validation/model logic | Related model/parser tests; integration if adapter contracts change |
| Config discovery, protection, credentials or recovery | Relevant real-rclone/config/helper tests across applicable sources and both protection modes |
| Remote CRUD, Crypt, OAuth or trust | Relevant remote/Phase 5 integration and fault tests, including source/protection interactions |
| Native UI, focus or labels | Affected `*_native.py`/layout tests in English only; relevant manual keyboard/screen-reader checks |
| Localization | Catalog checks already run; add affected translation/fallback/formatting tests; native workflow tests use English |
| Packaging, dependencies or startup | Related package/entry-point tests plus a fresh standalone smoke when applicable |

Existing sections below provide the larger workflow selections. Keep real
integration tests marked `integration` and wx tests marked `native` so the quick
selection remains useful. This is explicit developer selection, not automatic
changed-file dependency analysis. No tests or source/protection matrices are
removed. Run the full quality gate for final phase/release evidence, broad
refactors and changes whose impact cannot be bounded. Complete the relevant
package, live integration and manual acceptance separately.

### Development check verification — 2026-10-15

The exact `--quick --tests` example above passed against the locked CPython 3.14
Windows environment: **572 fast tests passed in 5.64s**, including nine new
orchestration regressions; **five selected real config/native tests passed in
60.38s**, covering plaintext without keyring access and actual configuration
workers/protection/recovery/focus in English and German. The combined command
completed in **72.32s**, including Ruff lint/format, strict Pyright (zero errors
or warnings), compatibility policy, validation/compilation of all 420 German
messages, and Bandit (zero medium/high findings; eight existing low findings).

The same run deliberately inherited
`PYTEST_ADDOPTS=--cov=src/btclone --cov-report=xml:target/quick-unwanted.xml`.
The unwanted report was not created, and SHA-256 comparisons confirmed unchanged
`.coverage`, `coverage.xml` and `target/coverage.json`. Evidence is retained in
`target/development-quick-check.log` and `target/development-quick-check-evidence.json`.
Regression tests also check default full-gate dispatch, explicit selection without
marker exclusions, failure propagation, rejection of invalid CLI arguments and
preventing coverage acceptance after a failed full pytest invocation.

The full suite/coverage gate, dependency audit, fresh package and manual NVDA/JAWS
acceptance were not rerun for this developer-tooling change. No production logic,
native UI or translation messages changed. Phase acceptance remains unchanged.

## Full quality gate

For measured remote-operation performance and the retained executable/config
safety boundaries, see [scoped rclone verification](../RCLONE_PERFORMANCE_VALIDATION.md).
For the shared configuration/list result, six-source/protection regressions and
native delivery/selection checks, see [shared-view verification](../CONFIG_OVERVIEW_VALIDATION.md).
For controller-owned HTTP clients, lifetime/failure regressions and paired
workflow measurements, see [HTTP client verification](../RCLONE_HTTP_CLIENT_VALIDATION.md).
For operation-scoped source reuse in remote draft preparation, copy-race/freshness
regressions and paired timings, see [source-read verification](../REMOTE_SOURCE_SNAPSHOT_VALIDATION.md).
The six-case profiler command there measures the real workflow without removing
tests or weakening the full gate. Do not compare its profiled, coverage-free
runtime directly to the complete suite's coverage runtime.

```powershell
uv sync --locked
uv lock --check
uv run --locked python scripts/check.py
```

With no options, the project gate still fails on the first failing command. It
uses the [current test runner](../TEST_PERFORMANCE.md) for complete selection, reviewed
parallelism, serial fallback, combined current coverage and exact completion
evidence. It checks that run's coverage JSON directly before Bandit and pip-audit.
The equivalent individual serial verification commands remain available:

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
uv run --locked python scripts/rclone_policy.py
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=json:target/coverage.json
uv run --locked python scripts/check_coverage.py
uv run --locked bandit -r src -ll
uv run --locked pip-audit --skip-editable
```

Pyright is strict for domain, application and infrastructure. Local declaration
shims cover only the used pywin32 subset; native tests verify the actual API.
Bandit medium/high results block this gate; reviewed low findings are recorded.
pip-audit skips the editable manager itself and audits installed dependencies.
The [compatibility validator](../../compatibility/README.md) checks version/capability
scope, baseline evidence and repository links without launching dependencies.
It does not replace real integration/package execution or manual acceptance.

Coverage measures the complete `src/btclone` directory, including namespace
directories and unimported adapters. `check_coverage.py` compares the measured
inventory to every production Python file and rejects missing/foreign/duplicate
paths and invalid counts. It requires **95% per non-UI module** (domain,
application, infrastructure, entry point and standalone helpers) and **85%
overall**, using exact counts rather than rounded display percentages. Native
UI presentation is included in the overall result. New non-UI modules inherit
the stricter threshold; no coverage omissions or source exclusions are added.
The full quality command regenerates the report before checking it; a focused
test run or an old report does not establish acceptance.

Security fault tests assert retained live bytes/journals/credential ownership,
bounded/redacted failures and release of owned handles. Test-only Win32 ABI,
HTTP and installer fixtures exercise otherwise unavailable failure branches;
they supplement actual Windows/rclone/vault/pipe and read-only signature tests.
They do not establish real UAC/driver, fresh-login, screen-reader or crash-machine
acceptance. See [security coverage evidence](../SECURITY_COVERAGE_VALIDATION.md).

## Crypt option authority and consent regression

```powershell
uv run --locked pytest -q tests/test_remote_boolean_policy.py tests/test_phase5_boundaries.py tests/test_remote_models.py tests/test_crypt_boolean_safety.py tests/test_crypt_consent_native.py tests/test_rclone_backend_authority.py
```

These tests distinguish rclone-owned backend semantics from btClone-owned trust
boundaries. They cover imported Crypt options across all source/protection modes,
direct/nested real tests, explicit risk acknowledgement and publication checks,
rclone-originated malformed-value failures, actual configured plaintext/encrypted
output and a disposable parser oracle. Native English/German tests cover warning
decline/accept/Save and exact imported Boolean display/preservation. All data is
disposable; plaintext configs prohibit keyring access. Use the full gate for
coverage/static/catalog/security acceptance and a fresh package smoke for
standalone evidence. See [current evidence](../RCLONE_OPTION_AUTHORITY_VALIDATION.md).

## Phase 4 disposable integration

```powershell
uv run --locked pytest -q tests/test_remotes.py tests/test_remote_connections.py tests/test_remote_safety.py tests/test_remote_faults.py tests/test_remote_review_regressions.py tests/test_remote_repository.py tests/test_remote_migration_faults.py tests/test_remote_native.py tests/test_remote_models.py
```

These tests require the selected real external rclone and Windows keyring/pipe/ACL
adapters. Test-only Paramiko/pyftpdlib provide disposable loopback SFTP/FTP servers;
WebDAV uses a test-only authenticated HTTP server. No production configuration,
cloud account or global trust state is changed. Native wx tests inject user
decisions only; the actual controllers/services/workers and rclone still run.
Use the full gate for coverage acceptance, and the fresh package smoke command
for cold English/German plaintext/encrypted metadata and helper verification.
Package command: `uv run --locked python scripts/package.py --smoke --output-dir "dist/phase4-next ü"`.
Actual results: [Phase 4 validation](../PHASE4_VALIDATION.md).

## Catalog workflow

```powershell
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
# Review/edit the German PO, then:
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
```

The scripts use Babel extraction and PO/MO APIs. `babel.cfg` documents the same
UTF-8 Python extraction policy for pybabel. Validation compares semantic message
IDs/contexts, rejects missing/fuzzy entries, validates named placeholders/plurals,
and rejects nonliteral translation calls. Generated timestamps and line movement
do not constitute extraction drift. German MO is generated, not versioned, and
is force-included in wheel/sdist after compilation.

## Real integration and packaging

```powershell
uv run --locked pytest -m integration -q
uv run --locked pytest -m native -q
uv run --locked python scripts/package.py --smoke
uv build --no-sources
git diff --check
```

External rclone tests use the installed compatible executable read-only; locking
tests use an isolated copy. Native GUI tests use a real wx event loop and worker
services. Production-entry-point subprocess tests cover restart, absent PATH
discovery, no keyring imports, startup corruption, and second-instance activation.
Registry mocks are only negative-path fixtures; real WinFsp detection separately
inspects the installed runtime. No production configs, credentials or cloud data
are used. A skipped external-rclone test is not successful integration evidence.

With a shown native frame, perform real fixture readbacks through the worker as
well. Worker idleness does not prove that a deferred `wx.CallAfter` form has
opened or returned: wait for the actual workflow/callback result. Deliver pending
native messages after slow fixture preparation and frame display before testing
initial focus; retain exact focus assertions and existing deadlines. Run native
test processes sequentially. See [native test synchronization evidence](../NATIVE_TEST_STABILITY_VALIDATION.md)
for the full-suite findings and verification boundary.

PyInstaller 6.22.3 uses its prebuilt Windows x64 bootloader, requiring no MSVC
installation. The script compiles catalogs and builds explicitly with `--onedir`,
`--windowed`, `--noupx` and the `_internal` runtime layout. It
scans forbidden payloads, generates manifest/notices/build-environment SBOM, and
starts real English/German screens from another working directory.
New packages include the validated `compatibility/rclone.json` snapshot, bound
by SHA-256 to `build-manifest.json`; missing/malformed/mismatched policy fails
the artifact gate. Retained packages from before this change are historical
snapshots and are not updated in place. Smoke logs
must show completed discovery and no catalog/error event. Three additional
standalone starts temporarily use an empty, truncated, then missing German
catalog in the fresh build; each must complete discovery with one catalog
diagnostic and no startup error. The original catalog is restored even on failure.
`package-evidence.json` records `smoke_runs=2` and
`catalog_recovery_smoke_runs=3`. Failed gates retain `build.incomplete`.
This automated verification is neither
screen-reader acceptance nor clean-machine release acceptance.

The default executable is
`dist/phase1/btClone/btClone.exe`. Keep its whole directory.
The latest configuration build with its validated compatibility snapshot is
`dist/python315-wx432-2026-10-16/btClone`;
see [runtime update evidence and the historical full-suite focus finding](../RUNTIME_UPDATE_VALIDATION.md)
and the [current native test follow-up](../NATIVE_TEST_STABILITY_VALIDATION.md).
Output roots must be new; repeat with `--output-dir dist/phase1-next`.
The build script never deletes/reuses existing or incomplete builds. `build.incomplete`
remains until every requested gate passes. Per-build work, spec and isolated smoke
state are retained under `target/package-<id>`; successful evidence is written
to `<output-dir>/package-evidence.json`. `--check-only <application-directory>`
validates required runtime files, German resources and forbidden payloads.
The Python runtime's `_internal/base_library.zip` is the only allowed inner ZIP.

For disposable source probes, use an **absolute** new `--state-dir` whose parent
exists. `--language en|de` is a temporary verification override; ordinary users
save the preference. `--smoke-seconds N` closes after the real background check.
Do not use production application state for smoke tests.

Actual results: [PHASE1_VALIDATION.md](../PHASE1_VALIDATION.md). Pending manual checks:
[PHASE1_ACCESSIBILITY.md](../PHASE1_ACCESSIBILITY.md).

## Phase 2 dependency verification

Download only reviewed artifacts into a **new** private cache (its parent must
exist). This command never starts MSI, accepts a license, changes PATH or updates
an installed dependency. It verifies actual TLS downloads, bounded byte counts,
hashes and native WinFsp signature/publisher/revocation policy:

```powershell
uv run --locked python scripts/verify_dependency_sources.py --download-dir target/phase2-review-next
$env:BTCLONE_REVIEW_DIR = (Resolve-Path target/phase2-review-next).Path
uv run --locked pytest -m integration -q
uv run --locked python scripts/package.py --smoke --output-dir dist/phase2-next
```

`BTCLONE_REVIEW_DIR` is a test-only fixture location. Without it, tests
look under `target/dependency-review-<rclone-version>-<winfsp-version>` using the
approved manifest versions; missing artifacts skip the affected real
integration tests and must be reported as unrun. Both cache/build roots refuse
existing outputs. Never include these caches in application artifacts.

Installer outcome/UAC API fixtures test orchestration only. Real rclone tests
extract the reviewed ZIP, execute its version probe, commit into disposable
program directories, reload the journal and verify exact discovery/selection.
Actual read-only WinTrust tests include the reviewed MSI and an unsigned fixture;
they do not install a driver. See [Phase 2 evidence](../PHASE2_VALIDATION.md) and
[disposable Windows/manual acceptance](../PHASE2_ACCESSIBILITY.md).

## Phase 3 configuration verification

```powershell
uv run --locked pytest -q tests/test_configurations.py tests/test_config_safety.py tests/test_config_recovery.py tests/test_config_discovery.py tests/test_config_copy.py tests/test_config_credentials.py tests/test_config_helpers.py tests/test_config_models.py tests/test_config_metadata.py tests/test_config_rc_validation.py tests/test_config_native.py tests/test_process_tree.py
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir "dist/phase3-next ü"
uv run --locked python scripts/verify_config_package.py --package "dist/phase3-next ü/btClone"
```

Use the last command only to reverify a retained package; `--smoke` already invokes
it. Fixtures use disposable restricted paths and unique `btClone-test-*`
credential namespaces, deleting only their registered entries afterward.

Real rclone tests cover oracle default/portable/XDG/env/explicit discovery,
unchanged direct use/restart, external edits, authenticated RC JSON, all import/
export protection combinations, crypt/token/unknown-field preservation, actual
encryption/rotation/removal and missing-credential/file recovery. Failure tests
inject full-disk/partial-write/cancel/backend failures only in test adapters;
actual Windows handles, mutexes and descendant Jobs verify ownership. Leak scans
allow only individually recorded authorized plaintext files/backups. Native wx
tests exercise the real serialized worker through both-language workflows;
injected user choices do not replace production services.

Package smoke proves four plaintext and four encrypted GUI starts across two
languages/restarts, actual no-GUI readiness, cold plaintext without keyring,
UTF-8 private helper delivery and failure after deleting its exact test entry.
`--verify-configuration <absolute-test-state>` is an internal safe-code JSON probe,
not an end-user setup mode. `--state-dir` isolates optional private config creation
as well as preferences/metadata; never use production state for probes.
Manual fresh-login/NVDA/JAWS/high-contrast acceptance is separate; see
[Phase 3 results](../PHASE3_VALIDATION.md) and [procedure](../PHASE3_ACCESSIBILITY.md).

## Phase 5 Crypt, OAuth and graph verification

For reauthorization changes, include `tests/test_remote_reauthorization.py`,
`tests/test_remote_reauthorization_native.py`, `tests/test_remote_setup_native.py`,
`tests/test_phase5_native.py`, `tests/test_phase5_oauth.py` and the draft/fault
regressions. The new cases verify menu dispatch without configuration consent,
the real rclone initial refresh-token question, automatic browser sign-in and
explicit Save in every source/protection mode. English/German native controls,
unchanged bytes before Save, UUID/unknown-field preservation, Back, cancellation
and independent writes are covered. Only the matching initial boolean renewal
question may be answered by the reauthorization intent; arbitrary questions,
different types and retries remain interactive. Controlled OAuth peers do not
establish live provider-account or screen-reader acceptance.

```powershell
uv run --locked pytest -q tests/test_phase5_remotes.py tests/test_phase5_oauth.py tests/test_phase5_recovery.py tests/test_phase5_boundaries.py tests/test_remote_graph.py tests/test_phase5_native.py
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir "dist/phase5-2026-10-14 ü"
```

Run OAuth tests serially: rclone owns the documented loopback callback port
53682. They use controlled test peers, never live account tokens, and do not
launch a real browser in automation. Crypt content tests use actual rclone CLI
against isolated local and writable WebDAV fixtures. No transfer UI is added.
New package probes verify three definitions, one Crypt and two graph edges across
four cold metadata probes, both modes/languages, plus existing helper/startup gates.
Manual/liveness evidence: [Phase 5 validation](../PHASE5_VALIDATION.md).

## Connection-test dependency and trust regression

```powershell
uv run --locked pytest -q tests/test_remote_graph.py tests/test_remote_test_trust.py tests/test_remote_faults.py tests/test_phase5_recovery.py tests/test_remote_connections.py tests/test_phase5_remotes.py tests/test_localization.py
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir dist/wrapper-trust-2026-10-15-final
```

Use a new package output root for a later rerun. The real loopback SFTP fixture
observes backend contact; unknown wrappers and unsafe underlying SSH options
must fail before a listing request. Independent safe connections still work.
See [the correction evidence](../WRAPPER_TRUST_VALIDATION.md) for exact outcomes
and the separate manual acceptance boundary.
