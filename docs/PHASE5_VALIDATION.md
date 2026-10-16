# Phase 5 validation

Current follow-up (2026-10-16): the user confirmed green NVDA and real-account
OAuth sign-in, cancellation, reauthorization and token renewal. The corrected
native test driver passed the unchanged full gate: 1,130 tests and one known
privileged-link skip, 93.17% coverage and all required quality/security stages.
Phase 5 is complete under the agreed development-phase scope; deferred release
checks remain separate and Phase 6 is not started. See
[current findings, commands and limits](NATIVE_TEST_STABILITY_VALIDATION.md).
The dated results and pending statements below retain their historical context.

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Date: 2026-10-14. Status: Implementation complete — acceptance pending.

The user confirmed the preceding NVDA tests are green on 2026-10-14 and
authorized Phase 5. Phase 4 is closed under the agreed acceptance scope;
unrecorded JAWS/scaling/clean-machine checks are not inferred to have passed.

## Implemented

- Genuine Crypt setup/edit with native underlying-remote/path selection,
  filename/directory options, private passwords/salt, loss-of-access confirmation,
  exact key preservation and distinct configuration/content encryption.
- Crypt/alias/chunker dependency graphs, nested dependents and trust checks,
  cycles/missing/unknown semantics blocked, reviewed rename propagation,
  restricted deletion and UUID-preserving transaction/recovery.
- Real rclone OAuth browser continuations, async job/status observation,
  private-loopback browser opening, reauthorization, actual cancellation/timeout,
  same-mode token persistence and rejection of shared-file changes.
- Native selectable progress and dependency details, menu/context parity,
  English source and German catalogs. No later-phase mounts or transfers UI.

## Actual integration evidence

Selected external rclone: 1.75.2, Windows amd64. CPython 3.14.7 x64,
wxPython 4.3.1, existing locked environment. Disposable workspace files,
unique test-only Windows vault namespaces and loopback test servers are used.
No production configuration, provider account, cloud data or installed driver
is modified. All commands below are manually invoked local commands.

- `uv run --locked pytest -q tests/test_phase5_remotes.py tests/test_remote_graph.py`:
  25 passed; `target/phase5-crypt-final.log`. Six source/protection combinations
  cover Crypt creation, actual encrypted bytes/names, round trip, wrong keys,
  clone, nested graph rename, UUID/key preservation, protection conversion and
  plaintext without keyring. Actual writable WebDAV proves both protection modes.
- `uv run --locked pytest -q tests/test_phase5_oauth.py`:
  10 passed; `target/phase5-oauth.log`. Real rclone against controlled OAuth peers:
  all source/protection combinations, token exchange, reauthorization, original
  preservation, cancellation, expiry, denied consent and external-write rejection.
  The loopback peers simulate provider HTTP endpoints only; they do not prove
  live account acceptance or replace rclone's OAuth implementation.
- `uv run --locked pytest -q tests/test_phase5_recovery.py`:
  7 passed; `target/phase5-recovery.log`. Dependent-write failures, shared-file
  conflicts, post-file SQLite failure and exact-byte graph/UUID reconciliation
  in both modes; cycle/missing-target rejection before a write.
- `uv run --locked pytest -q tests/test_phase5_boundaries.py tests/test_remote_graph.py`:
  41 passed. Untrusted browser URLs/job identities/output, output limits,
  cancellation/deadlines, missing targets and crypt confirmation/unsafe options.
- Babel extraction/update/check/compile: 410 messages validated after the initial
  Phase 5 implementation. Final full-gate results are recorded below.
- Focused follow-ups: two actual saved-token copy/rename cases in both modes
  passed (`target/phase5-token-copy.log`); three actual late-cancel, missing-unlock
  and redacted-token-question cases passed (`target/phase5-late-cancel.log`).
  The late cancellation happens after token exchange and before publication;
  original bytes remain unchanged. Final catalogs validate 412 messages.
- The final continuation follow-up passed seven real password/OAuth cases after
  splitting the step driver (`target/phase5-continuations-verified.log`). Password
  continuations use authenticated `core/obscure` JSON and actually authenticate
  to the disposable FTP server in both protection modes. Empty/malformed encoding
  responses preserve the original and abandon the private candidate.
