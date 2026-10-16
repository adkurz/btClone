# Connection assistant validation

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Date: 2026-10-13. Focused Phase 4 usability refinement; no later phase started.
This historical refinement was included in the Phase 4 NVDA acceptance confirmed
by the user on 2026-10-14. Phase 5 now adds Crypt target selection, dependency
review and browser authorization; see [current Phase 5 evidence](PHASE5_VALIDATION.md).

## Behavior and implementation

The native assistant has three steps: Name, Remote settings, Review and save.
Back retains input, Next validates, and only the final Save submits to the existing
serialized service. Provider selection and continuation use simpler application
guidance. English application text uses Remote/Remotes consistently; German uses
Verbindung/Verbindungen. This includes create/edit commands, the primary button,
provider selection, review, help and test results.

Inputs have persistent native labels. Text fields stay editable; suggested values
use native non-editable dropdowns. Unchanged values are
omitted from writes; reverting to the initial value preserves the original.
Saved server addresses, usernames and ordinary endpoint URLs populate their
native fields; `Sensitive` is a diagnostic-redaction flag, not password input.
Blank saved secrets and credential-bearing/ambiguous URI values are retained;
see [the 2026-10-14 correction](REMOTE_EDIT_VALIDATION.md). Clearing an optional
visible nonsecret stored value removes it; choosing Use default removes a stored
choice or omits a new field. Required values/defaults still undergo validation.
Compact field Details expose selectable English upstream help and explicit
saved-value removal/reversal. Pending removal is shown beside the field.

Advanced settings start hidden behind a native Windows checkbox, labelled
"Schow advanced settings" in English (the user-requested spelling) and
"Erweiterte Einstellungen anzeigen" in German. Toggling preserves values and
keeps focus on the checkbox. Invalid advanced input selects the checkbox,
reveals the fields and names the failing field in a selectable, value-free error.
The review lists changed
and removed field names, never option values or credentials. Additional provider
questions are an advanced creation option. Cancelling the form submits nothing;
cancelling a continuation still invokes the existing candidate-abort service.

Main modules: `ui/remote_form.py`, `ui/option_input.py`, `ui/remote_workflows.py`,
`ui/remote_text.py`, `ui/frame.py`, `ui/remotes_panel.py`. Application services,
configuration UUID/revision checks, workers, backup/commit/recovery policy,
plaintext/keyring separation and trust checks retain their existing contracts.
No dependency/lockfile changes, external payloads, commit or publication.

## Current evidence