- The focused native lifetime follow-up passed ten tests under coverage
  (`target/phase5-native-lifetime-verified.log`). The test fixture now waits for
  actual timer events and always releases dialogs/sizers before frame teardown;
  `wx.TimerEvent` is abstract and must not be constructed by a test.

Bandit has no medium/high finding. Its eight low hints were reviewed without
suppression: held validated `shell=False` child execution/imports, clearing a
random RC password, an existing post-commit non-null binding assertion, and the
ephemeral `config_refresh_token = "false"` boolean choice (not a password).
The dependency audit reports no known vulnerabilities and excludes only the
editable manager distribution as documented.

## Full quality and package results

`uv run --locked python scripts/check.py` completed with exit code 0:

- Ruff lint and format (204 files), strict Pyright, compatibility policy and
  Babel validation/compilation passed; all 412 German messages are validated.
- Pytest: **769 passed, 1 skipped** in 2,247.76 seconds. The skipped native
  symbolic-link check requires privileges unavailable on this host.
- Measured coverage: **5,430/5,859 lines (92.68%)**. Complete production inventory
  passed, with every non-UI module at least 95%. The new graph, Crypt, OAuth,
  continuation, setup-state and editor modules are measured at 100%.
- Bandit: no medium/high findings; the eight low hints are reviewed above.
  Dependency audit: no known vulnerabilities (`--skip-editable` excludes the
  manager distribution itself).

Evidence: `target/phase5-acceptance-quality.log`,
`target/phase5-acceptance-quality.exit` and `target/coverage.json`.
This completed run supersedes the earlier interrupted run, the stale-source
coverage run and the native test-fixture teardown failure; those runs are not
reported as successful gates.

`uv run --locked python scripts/package.py --smoke --output-dir
"dist/phase5-2026-10-14 ü"` completed with exit code 0:

- PyInstaller Onedir artifact: `<historical-delivery>`,
  1,964 files, complete `_internal`, Phase 5 manifest, catalog, license notices,
  build-environment SBOM and hashed compatibility policy. External rclone and
  WinFsp are absent. The `build.incomplete` marker is removed only on success.
- Two English/German startup smokes and three damaged-catalog recovery smokes
  passed. Four plaintext and four encrypted configuration startup checks passed.
- Four cold metadata/graph probes each verified three real definitions,
  one Crypt remote and two dependency edges; four identity restarts retained the
  original local remote UUID. Plaintext cold probes did not load keyring.
- Actual packaged password-helper delivery, cross-config UUID delivery and
  deleted-credential rejection passed; unlock-password disk-leak checks passed.

Evidence: `target/phase5-package.log`, `target/phase5-package.exit`,
`dist/phase5-2026-10-14 ü/package-evidence.json` and
`target/phase3-package-06ec1cc0-5781-4629-8954-6ee3c6f0e793/package-config-evidence.json`.
The retained fixture directory name is historical; its evidence belongs to
this Phase 5 build. This is an unsigned development artifact for manual acceptance.

## Manual acceptance still pending

- New Crypt selector, warnings, dependency rename preview, private token/code
  continuations and OAuth cancellation/reopen/focus with physical keyboard and
  NVDA in English/German, including the new package.
- JAWS when available, high contrast and text expansion/scaling.
- An authorized live OAuth test account: complete/cancel/deny/expire/reauthorize,
  automatic token refresh with protection preserved, and provider-specific browser
  page accessibility. No live test account was supplied or used.
- The previously deferred disposable Windows/clean-machine/relogin gates remain
  deferred/unrun, not passed. Existing private/native acceptance scope is retained.

Unknown wrapper semantics remain a deliberate fail-closed supported limitation.
Independent writers must stop during a confirmed mutation. A Crypt clone shares
its target and keys. This phase does not claim an offline engine, mounts or a
file-manager GUI.

## Inline OAuth setup follow-up

Date: 2026-10-14. Focused refinement; phase status is unchanged.
The ordering described here is superseded by the early-initialization correction
below. These recorded checks belong to the preceding development build.

Creation/editing now keeps the native assistant open through rclone's actual
provider continuations. Continue setup leads to inline questions or Sign in with
browser, rather than closing an apparent save and opening several more dialogs.
Optional client IDs/secrets/tokens remain under advanced settings; required
credentials stay required. Browser support is inferred only from the actual
`config_is_local` boolean question, never a backend allowlist. The manual-token
alternative remains private. Review, progress and errors show no submitted
credentials, authorization commands or provider error bodies. Worker cancellation
and the publication gate cover non-OAuth steps too. Source paths, protection,
same-mode backups, current unrelated tokens and conflict/recovery rules are kept.

Actual manually invoked checks:

- `uv run --locked pytest -q tests/test_remote_assistant.py tests/test_native_choices.py tests/test_phase5_native.py tests/test_remote_native.py`:
  **45 passed**. Real native forms, ordinary creation/editing, Crypt confirmation,
  existing OAuth progress, menus, focus and English/German controls. Modal test
  decisions now continue through the real worker instead of returning early.
- `uv run --locked pytest -q tests/test_remote_setup_native.py tests/test_phase5_oauth.py tests/test_phase5_boundaries.py tests/test_localization.py`:
  **68 passed**. Fourteen new inline-native cases include all six source/protection
  combinations with real rclone 1.75.2 and disposable OAuth HTTP peers, reopening,
  cancel/window close, denial, expiry, external-change rejection, private manual
  tokens and arbitrary provider choices/retry questions. Existing exchange,
  reauthorization, redaction and API/URL/job ownership boundaries also pass.
  The initial new matrix had two fixture assertions incorrectly assuming a token
  in an empty private config. Its fixture now contains an unrelated definition,
  and the test compares the complete original definition snapshot after setup.
- `uv run --locked pytest -q tests/test_remote_setup_native.py -k 'expiry or arbitrary_questions'`:
  **2 passed, 12 deselected** after adding a setup-specific timeout recovery
  message. Native failures remain selectable and private input is cleared.
- `uv run --locked pytest -q tests/test_remote_setup_native.py`:
  **14 passed** on the final source after focusing the reviewable status at the
  start of each worker request. Background timer updates do not move focus.
- `uv run --locked pytest -q tests/test_remote_setup_cancel.py tests/test_remotes.py tests/test_remote_faults.py tests/test_remote_review_regressions.py`:
  **43 passed**. New real non-OAuth late-cancellation and pending-question tests
  cover both protection modes. Ordinary CRUD covers all source/protection modes;
  candidate faults, stale scope, missing APIs and sensitive-field preservation
  remain guarded. The initial invocation was blocked before pytest by an access
  denial in the sandbox's uv interpreter cache; the normal-access rerun passed.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`,
  `uv run --locked pyright`, Babel extract/update/check/compile and
  `uv run --locked bandit -r src -ll`: passed. Current catalogs contain **422**
  validated German messages; no missing/fuzzy entries or extraction drift.
  Bandit has no medium/high findings (eight existing reviewed low hints).
  Strict Pyright reports zero errors/warnings; Ruff format checks 207 files.
  `git diff --check` also passed. Changes remain uncommitted.

`uv run --locked python scripts/package.py --smoke --output-dir 'dist/oauth-inline-final-2026-10-14'`:
**passed**. Fresh PyInstaller Onedir, 1,964 files, complete `_internal`, no bundled
rclone/WinFsp. Two English/German startup and three damaged-catalog smokes passed,
as did four plaintext/four encrypted configuration starts, four cold metadata
probes and four identity restarts. Packaged credential-helper rejection and
cross-config identity checks passed. Evidence: `target/oauth-inline-final-package.log`,
`dist/oauth-inline-final-2026-10-14/package-evidence.json` and its referenced isolated
configuration evidence. This final build includes the status-focus correction
and supersedes the preceding `dist/oauth-inline-2026-10-14` development build.
Both package runs passed; only the final build is recommended for new acceptance.
This is an unsigned development build.

The full coverage gate and dependency audit were not rerun for this focused
change; the lockfile is unchanged. Fresh manual NVDA/JAWS, physical keyboard,
scaling/high contrast and authorized live-provider account acceptance remain
pending, including the new package. Real rclone with controlled HTTP peers is
integration evidence, not live-account or screen-reader acceptance. The separately
owned reauthorization menu progress dialog is retained.