- `uv run --locked pytest -q tests/test_remote_assistant.py tests/test_remote_native.py -k 'not real_remote'`:
  **11 passed, 4 deselected**. Real wx controls in English/German cover step/error
  navigation, default/boolean protocol mapping, Back retention, redacted review,
  saved secrets/URLs, direct edits/reversion, explicit removal and cancellation,
  required advanced fields, provider-specific hidden values, unchanged legacy
  choices and continuation mode.
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .`:
  passed; `uv run --locked pyright`: zero errors/warnings.
- `uv run --locked python scripts/translations.py check` and `compile`:
  **373 complete German messages**, no missing/fuzzy translations, placeholder
  errors or extraction drift; compiled MO included in the package.
- `uv run --locked python scripts/rclone_policy.py` and `uv lock --check`: passed.
- `uv run --locked bandit -r src -ll`: no medium/high findings, seven existing
  low findings. `uv run --locked pip-audit --skip-editable`: no known vulnerabilities.
- Disposable native layout probe: eight English/German captures under
  `target/assistant-layout`; name, normal connection fields, expanded advanced
  settings and review inspected visually. This is source layout evidence.

- `uv run --locked pytest -q tests/test_remote_native.py tests/test_remotes.py tests/test_remote_review_regressions.py tests/test_remote_models.py tests/test_config_native.py`:
  **103 passed in 449.33 seconds**, log `target/assistant-regressions.log`.
  Real selected external rclone **1.75.1 Windows amd64**, disposable Windows
  files and isolated test credentials exercise both languages/protection modes,
  all configuration source modes, CRUD, read-only local connection testing,
  recovery/source revisions, secret/URI preservation and negative paths.
  This scoped result does not replace the recorded Phase 4 1.75.2 baseline.
- `uv run --locked pytest -q tests/test_remote_native.py`: final native workflow
  rerun **5 passed in 143.81 seconds**, log `target/assistant-native-final.log`.
  The real worker saves values collected by the assistant, creates/edits/tests
  actual definitions, and preserves source identity in both languages/modes.
- `uv run --locked python scripts/package.py --smoke --output-dir dist/connection-assistant-2026-10-13`:
  passed; **1,964 files**, two language starts, three damaged/missing-catalog
  recovery starts, and real rclone **1.75.2** package verification. Configuration
  probes passed four plaintext and four encrypted starts, credential-helper
  rejection/cross-identity checks, four metadata probes and four identity restarts.
  Manifest/resource/external-payload checks passed; no `build.incomplete` remains.
  Evidence: `target/connection-assistant-package.log`,
  `dist/connection-assistant-2026-10-13/package-evidence.json` and its referenced
  configuration evidence. Earlier `dist/assistant-*` builds are superseded.
- Delivered executable: `<historical-delivery>.exe`.
  SHA-256: `3B417949CC69496D6CBDA0A55C6D85C742D88AE6CB8C1F614534B89BEDD1DCE2`.
  Keep the executable and `_internal` together. This is an unsigned development build.
- `git diff --check`: passed; all changes remain uncommitted.

The full historical 620-test coverage gate has not been rerun for this UI-only
change; current results do not replace the original Phase 4 coverage evidence.

## Native advanced-settings checkbox follow-up

Focused accessibility fix on 2026-10-13. `wx.CheckBox` and a hidden `wx.Panel`
replace `wx.CollapsiblePane`; the native control supplies its checkbox role,
label and checked state. Validation reveals advanced fields and synchronizes
the checkbox. Existing configuration services and secret handling are unchanged.
POT/PO catalogs are refreshed and the German MO is compiled locally.

- `uv run --locked pytest -q tests/test_remote_assistant.py tests/test_remote_native.py -k 'not real_remote'`:
  **15 passed, 4 deselected in 2.10 seconds**. English/German create/edit tests
  verify the real Windows `Button` class with `BS_CHECKBOX` style, native
  `BM_CLICK` activation and `BM_GETCHECK` state, initial hidden fields, repeated
  show/hide, retained focus/input/provider-question selection and Back/Next.
  Existing advanced-validation, cancellation and preservation regressions pass.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`:
  passed (180 files formatted); `uv run --locked pyright`: zero errors/warnings.
- `uv run --locked python scripts/translations.py extract`, `update`, `check`
  and `compile`: passed, **373 validated German messages**.
- `uv run --locked python scripts/rclone_policy.py`: passed.
- `uv run --locked bandit -r src -ll`: no medium/high findings, seven low
  findings. Rerun outside the sandbox after a uv-cache access-denied error.
- `git diff --check`: passed; changes remain uncommitted.

The full suite/coverage gate, real-rclone workflows, dependency audit, fresh
package build and manual NVDA/JAWS/physical-keyboard/scaling/high-contrast checks
were not rerun for this focused fix. Earlier package results above describe the
earlier artifact, which does not contain this checkbox change. Phase 4 remains
**Implementation complete — acceptance pending**.

## Native dropdown follow-up

Focused usability fix on 2026-10-13. Vendor and all other suggested-value fields
use `wx.Choice`, backed by Windows `CBS_DROPDOWNLIST`, without an edit field.
Existing nonexclusive values and defaults outside the suggested examples remain
selected and unchanged. Free values permitted by upstream are entered separately
through Details / Custom value (German: Eigener Wert); Cancel preserves input,
and Next retains typed validation. File pickers also work with suggested values.
Booleans/exclusive choices offer no custom input; secrets remain password fields.
Provider-variant changes use native selection events. Persistent adjacent labels,
secret preservation and configuration services retain their existing contracts.