## Early OAuth initialization and explicit draft save

Date: 2026-10-14. This corrects the preceding ordering: Next from remote settings,
including expanded advanced settings, now starts real provider preparation before
review or any Save action. The labelled automatic-browser preference defaults to
enabled and explains Next's behavior. Only rclone's actual boolean `config_is_local`
continuation can start sign-in; disabling the preference keeps explicit browser
and private manual-token alternatives. Provider-specific prerequisites remain
real questions. No provider allowlist or application-owned OAuth clients/endpoints
are introduced.

Authorization completion produces a validated private draft. Review/Save follows;
the bound original stays unchanged until explicit Save and quiet-writer consent.
Saving revalidates the draft hash, protection, credentials, lifetime and original
revision. Back/Cancel abandons the draft; Back preserves entered settings and
starts fresh setup on the next attempt. The pre-intent journal blocks unrelated
manager operations, and restart reconciliation never publishes an unfinished
draft. Native creation/editor callbacks leave the result-timer handler through
`wx.CallAfter` before entering the modal setup loop, permitting worker delivery.

Actual manually invoked checks:

- `uv run --locked pytest -q tests/test_remote_drafts.py tests/test_remote_setup_cancel.py tests/test_remote_faults.py`:
  **35 passed**. Both protection modes and all sources cover explicit save and
  source/mode preservation. Negative cases cover late cancellation, expiry,
  changed draft bytes, external changes, lost unlock credentials, pre-intent
  restart and save without a validated draft. Plaintext never accesses keyring.
  The initial six draft tests mistakenly attempted listing while a draft journal
  was active. Corrected tests explicitly require that guard and inspect the
  unchanged original read-only; the final complete rerun passed.

- `uv run --locked pytest -q tests/test_remote_setup_native.py tests/test_remote_assistant.py tests/test_phase5_native.py tests/test_remote_native.py`:
  **47 passed**; `target/oauth-on-next-native.log`. Six source/protection cases
  start authorization on Next with no entered client ID, client secret or token,
  using real rclone and controlled OAuth peers. The original remains unchanged
  both during authorization and after token exchange, until explicit Save.
  Cancellation after sign-in, Back/Cancel, declined save consent, non-OAuth
  preparation, native menus, focus and English/German behavior are covered.
  This completed run supersedes two interrupted native runs. The modal test's
  wait condition now includes the open form: idle worker time while reviewing
  is not completed workflow time. A separate one-case menu reproduction passed
  before the final full native selection.
- `uv run --locked pytest -q tests/test_localization.py tests/test_remote_models.py tests/test_phase5_boundaries.py`:
  **112 passed**. Model/input validation, catalogs and existing OAuth ownership,
  URL, job, cancellation and boundary guards remain valid.
- Ruff lint/format, strict Pyright, Babel extract/update/check/compile and
  Bandit passed. Format checks cover 209 files; Pyright has zero errors/warnings.
  All **422** German messages validate without missing/fuzzy entries, placeholder
  errors or extraction drift. Bandit has no medium/high findings (the same eight
  reviewed low hints). `git diff --check` passed; changes remain uncommitted.

`uv run --locked python scripts/package.py --smoke --output-dir 'dist/oauth-on-next-2026-10-14'`:
**passed**. Fresh PyInstaller Onedir, 1,964 files and complete `_internal`; external
rclone/WinFsp remain absent. English/German startup, damaged-catalog recovery,
plaintext/encrypted configuration, metadata/identity and credential-helper package
checks passed. Evidence: `target/oauth-on-next-package.log` and
`dist/oauth-on-next-2026-10-14/package-evidence.json`, including its referenced
isolated configuration evidence. This unsigned development build supersedes the
preceding `oauth-inline` builds for acceptance of the corrected ordering.
Fresh manual NVDA/JAWS, physical keyboard, scaling/high contrast and live-provider
account acceptance remain pending. The earlier full coverage and dependency audit
were not rerun for this focused correction; no lockfile change was made. Phase 5
remains **Implementation complete — acceptance pending**.