Main changes: `ui/option_input.py`, `tests/test_native_choices.py`, native
provider-event regressions, POT/PO/MO resources, the plan, ADR and acceptance
procedure. There are no dependency or lockfile changes.

- `uv run --locked pytest -q tests/test_native_choices.py tests/test_remote_assistant.py tests/test_remote_native.py`:
  **34 passed in 150.76 seconds**. Real Windows controls verify dropdown styles,
  adjacent labels, English/German choices, defaults, existing custom values,
  removal, custom-value cancellation/validation, protected secrets and file
  selection. Actual external rclone **1.75.2 Windows amd64** supplies WebDAV
  metadata; native worker CRUD/connection workflows pass in both languages
  and protection modes with disposable files and isolated credential namespaces.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`:
  passed (181 files); `uv run --locked pyright`: zero errors/warnings.
- `uv run --locked python scripts/translations.py extract`, `update`, `check`
  and `compile`: passed, **374 complete German messages**, compiled MO refreshed.
- `uv run --locked python scripts/rclone_policy.py` and `uv lock --check`: passed.
- `uv run --locked bandit -r src -ll`: no medium/high findings, seven existing
  low findings. `uv run --locked pip-audit --skip-editable`: no known vulnerabilities.
- Sandbox uv-cache access failures were retried successfully with normal
  authorized access. The external version probe also passed there after a sandbox
  Windows DLL-load failure; actual output confirms 1.75.2 despite its older directory name.
- `git diff --check`: passed; changes remain uncommitted.

The full suite/coverage gate and fresh package build were not rerun for this
focused change. Retained packages do not contain this dropdown refinement.
Manual NVDA/JAWS, physical-keyboard/scaling/high-contrast and clean-machine checks
remain unrun; no live cloud account was used. Phase 4 remains
**Implementation complete — acceptance pending**.

## German connection terminology follow-up

Focused wording correction on 2026-10-13. The native type picker now says
"Choose connection type" / "Verbindungstyp wählen" and instructs the user to
choose a connection type. German application text consistently uses
"Verbindung"/"Verbindungen" in tabs, menus, configuration lists, assistant help,
warnings, errors and selectable diagnostics. Backend columns and assistant
summaries use "Verbindungstyp". Technical keys, identities, user-defined names
and explicitly English upstream metadata remain unchanged.

Main changes: `ui/remote_workflows.py`, POT/PO and regenerated local MO,
`tests/test_localization.py`, `tests/test_remote_assistant.py`, localization
policy and manual acceptance procedure. Native controls, mnemonic navigation,
source identity and security services retain their existing behavior.

- `uv run --locked python scripts/translations.py extract`, `update`, `check`
  and `compile`: passed, **374 validated German messages**.
- `uv run --locked pytest -q tests/test_localization.py tests/test_remote_assistant.py tests/test_remote_native.py -k 'not real_remote'`:
  **34 passed, 4 deselected**. Every active German catalog entry is checked for
  terminology and its compiled runtime translation. Real English/German native
  picker tests cover selection, cancellation, unchanged provider/scope identity
  and focus restoration; assistant/checkbox/provider-choice regressions pass.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`:
  passed (181 files); `uv run --locked pyright`: zero errors/warnings.
- `uv run --locked bandit -r src -ll`: no medium/high findings; seven low findings.
- `git diff --check`: passed; changes remain uncommitted.

The full coverage gate, real-rclone integration, dependency audit, fresh package
and manual NVDA/JAWS, keyboard/scaling/high-contrast acceptance were not rerun
for this wording fix. Retained packages do not include it. Phase 4 remains
**Implementation complete — acceptance pending**.

## English remote terminology follow-up

Date: 2026-10-13. Replace 24 English application messages' connection wording
with Remote/Remotes, including menus, provider selection, assistant labels,
help, review and test results. Existing German translations are retained exactly.
The download recovery hint still refers to an actual network connection.
This supersedes earlier English captions recorded in this document.

- `uv run --locked pytest -q tests/test_localization.py tests/test_remote_assistant.py tests/test_connection_results_native.py tests/test_ui_layout.py tests/test_remote_native.py -k 'not real_remote'`:
  **59 passed, 4 deselected**. Includes English/German native selection,
  cancellation, assistant titles/save labels, result dialogs and focus checks,
  plus a catalog-wide terminology regression with an explicit network exception.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`,
  `uv run --locked pyright` and `git diff --check`: passed.
- `uv run --locked python scripts/translations.py extract`, `update`, `check`
  and `compile`: passed, **380 validated German messages**, no fuzzy/missing
  entries, placeholder errors or extraction drift. Runtime MO regenerated.
- `uv run --locked bandit -r src -ll`: no medium/high findings; seven low findings.

No security/service changes. Native labels, mnemonics and shortcuts are retained.
Fresh package, real-remote integration and manual NVDA/JAWS checks were not run
for this text-only change. Phase statuses and prior acceptance remain unchanged.

## Read-only remote-name focus fix

Date: 2026-10-14. The editing assistant's single-line read-only name was excluded
from keyboard navigation by wxMSW, so Tab could focus its identity panel instead.
The name control now overrides `AcceptsFocusFromKeyboard` using the ordinary
native `AcceptsFocus` policy. It remains a labelled Windows edit with the original
value and read-only state; changing a name still uses the separate rename action.
The installed dependency is wxPython 4.3.1 / wxWidgets 3.3.3. The
[wxWidgets implementation](https://github.com/wxWidgets/wxWidgets/blob/master/src/msw/textctrl.cpp)
documents the single-line read-only exclusion; reproduction and correction were
verified against the locked installed version rather than inferred from that link.

Main changes: `ui/remote_form.py`, `tests/test_remote_name_native.py`, changelog,
phase register and manual accessibility procedure. No service, credential,
configuration-write or localization-message changes. Existing English/German
labels and catalog resources are retained; no explicit accessible-name override.

- Before the fix, `uv run --locked pytest -q tests/test_remote_name_native.py`:
  **2 failed, 2 passed**. Both edit cases rejected keyboard focus; Add passed.
- After the fix, the same command: **4 passed**. Real modal Windows controls
  verify initial name focus, Tab/Shift+Tab, Next/Back, adjacent translated label,
  native Edit class, tab-stop/read-only styles, and rejected typing while editing.
- `uv run --locked pytest -q tests/test_remote_name_native.py tests/test_remote_assistant.py tests/test_remote_setup_native.py tests/test_remote_native.py tests/test_phase5_native.py`:
  **51 passed in 387.28 seconds**. Includes real worker CRUD/connection workflows
  in both languages/protection modes, Crypt dependency review, controlled OAuth
  setup, cancellation and failure/redaction regressions with disposable fixtures.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`:
  passed (210 files). `uv run --locked pyright`: zero errors/warnings.
- `uv run --locked python scripts/translations.py check` and `compile`:
  passed, **420 validated German messages**; compiled MO refreshed. Compilation
  was retried with normal authorized access after sandbox uv-cache denial.
- `uv run --locked bandit -r src -ll`: no medium/high findings; eight low hints.
- `git diff --check`: passed; changes remain uncommitted.

Manual NVDA/JAWS, physical keyboard, scaling/high contrast, fresh package and full
coverage/dependency-audit gates have not been rerun for this focused fix. Native
navigation tests do not establish spoken screen-reader output. Phase statuses
remain unchanged; Phase 5 remains **Implementation complete — acceptance pending**.

## Checkbox-only settings page focus fix

Focused correction on 2026-10-16 with CPython 3.15.0 / wxPython 4.3.2.
On Next from Name, providers such as Dropbox can show only the advanced-settings
and browser-sign-in checkboxes. The heading and page visibility already updated,
but `RemoteForm.show_step()` fell back to Next when no provider input was visible.
It now focuses the native advanced-settings checkbox. Tab then reaches the browser
preference; Back restores the labelled name and repeated Next restores settings
focus. Visible provider fields and Crypt targets retain their existing focus.
The rule is generic and does not inspect provider names.

Main changes: `src/btclone/ui/remote_form.py` and
`tests/test_remote_settings_focus_native.py`. Modal Windows tests activate the
actual Next button with `BM_CLICK`, check translated headings/page visibility,
focus after event processing, Tab/Shift+Tab and repeated Back/Next. Cases cover
create/edit in English/German with no fields, hidden fields, collapsed advanced
fields and normal basic inputs. Real selected rclone metadata additionally covers
Dropbox without cloud contact or provider authorization.

Executed verification:

- Before the fix, the new synthetic native cases reproduced the defect:
  **12 failed, four passed**, four real-metadata cases deselected. The normal
  basic-field controls passed while all checkbox-only cases retained button focus.
- `uv run --locked pytest -q --no-cov tests/test_remote_settings_focus_native.py`:
  **20 passed in 15.08s** after the fix, including actual external rclone
  **1.75.2** Dropbox metadata. No live Dropbox authorization was started.
- `uv run --locked python scripts/check.py --quick --tests tests/test_remote_settings_focus_native.py tests/test_remote_name_native.py tests/test_remote_assistant.py tests/test_remote_setup_native.py tests/test_phase5_native.py`:
  passed, **594 fast tests** and **65 selected native/integration tests in 220.08s**.
  The selected cases include existing Crypt/OAuth, deferred-save, Back/Cancel,
  error/redaction, source/protection and English/German workflows. Ruff lint/format
  (233 files), strict Pyright (zero errors/warnings), rclone policy, all **420 German
  messages**, catalog compilation and Bandit passed (zero medium/high, eight low
  findings). Log: `target/remote-settings-focus-check.log`.
- A direct runtime probe confirmed CPython **3.15.0 x64**, wxPython **4.3.2** and
  wxWidgets **3.3.4**. The quick command was retried with normal local access after
  a sandbox uv-cache access-denied error; the rclone version probe also required
  a retry after a sandbox DLL-load failure. Both retries passed.
- `git diff --check`: passed. Changes remain uncommitted.

There are no new application messages or catalog changes. Native checkbox labels,
roles and states are retained. This focus-only change does not alter credentials,
configuration writes, protection or source handling. Fresh package, physical
keyboard, NVDA/JAWS, scaling/high-contrast and live-account acceptance remain
unrun. Full coverage/dependency-audit acceptance and phase status are unchanged;
the separate main-window focus failure recorded in
[runtime verification](RUNTIME_UPDATE_VALIDATION.md) remains unresolved.

Manual scenario: edit a Dropbox remote, activate Next from Name, confirm speech
and focus identify the advanced-settings checkbox, navigate to browser sign-in,
then use Back/Next. Repeat when adding, in both languages and the packaged build.

## Saved password masks

Editing populates the existing password directly in its native protected field,
masked with asterisks. There is no separate saved-password display or extra
keyboard stop. Unchanged/reverted values submit nothing; partial edits and new
values submit the actual password. Clearing a loaded optional password removes
it; required passwords still need valid input. Native Windows UTF-16 masking
and editing semantics apply. Existing empty/absent and unsupported passwords
receive English/German guidance. An unsupported value stays blank and preserved
unless explicitly replaced or removed through Details. Only rclone's
`IsPassword` metadata selects prefilled password controls; tokens/private keys
and other concealed values remain hidden.
See [implementation and evidence](PASSWORD_MASK_VALIDATION.md).

Manual acceptance: edit WebDAV/SFTP/FTP and Crypt definitions in both languages
and config protection modes. Verify the native password label and protected state,
no spoken plaintext, partial edits, empty/unknown values, replacements, Back,
explicit clearing/removal/reversal and Cancel. Verify long values under scaling/high
contrast in source and packaged builds. Fresh NVDA/JAWS acceptance remains unrun.

## Manual acceptance

The 2026-10-14 Save refinement removes the extra configuration-path confirmation
from final remote Save and Configuration > Save through rclone. Save authorizes
writing to the selected binding. Draft preparation, Back/Cancel, immutable config
identity, revision checks, same-mode backup, protection validation and conflict
rejection retain their behavior. Independent editors/token writers still need to
pause during writes; destructive/restore/protection and Crypt warnings remain.

Main changes: `ui/remote_setup.py`, `ui/config_operations.py`, native regressions,
POT/PO and compiled MO, implementation plan, ADRs and accessibility instructions.
English/German now avoid the redundant modal focus interruption.

- `uv run --locked pytest -q tests/test_config_native.py tests/test_remote_setup_native.py tests/test_phase5_native.py tests/test_localization.py`:
  **42 passed**. Actual native English/German controls and real rclone saves
  confirm no path-consent callback is invoked. Remote publication covers all
  three sources and both protection modes with disposable OAuth peers, preserves
  unrelated definitions and the selected path/mode, and retains Back/Cancel,
  external-change failures, classified errors and focus behavior.
- `uv run --locked pytest -q tests/test_remote_drafts.py tests/test_remote_setup_cancel.py tests/test_remote_faults.py`:
  **35 passed**. Real source/protection matrix and negative paths retain rejection
  of stale authority, external/candidate changes, expiry, lost credentials and
  save without a validated draft, plus cancellation and interrupted recovery.
  Plaintext draft/save operation does not access the credential store.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`:
  passed, 209 files formatted. `uv run --locked pyright`: zero errors/warnings.
- `uv run --locked python scripts/translations.py extract`, `update`, `check`
  and `compile`: passed; **420 validated German messages**, with the two unused
  Save-confirmation captions retired. No missing/fuzzy entries or extraction drift.
- `uv run --locked bandit -r src -ll`: no medium/high findings, eight low hints.
  A later Ruff rerun hit sandbox uv-cache denial; both Ruff checks passed with
  normal authorized local access.
- `git diff --check`: passed. Changes remain uncommitted.

Full coverage/dependency audit, fresh package and manual NVDA/JAWS, physical
keyboard, scaling/high-contrast and live-account checks were not rerun for this
focused change. Existing packages predate it. Phase statuses remain unchanged;
Phase 5 remains **Implementation complete — acceptance pending**.

The 2026-10-14 OAuth refinement supersedes the earlier post-save continuation
layout: creation/editing keeps the assistant open for rclone's provider questions
and browser sign-in. Next from settings starts provider preparation and, with the
default browser preference, supported authorization before review. The final
review uses Save; its validated draft remains private until that explicit action.
Back/Cancel discards the draft. Optional client IDs/secrets/tokens move to advanced settings,
without a provider allowlist or inferred OAuth support. See
[current validation](PHASE5_VALIDATION.md) and
[keyboard/screen-reader steps](PHASE5_ACCESSIBILITY.md).

Fresh NVDA/JAWS, physical keyboard, 100/150/200% scaling, high contrast and packaged
assistant acceptance remain unrun. Follow `PHASE4_ACCESSIBILITY.md`, including
field Details focus, blank saved secrets, Back/Cancel, collapsed sections,
selectable validation and review. Previous phase accessibility acceptance does
not automatically accept this changed workflow. Clean-machine/fresh-session
gates remain pending; no live cloud account is used for this focused change.
