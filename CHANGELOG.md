# Changelog

## 2026-11-09 — Add the English user manual

- Translate the German manual using the actual English interface labels.
- Include both offline manuals in the Windows packages and open the appropriate
  edition from Help. Generate the contents in each manual's language.
- Quick checks passed 2,806 general and 46 focused package and native menu
  cases. The Windows installer built successfully with both manuals in its
  validated payload.

## 2026-11-09 — Correct and clarify the German user manual

- Match German menu and dialog labels. Clarify configuration recovery, mount
  recovery, transfer previews, version backups, Bisync and scheduled execution.
- Generate a single linked contents list in the offline HTML without showing a
  placeholder in the Markdown view.
- Ruff, mypy, catalog checks and Bandit passed. Of 2,804 quick tests, 2,737
  passed in the sandbox and all 67 failures passed on rerun outside it. All
  42 package tests passed outside the sandbox, including the offline manual.

## 2026-11-09 — Correct first-run instructions in the German user manual

- Describe the automatically opened Installations and Configuration dialogs,
  including selecting an existing rclone executable and setting up a
  configuration when none is active.
- Eight native startup cases and the offline HTML test passed. The quick
  suite stopped when Windows denied hardlink creation in a Bisync test. That
  case passed outside the sandbox.

## 2026-11-09 — Simplify the German user manual

- Focus the installation and removal instructions on Windows Setup. Generate
  the linked table of contents from section headings when building the offline
  HTML manual.
- Quick checks passed 2,804 general and 44 focused cases. The Windows installer
  built successfully and its payload passed package validation.

## 2026-11-09 — Add the German user manual

- Document installation, configuration, remotes, mounts, transfers, schedules,
  accessibility, backups and recovery in `docs/manual-de.md`.
- Link the Markdown manual from the README and include a standalone HTML version
  in both Windows packages. Open it offline from the Help menu.
- Quick checks passed 2,803 general and 44 focused cases. Both Windows builds
  passed package validation, and the extracted portable build started in English.

## 2026-11-09 — Remove the portable README from application builds

- Drop the standalone portable README from the installer and optional ZIP.
  Keep the scheduling guide and license notices in both packages.
- The installer build and focused package tests passed.

## 2026-11-09 — Offer complete user-data removal during uninstall

- Add an English and German default-No prompt for removing owned btClone data.
  Confirmed removal discards retained VFS cache writes along with settings,
  profiles, managed configurations, backups and exact unlock credentials.
- Track custom cache leaves across profile edits and deletion. Preserve external
  configurations, unrelated files and shared cache parents. Stop uninstall on
  cleanup failure and retain the program for retry.
- Quick checks passed 2,801 general tests and 29 focused tests, including the
  Inno Setup retry and all mount-recovery cases. The complete package smoke
  passed and the build produced the updated Windows setup executable.

## 2026-11-09 — Build a per-user Windows installer

- Build a Windows x64 Inno Setup 7 executable by default using the former btText
  installer as the basis. Keep the portable ZIP available through `--portable-only`.
- Install the checked PyInstaller payload with English and German setup screens,
  a Start menu shortcut and an optional desktop shortcut. Update in place after
  full application Exit. Uninstall preserves user data and external dependencies.
- Check compilation, install, upgrade and uninstall with disposable payloads,
  including the running-application guard and preservation of unrelated files.
- Quick checks passed 2,797 general and five focused tests. The full package
  smoke passed with Inno Setup 7.1.1. An isolated installation with the final
  payload matched all 2,009 application files and passed English startup,
  running-application guards and uninstall with state preservation.

## 2026-11-09 — Complete focus and cleanup verification

- The locked full check ran all 4,154 cases. Seven cases failed against stale
  SFTP trust, remote menu and startup expectations. The current collection
  preserves all original case IDs. All seven corrected cases passed their
  targeted reruns; twelve new protection cases also passed. Final inventory:
  4,134 passed and 32 skipped, with no remaining test failures. Skips: twelve
  folder mounts blocked by RedirectionGuard, eleven refused junction traversals
  (error 448), and nine unavailable native symlinks (error 1314).
- Exercise malformed cleanup metadata, work-file ownership and receipt swaps,
  invalid Bisync preview names, failed SSH trust publication and bounded public
  key delivery on a real Windows pipe without authentication. Keep the original
  full-run and rerun evidence separate. Coverage combined from those executions
  was 96.19%; every security/domain module met its 95% threshold. Ruff, mypy,
  both catalog checks and compilation, Bandit, pip-audit, and the complete
  package smoke passed. Inventory and coverage evidence:
  `target/checks/focus-cleanup-final/`.

## 2026-11-09 — Update configuration and native mount regression fixtures

- Exercise public backend identifiers in the actual Remotes list and check that
  invalid identifiers and private values stay undisclosed. Use the current
  configuration details summary for redaction checks. Preserve all six source/
  protection pairs, stable remote IDs and unchanged configuration bytes.
- Exercise backup capacity with real retention and a protected restore source,
  rather than mocking the retired backup-list limit. Verify the original copy
  and record are retained and the rejected new file is removed. The isolated
  integration case passed in `target/checks/retention-boundary-current/`.
- Supply the Activity writer to native mount menu/problem fixtures and register
  native window cleanup before dependent setup. The old setup errors preceded
  a native access violation in the full attempt. The corrected metadata, menu,
  problem and following Activity cases ran in one process: 111 passed in
  `target/checks/native-fixtures-current/`. No production behavior changes.
- Verify trust for a Crypt-wrapped SFTP remote with a real local server and an
  untrusted host key. The former test expected the retired btClone precheck.
  The selected rclone rejects the key before authentication, and btClone
  leaves the live configuration unchanged, cleans the snapshot and continues
  to redact inline secrets. The corrected case passed with coverage in
  `target/checks/nested-sftp-trust/`.
- Update the native remote menu parity check for SSH trust and verify that a
  missing saved rclone triggers discovery without changing the saved choice.
  All 18 menu and startup cases passed in
  `target/checks/current-native-menu-startup/`.

## 2026-11-09 — Exercise measured ETA over a longer real transfer

- Keep the real bandwidth limit and assertions for positive, decreasing ETA.
  The former payload could produce two equal positive samples followed directly
  by zero. Give rclone enough bytes to report distinct positive integer seconds;
  retain exact payload, terminal metrics, history and unchanged config checks.
- The measured pre-fix sequence reproduced the failure (2, 2, then 0 seconds).
  All six source/protection cases passed the revised three-worker run in
  `target/checks/transfer-eta-sampling/`. Runtime behavior is unchanged.

## 2026-11-09 — Verify packaged schedule history by its run

- Check the actual scheduled transfer run ID in a native multiline read-only
  history control. The former heading check timed out after the dialog layout
  changed, despite a successful automatic transfer. Share the bounded native
  edit-text reader with the packaged transfer smoke. Keep exact bytes,
  unchanged configuration, native dialog and restart/no-replay assertions.
- Verification: the targeted schedule probe passed all six source/protection
  pairs, then the complete `scripts/package.py --smoke` run passed. The verified
  ZIP is in `target/focus-cleanup-package/`; package evidence is in
  `target/package-7a19a9af31624ab3b2d629e007c2d59e/package-evidence.json`.

## 2026-11-09 — Keep mount workflows runnable under RedirectionGuard

- Use real automatic drive mounts for source/protection, VFS, recovery, login,
  concurrent-transfer and native delivery/focus workflows, including the
  packaged desktop smoke. Read effective launch targets for file checks instead
  of interpreting the saved automatic choice as a path.
- Keep these drive-using workflows serial; remove stale directory-only parallel
  approvals, including config-refresh cases already using drives. Keep explicit
  directory round-trip/restart coverage and skip only those success cases when
  Windows blocks folder mounts. Retain real prelaunch rejection tests and all
  payload, ownership, cache, consent and focus assertions. No production policy
  or mitigation settings change.
- Verification: the targeted drive workflow run passed 16 cases; one explicit
  folder case skipped under RedirectionGuard. The eight folder-policy tests
  passed, including real rejection before launch. Evidence:
  `target/checks/mount-workflow-drive-regression/` and
  `target/checks/e17a9fee022a4846a047d45e609f0186/`. The full diagnostic attempt
  with the old fixtures was stopped after it reproduced folder-policy failures;
  it provides no complete test or coverage result.
- Check positive linked-configuration fixtures for actual junction traversal
  before moving the disposable file. All six require a usable junction and
  explicitly skip on Windows error 448. The negative transfer-junction guard
  still runs and passed the targeted comparison. The intervening full attempt
  with the old linked fixtures was also stopped without accepting its results.

## 2026-11-09 — Preserve navigation during transfer startup

- Stop the late mount-check callback from moving keyboard focus back to the
  transfer profile list after the user navigates to history or Activity. On
  preview/review dismissal, focus the list only when it is visible and enabled
  in the active frame. A start via the main menu from Activity keeps that page's
  focus. Preserve action and execution safeguards.
- Reproduce both paths against the old behavior. Cover history, Activity, the
  global menu and unchanged profile-list focus with real plaintext/encrypted
  transfers. Extend failure-only diagnostics with foreground
  process/thread/class, never window titles, values or process command lines.
  The earlier unmodified comparison also reproduced a separate focus failure
  while SpeedCommander was in the foreground; do not reclaim focus from other
  applications to conceal interference. No translated messages change.
- Verification: both pre-fix focus regressions failed on the hidden native list.
  The final serial selection passed all 31 cases including the eight real
  focus workflows and both live-mount edit cases. Evidence:
  `target/checks/transfer-focus-repro/`,
  `target/checks/transfer-global-focus-repro/`, and
  `target/checks/transfer-focus-final/`.

## 2026-11-09 — Unlink configuration work files before readers close

- Remove verified disposable file names using POSIX disposition on the already
  held Windows handle. Legacy deletion left the name until the last reader
  closed, causing error 145 when removing a remote draft/snapshot directory
  after the one-second retry expired. Existing delete-sharing readers keep
  their streams; cleanup no longer depends on when they release the file.
- Retain identity/hash/link, read-only and sharing checks, nonrecursive removal
  and unknown-child preservation. Fall back on the same handle only when the
  filesystem rejects the extended disposition as unsupported. The legacy
  bounded nonempty-directory retry remains available.
- Reproduce error 145 with a real held reader before the fix. Check live-reader
  cleanup through publication, cancelled drafts and read-only connection tests
  across all six source/protection pairs, with unchanged live configuration
  bytes and no retained work files. Credentials and localized text are unchanged.
- Verification: 13 file-handle tests, six real source/protection cases with
  held readers and all 50 parallel connection cases passed with six workers.
  The latest locked quick check passed 2,779 tests, with five Windows junction
  skips (error 448), plus Ruff, mypy, catalog checks/compilation and Bandit.
  Evidence: `target/checks/owned-readers/`,
  `target/checks/627d087dc0fa47d1beb3b822905fcfd5/focused/parallel.xml`, and
  `target/checks/e17a9fee022a4846a047d45e609f0186/`.

## 2026-11-08 — Raise configuration storage limits to 256 MiB

- Raise configuration-file, configuration-metadata and shared RC payload limits
  from 16 to 256 MiB (268,435,456 bytes). Share the byte policy with verified
  file deletion so larger backups/work files can still be safely removed.
- Retain SQLite growth enforcement, hashes, held identities, private permissions,
  source/protection policies and existing backup/journal retention budgets.
  Add real file/database regressions above the previous cap and oversized-file
  preservation checks; keep negative-path tests efficient with injected quotas.
- Update the specification, ADR, known limitations and test guidance. No schema,
  credential, native accessibility or English/German message changes are needed.
- Verification: locked `scripts/check.py --quick --tests` passed Ruff lint/format,
  strict mypy, application/upstream catalog validation/compilation, Bandit,
  2,771 fast tests and 83 selected configuration/storage cases. The selection
  includes real 17-MiB RC round trips and startup/reload across all six
  source/protection pairs, capacity failures, retention and work-file cleanup.
  Five known junction cases skipped with Windows error 448 in the fast group;
  one native symlink case skipped with Windows error 1314 in the focused group.
  Fast cases overlap the focused selection. Evidence:
  `target/checks/e0a4dfb28c1f49f19f4ab1b506e76f3a/`.
  No full suite, coverage/dependency audit, native UI run or package build was run.

## 2026-11-08 — Refresh known limitations against current behavior

- Remove historical success summaries, the resolved transfer-menu readiness
  note and a reference to a removed smoke-build directory from known limitations.
  Keep dated verification evidence in this changelog and current procedures in
  Testing; consolidate duplicate RedirectionGuard and Activity persistence notes.
- Retain unresolved native focus and parallel SFTP cleanup failures. Clarify that
  the 16-MiB bound applies to configuration files and the configuration database,
  and distinguish retained work-file review from normal cleanup/retention.
  Preserve the unsigned-build limitation under portable deployment.
- Verification: reviewed owning code, tests, ADRs and recorded local evidence;
  checked local Markdown link targets and `git diff --check`. Runtime behavior,
  security, native accessibility and English/German catalogs are unchanged.
  No automated tests, quality suite or package build was run for this
  documentation-only change.

## 2026-11-08 — Expand German rclone metadata translations

- Expand the German rclone-specific catalog from 81 to 654 entries using public,
  configuration-free metadata from the installed external rclone 1.76.0.
  Add 249 labels, 219 help texts, 49 choice labels, 52 example explanations and
  four provider descriptions; preserve every existing translation.
- Cover all basic and advanced field labels/help in that metadata for crypt,
  FTP, SFTP, WebDAV, local storage, Google Drive, OneDrive and Dropbox. Add
  further labels for S3, B2, SMB, HTTP, Alias, Union and Combine. Preserve
  backend-specific meanings, security caveats and canonical option values.
  Native controls and their keyboard/accessibility behavior are unchanged;
  translated captions also feed accessible names and selectable field details.
  Unknown/changed upstream text still uses English, with original help available.
- Document catalog scope and source-review verification. Compile the updated
  MO resource; no configuration, credential, process or persistence behavior
  changes. A local metadata audit confirms exact source/context matches for all
  573 additions and complete field-label/help coverage for the eight providers.
- Verification: locked `scripts/check.py --quick` passed Ruff lint/format,
  strict mypy, application/rclone catalog validation/compilation, Bandit and
  2,767 fast tests. Five known junction cases skipped with Windows error 448.
  After final catalog refinements, rclone validation/compilation and all 66
  existing metadata/localization/catalog tests passed again. Evidence:
  `target/checks/fc8cab86391e4ce0a4789742342316e2/` and
  `target/rclone-catalog/audit.json`. No full suite, native/integration run,
  coverage/dependency audit or package build was run for this catalog change.

## 2026-11-08 — Restructure the README around application use

- Follow btText's introductory structure with a feature overview, accessibility,
  installation and first-use steps, requirements, source startup, verification,
  packaging and project layout. Link detailed workflows to the existing guides.
- Preserve configuration/protection, external-dependency, transfer and portable
  storage guidance without duplicating implementation history. Runtime behavior,
  security, native accessibility and English/German catalogs are unchanged.
- Verification: reviewed documented commands against the current scripts and
  checked local Markdown link targets and whitespace. No automated tests,
  quality suite or package build was run for this documentation-only change.

## 2026-11-08 — Remove unused Activity and hotkey state

- Remove the test-only `OperationActivity.retry_ready` property and the unread
  `HotkeyInput.dialog` reference. Retry admission remains owned by `_claim()`;
  native event bindings retain their existing dialog callbacks.
- Check retry/backoff through actual flush results, write counts and retained
  history instead of the removed property. Runtime behavior, security,
  accessibility and English/German messages are unchanged.
- Verification: locked `scripts/check.py --quick --tests` passed Ruff lint/format,
  strict mypy, application/upstream catalog validation/compilation, Bandit,
  2,767 fast tests and both selected native preferences/hotkey regressions.
  Five known junction cases skipped with Windows error 448 in the fast group;
  no selected native cases skipped. Evidence:
  `target/checks/e2b34be931a14bdc908a9afe492c26c1/`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Remove retired additions-only transfer execution

- Remove the unused additions-only option from transfer launch APIs and the
  `--ignore-existing` argument branch. Manual and scheduled transfers use the
  ordinary reviewed profile, including its overwrite, move and sync behavior.
- Preserve validated historical mode metadata, English/German run details and
  interrupted-run recovery without a schema migration or read-time rewrite.
  Add legacy-history, invalid-record and command-isolation regressions; existing
  source, credential, confirmation and native accessibility policies remain.
- Verification: locked `scripts/check.py --quick --tests` passed Ruff lint/format,
  strict mypy, application/upstream catalog validation/compilation, Bandit,
  2,767 fast tests (including 17 new regressions), 28 real transfer/scheduling
  cases and six native transfer workflows. The real matrices cover all six
  source/protection pairs, COPY overwrites, MOVE/SYNC, cancellation, invalidated
  review, missing credentials, deletion limits and backups. Five known junction
  cases skipped with Windows error 448 in the fast group; no selected real or
  native cases skipped. Evidence:
  `target/checks/caac0629018d4e9788ee74e24b77de79/verification-summary.json`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Remove the unused transfer review fallback dialog

- Require the transfer controller in `confirm_transfer` and always open the
  existing native `TransferReviewDialog`. Remove the unreachable summary-only
  replacement while preserving explicit start/refresh/cancel results, timer
  cleanup and focus restoration.
- Move the selectable-summary and Cancel-default regression onto the actual
  modal review, including its readiness guard and all three results. Retain real
  preview/Bisync workflow coverage. Refresh English/German catalog references;
  no messages, storage, credential or transfer safety policies change.
- Verification: locked `scripts/check.py --quick --tests` passed Ruff lint/format,
  strict mypy, application/upstream catalog validation/compilation, Bandit,
  2,750 fast tests and all 23 selected native cases. The selection included the
  migrated modal case plus `test_preview_native.py`,
  `test_transfer_review_release_native.py` and `test_bisync_native.py`, covering
  real previews/released authority across all six source/protection pairs.
  Five known junction cases skipped with Windows error 448 in the fast group;
  no selected native cases skipped. Evidence:
  `target/checks/246934eba4e04a049ed911c390e6521a/`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Distinguish reauthorization conflicts before and after write intent

- Correct the native external-edit expectations to match the documented draft
  boundary: a source change detected before live-write intent leaves
  no pending journal, preserves the external bytes and discards the unused draft.
  Assert that the live-write adapter was never called.
- Add plaintext/encrypted late-edit cases using the real held-file comparison
  after durable intent. Preserve the external update, same-mode candidate and
  journal, including after startup reload. Production transaction, credential,
  accessibility and English/German localization behavior are unchanged.
- Remove the resolved journal-assertion mismatch from known limitations and
  document verification of both conflict boundaries.
- Release the old native draft owner in the in-process restart fixture, retaining
  the draft and all restart assertions without leaking a locked receipt into
  test teardown.
- Verification: locked quick checks passed Ruff lint/format, strict mypy,
  application/upstream catalog validation/compilation, Bandit and 2,750 fast
  tests. Five known junction cases skipped with Windows error 448. All 18 native
  reauthorization cases passed, including both corrected early-conflict cases
  and both late-conflict/recovery cases. The initial broader selection then
  stopped on the old restart fixture's locked receipt; after correcting its
  ownership lifetime, all 33 draft/publication cases passed in the focused rerun.
  The two publication unit cases overlap the fast group. Evidence:
  `target/checks/402913fb3f9141dc8eda4c6cea907c21/` and
  `target/checks/def034d665c54eb4be9bbd1d637c8fdd/verification-summary.json`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Restore remote setup after rejected worker steps

- Route worker admission failures through the setup assistant's safe result
  presentation. Restore Cancel, clear busy/authorization/navigation state and
  focus the existing selectable error status instead of leaving a locked dialog.
- Retain any draft for explicit worker-side cancellation. A rejected cleanup
  never resubmits itself, publishes changes or closes before cleanup completes.
- Add queue-saturation/executor-failure regressions for preparation, answers,
  save, Back and Cancel, plus native plaintext/encrypted draft-preservation cases.
  Reuse existing English/German messages; configuration/credential storage and
  process cancellation policies are unchanged.
- Verification: locked `scripts/check.py --quick` passed Ruff lint/format,
  strict mypy, application/upstream catalog validation/compilation, Bandit and
  2,750 fast tests, including all 12 new delivery regressions. Five known
  junction cases skipped with Windows error 448. The focused native setup and
  reauthorization selection passed 42 cases, including all eight new admission
  failure cases. Both existing `external_write` reauthorization cases failed
  their retained-`commit_intent` assertion; the changed source is rejected before
  write intent, preserving the live edit. Both failures were reproduced with
  the unchanged `RemoteSetup` from HEAD; see `docs/KNOWN_LIMITATIONS.md`.
  Evidence: `target/checks/eba429648c504e2284e5d26007ccf1f5/` and
  `target/checks/remote-setup-delivery-focused/`, with the encrypted follow-up in
  `target/checks/remote-setup-delivery-encrypted/`. No tests were weakened.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Keep mount observations independent of Activity I/O

- Queue coalesced mount faults/recovery through the existing Activity writer,
  sharing its 200-event bound, retry/backoff and bounded shutdown. Deliver
  observations immediately; a stalled log write cannot occupy the application
  worker or block subsequent service requests.
- Preserve original queued events and retry the latest unqueued mount state on
  saturation. Use the existing selectable English/German Activity storage warning
  without focus changes, raw diagnostics or changes to mount recovery/cache data.
- Add shared-queue, failed/stalled-write and native focus/recovery regressions.
  Activity-specific native cases use automatic drive targets, retaining all
  focus/cache/recovery assertions independently of folder-junction policy.
- Verification: locked quick components passed Ruff lint/format, strict mypy,
  application/upstream catalog validation/compilation and 2,738 fast tests; five
  known junction cases skipped with Windows error 448. All six real
  source/protection token-refresh cases and nine native cases passed, including
  both stalled-writer cases. The extended selection stopped on the unchanged
  slow-poll folder-mount prerequisite (`mount_redirection`); three further cases
  were not reached. The separately run Bandit check passed with no medium/high
  findings. Evidence:
  `target/checks/fe2a8fcc8ae34f74ba7b2f54b84fc044/verification-summary.json`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Show transfer save status only while saving

- Hide the native save-status label and field when opening or editing a profile
  and after failed storage. Show and focus them only while a save is pending;
  relayout the dialog without leaving empty space for the hidden status.
- Keep selectable error details and draft/focus restoration. Refresh the
  English/German catalogs and cover initial, pending and failed visibility in
  the existing native create/edit/correction/cancel workflow.
- Verification: locked `scripts/check.py --quick --tests
  tests/test_transfer_save_native.py::test_native_transfer_save_failure_correction_and_cancel`
  passed Ruff lint/format, strict mypy, application/upstream catalog checks and
  compilation, Bandit, 2,735 fast tests and both native protection-mode cases.
  Five known junction cases skipped with Windows error 448. Evidence:
  `target/checks/35b15d5642874d8180f8f1746884842c/`.
  No full suite, coverage/dependency audit or package build was run for this UI change.

## 2026-11-08 — Deliver saved transfer results independently of Activity I/O

- Queue operation results before log I/O, using one bounded Activity-only writer.
  Preserve terminal results across readback/render/action-enablement faults,
  revoke stale configuration readiness and report safe errors without replay.
- Keep logging retries/history and bounded shutdown; busy peer logging writes
  fail safely rather than waiting for a blocked handler.
- Add a persistent English/German read-only save status to the native transfer
  editor, retain failure drafts/focus and close successful saves directly.
- Verification: locked quick checks passed Ruff lint/format, strict mypy,
  application/upstream catalog validation/compilation, Bandit, 2,735 fast tests
  and all 69 selected cases (54 native; 15 overlap the fast group). Five known
  junction cases skipped with Windows error 448. Independent pip-audit found
  no known vulnerabilities. Evidence:
  `target/checks/cf5b65460ef34993a08135190c0b3f09/verification-summary.json`.
  The full check stopped after eight passing integration cases on two existing
  folder-mount outage cases with `mount_redirection`; the additional native
  mount-activity case failed at the same prerequisite. Coverage acceptance was
  not reached. Evidence: `target/checks/f3db509df45348f8a70ecd0889c02fda/`.
  No test was weakened and no package build was run.

## 2026-11-08 — Distinguish failed previews from partial transfers

- Show failed/cancelled preview states without warnings about partially completed
  transfers. Failed preview guidance states that no transfer was started and
  directs users to recorded errors and a fresh preview; actual-run warnings stay.
- Apply the shared English/German presentation to profile status, history and
  selectable error details, preserving diagnostics, focus and execution guards.
- Verification: locked `scripts/check.py --quick --tests
  tests/test_transfer_failures_native.py` passed Ruff lint/format, strict mypy,
  application/upstream catalog validation/compilation, Bandit, 2,719 fast tests
  and both native failure-dialog cases. Five known junction cases skipped with
  Windows error 448. Evidence: `target/checks/c6e7a85f88ff4b5fb9f8e6af12e306af/`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Check remote publication results in optimized Python

- Replace the publication-result assertion with an explicit binding check and
  the existing typed configuration-recovery error. A missing commit binding
  cannot produce a successful remote result when Python assertions are disabled.
- Cover missing and valid commit readbacks; reuse existing English/German
  recovery text and native error presentation without new strings or controls.
- Verification: locked `scripts/check.py --quick --tests
  tests/test_remotes.py::test_real_crud_modes_sources` passed Ruff lint/format,
  strict mypy, catalog validation/compilation, Bandit, 2,697 fast tests and all
  six real source/protection CRUD cases. Five known junction cases skipped with
  Windows error 448. Both regression cases also passed under `python -O -m
  pytest tests/test_remote_publication.py`. The unfiltered Bandit scan has no
  B101 finding and retains 14 low findings, with none medium/high. Evidence:
  `target/checks/52e7099fd2c64814a5fc500f8195f8d5/` and
  `target/checks/publication-bandit.json`.
  No full suite, coverage/dependency audit, native UI run or package build was run.

## 2026-11-08 — Separate saved configurations from cleanup warnings

- Preserve the successful result after verified file and durable metadata/journal
  commit when candidate, empty-directory, receipt or creation-seed cleanup fails.
  Keep write, validation and metadata failures on the existing recovery path.
- Show an English/German cleanup warning in native configuration/remote status
  and selectable technical details, directing users to Work files without a
  repeated write or focus change. Include the warning in export details without
  adopting the exported file as the active configuration.
- Keep deletion checks, retained evidence and credential/protection rules.
  Add real source/protection regression cases and native status/focus coverage.
- Verification: locked quick checks passed Ruff lint/format, strict mypy,
  application/upstream catalog validation/compilation and Bandit; 2,695 fast
  tests passed and five known junction cases skipped with Windows error 448.
  The focused selection passed all 96 cases, including all six source/protection
  pairs, cleanup warnings, pre-commit recovery, native selectable details and
  focus. Fast cases overlap that selection. Final quick checks additionally
  covered direct filesystem access failures. Evidence:
  `target/checks/7d602697e32247ee8b6894094a4cfcbf/` and
  `target/checks/cleanup-focused-2/`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Review and safely remove configuration work files

- Add Configuration > Work files with purpose, modification time, selectable
  path, active/recovery status and completed-transaction references. Provide
  explicit single-file removal and refresh using native controls, safe default
  and focus restoration, with complete English/German text.
- Track runtime authentication/creation files, remote drafts, connection-test
  copies and transaction candidates through restricted nonsecret receipts and
  native lifetime locks. Recheck provenance, file identity/hash, binding/backup
  and pending references before held-handle deletion. Preserve legacy/unknown
  entries, changed copies, links and unexpected children; never delete recursively.
- Remove receipts after normal cleanup and empty owned transaction folders after
  successful commits. Retain evidence after failures/crashes; review at most
  1,000 entries per listing and refresh after removal to expose further entries.
  No credential access, config-value display, source mutation or migration is
  required by maintenance.
- Verification: locked quick checks passed Ruff lint/format, strict mypy,
  application/upstream catalog validation/compilation and Bandit; 2,686 fast
  tests passed and five known junction cases skipped with Windows error 448.
  The final 65 focused cases passed, including process crashes, all six real
  source/protection pairs and native consent/cancellation/stale-review/focus
  checks. The broader earlier selection passed 157 cases with one privileged
  symlink skip. These selections overlap. Evidence:
  `target/checks/ea2b9ed803444a0789de3f07977ec3f6/` and
  `target/checks/work-files-focused-4/`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Rotate configuration backups and closed transactions automatically

- Keep the newest 100 eligible manager backups and 1,000 closed configuration
  transactions across bindings, automatically deleting the oldest owned copies
  and metadata. Also bound journal payloads to 8 MiB so large snapshots rotate
  before filling the 16-MiB database. Remove empty owned operation directories.
- Protect live/inactive bindings, pending recovery and the selected restore
  source. Verify exact file hashes and ownership paths; retain unknown children
  and report failed cleanup. Keep credential generations unchanged and clean up
  newly created backup files if registration fails.
- Explain automatic backup retention in the native backup dialog in English
  and German, preserving standard controls and keyboard behavior.
- Verification: locked quick checks passed Ruff lint/format, strict mypy,
  application/upstream catalog validation/compilation and Bandit; 2,657 fast
  tests and 96 focused configuration/storage/credential/native cases passed.
  Five junction cases skipped with Windows error 448 and one native symlink
  case with error 1314. Evidence:
  `target/checks/04d209e9089e44ea85635da824e43262/`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Use native labels without duplicated window names

- Remove redundant window-name assignments from 16 native fields, lists and
  the automatic-run checkbox in configuration, overview, installations,
  provider selection, transfers, SSH identity review and scheduling.
- Keep the existing visible English/German labels, label/control creation order,
  field-specific Details context and preview-row change notifications.
- Replace window-name assertions with native label-order checks and cover
  provider filtering with matching and empty results. No credential, persistence
  or transfer behavior changes are involved.
- Verification: Ruff lint/format, strict mypy, application/upstream catalog
  validation/compilation and Bandit passed; 2,640 fast tests passed with five
  junction cases skipped because Windows reports error 448. Across two focused
  runs, 22 of 23 native cases passed. The remaining missing-rclone startup case
  also times out with the unchanged UI modules from HEAD: its fixture forbids
  the automatic candidate search already implemented by the service.
  Evidence: `target/checks/0cef18dc50cb4b73b51ca14fa1ce7d3f/` and
  `target/test-runs/a8777caea974428c833f96bb11b1bf5d/`.
  No full suite, coverage/dependency audit or package build was run.

## 2026-11-08 — Review and permanently trust SSH host keys

- Add native SSH host-key review from the Remotes menu/context menu and a
  connection test's trust-failure dialog. Display the endpoint, full public key,
  SHA256 fingerprint and available previous fingerprints; require explicit
  consent with Cancel as the default. Include complete German translations.
- Retrieve the negotiated key without login, backend credentials, private keys
  or SSH-agent access in a bounded, cancellable owned helper process. Move the
  already locked Paramiko 5.1.0 from development to runtime dependencies.
  Reject configured proxies before network contact; external SSH and host-CA
  enrollment remain unsupported by this direct public-key review.
- Persist exactly the reviewed key through existing same-mode backup and remote
  transactions. Preserve source, protection, credentials, unrelated options and
  UUIDs. Explain the switch from a known-hosts setting to a per-remote pin,
  leaving shared files untouched, and disable automatic first-use acceptance.
  The same workflow supports explicit trust after a server key changes.
- Reject expired approval, external changes, missing credentials and active
  workloads. Cover a further key change between review and save: only the
  reviewed key is saved, and the changed server still fails verification.
- Add real rotating-SFTP regressions across all six source/protection pairs,
  native menu/result-dialog consent/cancellation/focus checks and a windowed
  package-helper probe. Extend the standard package smoke with that probe.
- Verification: `uv run --locked python scripts/check.py --quick --workers 1
  --tests tests/test_remote_host_trust.py` passed 2,640 fast tests (five Windows
  junction skips with error 448) and all 19 selected cases, including 13 real
  SFTP cases; the six fast cases overlap the quick layer. The related command
  with `--tests tests/test_remote_host_trust_native.py tests/test_remote_native.py
  tests/test_remote_connections.py tests/test_remote_safety.py` passed all 37
  selected cases. Ruff, format, strict mypy, application/upstream catalog checks
  and compilation, and Bandit passed. `uv run --locked pip-audit --local
  --skip-editable` found no known vulnerabilities.
  Evidence: `target/checks/91a68e92cd274d1fbcab0f9008ce46fc/` and
  `target/checks/4b2f9a0bdb4d4a2e9e9406e5b0b3db21/`.
- `uv run --locked python scripts/package.py --output-dir
  dist/ssh-host-trust-2026-11-08` built the 2,009-file ZIP. The standalone
  `scripts/verify_ssh_host_key_package.py` probe passed against its extracted
  windowed executable with no authentication. Evidence:
  `target/package-9a67609553704715a1169412357322f3/package-evidence.json` and
  `target/ssh-package-30c97428100e4c2b93d71207cb371d11/evidence.json`.
  No full-suite coverage run or complete package smoke was run.

## 2026-11-07 — Follow rclone's SFTP host-key policy

- Remove btClone's additional SFTP host-key requirement for connection tests,
  mounts and transfers. Delegate default behavior, `known_hosts_file = none`
  and host-key pinning to the selected rclone; retain configured trust failures.
- Preserve live configuration bytes during read-only tests, including pinning.
  Update English/German native help and retain existing keyboard controls.
- Add real local SFTP regressions for default/disabled/pinning modes across all
  source/protection pairs, explicit trust failures and mount/transfer preparation.
- Verification on 2026-11-07/08: Ruff, format, mypy, catalog checks/compilation and
  Bandit passed. The quick layer passed 2,619 tests; five Windows junction cases
  skipped with error 448. All 55 selected integration cases have passing evidence
  across the focused runs (22 SFTP host-policy cases plus a 33-case serial run).
  Two parallel selections stopped at intermittent Windows error 145 during
  remote-draft cleanup; no single combined check passed. The interrupted serial
  attempt has no completion evidence and is not counted. Commands:
  `uv run --locked python scripts/check.py --quick --workers 3 --tests
  tests/test_remote_test_trust.py tests/test_remote_connections.py
  tests/test_remote_safety.py`, followed by
  `uv run --locked python scripts/test_runner.py --workers 1 --keep-going --tests
  tests/test_remote_connections.py tests/test_remote_safety.py
  tests/test_remote_test_trust.py::test_nested_external_ssh_command_is_rejected_before_listing`
  and separate `uv run --locked bandit -r src -ll`.
  Evidence: `target/checks/86622f1fc12648ebadbaa69af124c1a8/sftp-verification-summary.json`
  and `target/test-runs/c6bef40db3e74027bdfd1f9a85a44edc/`.
  No full suite, coverage/dependency audit, native workflow run or package build.

## 2026-11-07 — Search automatically when the selected rclone is missing

- Search existing Windows discovery sources automatically when the saved rclone
  executable is missing, including at startup. Show validated alternatives in
  Installations immediately and retain explicit Use selection before switching.
- Preserve the saved path on empty results or search failure. Reuse the bounded
  background worker, native controls and existing English/German status messages.
- Add service and real native relocation regressions for automatic discovery,
  no replacement, failed searches and selection preservation.
- `uv run --locked python scripts/check.py --quick --tests
  tests/test_dependencies.py tests/test_parser_failures.py tests/test_services.py
  tests/test_dependency_rescan_native.py tests/test_native.py
  tests/test_config_native.py` passed with the installed rclone on the test
  process PATH: 2,587 fast cases and all 50 selected cases. Five junction cases
  were skipped because Windows blocks traversal with error 448. Ruff, mypy,
  catalog validation/compilation and Bandit passed. Evidence:
  `target/checks/f584c3b4c25940feb326944af1e4bcd1/`.
  No full coverage/dependency audit or package build was run.

## 2026-11-07 — Refresh Windows PATH during rclone discovery

- Read the current Windows user/system PATH for every candidate search, so
  external PATH changes are visible without restarting btClone. Do not retain
  removed inherited entries, change global/process environments or silently
  replace the saved executable. Report Windows environment-read failures.
- Retain local-path filtering, bounded discovery and explicit selection; add
  regressions for refreshed paths, removed entries and API/token failures.
- Reuse existing native controls and English/German error/status messages;
  restore the initiating control's focus after failed searches as well.
- `uv run --locked python scripts/check.py --quick --tests
  tests/test_dependencies.py tests/test_parser_failures.py tests/test_services.py
  tests/test_dependency_rescan_native.py tests/test_native.py
  tests/test_config_native.py` passed: 2,585 fast cases (five junction cases
  skipped because Windows blocks traversal with error 448) and all 44 selected cases, including real rclone 1.76.0 and
  native workflows. Ruff, mypy, catalog validation/compilation and Bandit passed.
  Evidence: `target/checks/a595bccaa3694affb3fe3b39d561888e/`.
  No full coverage/dependency audit or package build was run.

## 2026-11-07 — Respect RedirectionGuard in mount preflight and tests

- Read the process's Windows RedirectionGuard policy before reserving a folder
  for launch. Enforced protection now gives an actionable English/German error
  before starting rclone or saving mount intent, instead of a readiness timeout.
  Drive-letter mounts remain available. Never change Windows mitigation policy
  or retarget an interrupted mount/cache automatically.
- Strengthen the junction safety regression to assert rejection without following
  the link, including a dangling target. Run token-refresh integration through
  actual drive mounts across all source/protection pairs; keep private source
  fixtures and separate negative permission/privacy guards.
- The documented quick check with the affected test selection passed 2,581 fast
  cases and 97 focused cases, including all ten previously failing cases. Five
  fast junction cases and 13 focused cases skipped for RedirectionGuard/native
  symlink privileges (overlapping selections, not distinct totals). Ruff, mypy,
  catalog check/compile and Bandit passed. Evidence:
  `target/checks/fc8c06d80ab04df396b6a9dbd6c13ccb/`.
  No full coverage/dependency audit or package build was run.

## 2026-11-07 — Simplify application storage checks

- Allow ordinary settings, profile, schedule, binding metadata and log storage
  with inherited/default permissions, without requiring NTFS or a specific
  owner/ACL. Accept chosen directory junctions for nonsecret state and retain
  exclusive migration copies, SQLite validation and leaf-link rejection.
- Apply private directory/file policy only to sensitive copies, RC auth,
  preview/listing data and caches. Check persistent ACL support before writing
  sensitive bytes; preserve existing permissions and local credential storage.
- Add an actionable English/German error for sensitive storage without Windows
  file-permission support. Existing native error dialogs and controls are reused.
- Ruff, mypy, catalog validation/compilation and Bandit passed. The complete
  quick selection had 2,571 passes, five junction skips and one unchanged
  transfer-test failure (Windows error 448, also with the HEAD storage policy).
  Focused runs had 139 distinct passes and eight symlink skips; nine mount
  cases failed. Two representative HEAD-policy comparisons and both repeated
  stale-binding cases reached readiness timeouts. Token-only mount fixtures now
  use an explicitly private source directory, retaining permission-change guards.
- Evidence: `target/checks/cab986db023d402894c228ddc60e9333/`,
  `target/checks/12b2ea6353404e2f97066c2145cfb6de/`,
  `target/checks/fcd89d7c09374352981adbc5f35ad019/` and
  `target/checks/5458d71a5d1942bb855ea902eb4d1986/`.
  No full coverage/audit run, package build or physical exFAT/FAT check.

## 2026-11-07 — Separate remote drafts from configuration recovery

- Read the confirmed connections from rclone while provider setup and review
  work on a private draft. Record recovery intent and stable connection IDs
  together only when applying a validated change to the active file.
- At startup, archive older same-binding drafts with an unchanged original.
  Retain recovery for writes that may already have started.
- The locked quick checks passed 2,551 tests. Across the focused runs, 177
  distinct cases passed, including the native Dropbox cancellation, encrypted
  and plaintext recovery, mount refresh and transfer authorization. Evidence is
  in target/checks/aef8212c8f9e41188e425f286f347ef2/,
  target/checks/5d6faa35c7c74aad830533eb9c8a8aef/ and
  target/draft-workload-checks-da3c238897804b22b93ae07c31c59cd0/.

## 2026-11-07 — Keep connections visible after cancelling a remote edit

- Bind Cancel to the remote assistant's own button so it discards the draft
  even when another dialog has a Cancel button. The existing configuration and
  its connections remain available after cancellation and restart.
- All 2,555 quick tests and 58 focused native and integration cases passed,
  including Dropbox cancellation in both configuration protection modes.
  Evidence is in `target/checks/44c534dc81e94bcebdedd5df572b6c58/`.

## 2026-11-07 — Simplify the transfer schedule dialog

- Show the saved status and next local due time above the schedule settings.
  Display fields for the selected trigger and keep the automatic execution
  warning beside its checkbox in English and German.
- Give the saved profile and occurrence history separate native tabs. Keep
  draft values while navigating and validate only the selected trigger.
- The locked quick gate passed 2,555 tests and the focused native and
  integration selection passed 71 tests. Evidence is in
  `target/checks/51039857c2c1430e930cc2407ed0de53/`.

## 2026-11-07 — Streamline remote setup and editing

- Filter the native provider list by rclone abbreviation or displayed name.
  Keep the selected provider when it still matches and disable confirmation
  when the list has no matches.
- Open existing remotes at their settings, including for reauthorization.
  Preserve the redacted review and explicit Save. The new labels and
  guidance are available in English and German.
- The 2,555 quick tests passed outside the Windows sandbox. All 137
  selected native and integration cases passed across the initial run and
  a rerun after updating five outdated expectations. Evidence is in
  `target/checks/4b462dbdee1443f2812cfaf3d47683e3/` and
  `target/remote-assistant-recheck-b1ea219673b1459181b79d58566b44af/`.

## 2026-11-07 — Simplify mount and transfer profile editors

- Keep mount targets and VFS presets visible. Expand advanced settings for
  cache tuning, login mounting and recovery. Choosing Custom opens the section.
- Lead with the transfer operation and directories. Group filters, performance,
  checksums and backups in advanced settings. Show Sync's deletion limit only
  for Sync, and show both backup sides for Bisync.
- Preserve collapsed drafts, skip the inactive Sync limit when saving another
  transfer operation, and reveal advanced inputs that need correction. New
  controls and guidance are available in English and German.
- All 2,555 quick tests and 106 selected native and integration cases passed
  across the main run and focused reruns. The reruns verified the corrected
  English mnemonic and passed the intermittent Windows focus checks.
  Evidence is in `target/checks/f334f2ac987c4894bf1566b946d850ff/`,
  `target/profile-editors-recheck-de765ffb414b48759043f1fb2c7edc19/`,
  and `target/profile-editors-forms-d5d170bb1e7f45eb804ad6e37f11ded1/`.

## 2026-11-07 — Open configuration recovery from the affected view

- Show the configuration state in Remotes independently of connection tests.
  Remotes and Transfer profiles offer a direct action for unresolved configuration
  or rclone prerequisites in English and German.
- Transfer checks remain automatic and bounded. Recovery opens on request,
  and closing it returns focus to the action or the list when recovery succeeded.
- The locked quick checks passed 2,555 tests. All 89 focused cases passed
  across the initial run and the rerun after updating the first-start test
  to select the detected rclone explicitly. Evidence is in
  `target/checks/38b24829b5ca40f79c2811807a5fab96/`
  and `target/config-recovery-native-701eb77f168e4a85928694d232de5eb3/`.

## 2026-11-06 — Separate transfer profiles from run history

- Give transfer profiles and run history their own native tabs. Add direct
  profile creation and preview actions, use narrower profile columns, and
  select the profile after saving it.
- Give run history its own details action so that the selected run determines
  the result independently of the focused control. The new labels and
  guidance are available in English and German.
- Wait for observed row selection in the packaged transfer probe and resolve
  the start command by its caption. All four packaged transfer cases passed.
  Evidence is in `target/transfer-package-d5e997e2-50cc-4c7d-bd41-2584899cef3e/`.
- The locked quick gate passed 2,555 tests and the focused selection passed
  105 tests. Evidence is in `target/checks/99c3b183aaa2466e8487075b138937ec/`
  and `target/checks/389c75489c0844419ef2ebcd9d718938/`.

## 2026-11-06 — Preserve unavailable remote choices in profile editors

- Show an unavailable saved remote in the mount and transfer editors in English
  and German. Saving requires an explicit replacement for each affected
  endpoint still in use. Existing profiles keep their stored references until
  a replacement is saved.
- The locked quick gate passed 2,554 tests. The focused native and integration
  selection passed 32 tests, including seven new cases. Evidence is in
  `target/checks/e4ba981842ff430eaaf3bad8ea1c2ba2/`.

## 2026-11-06 — Simplify rclone installation details

- Remove the redundant ownership line from rclone installation details in
  English and German. Every rclone installation is managed externally.
- Static, catalog and security checks passed, along with 69 focused tests.
  The quick run stopped at a Windows hard-link permission error. The real
  rclone test could not start the installed executable in the test environment.

## 2026-11-06 — Simplify rclone installation selection

- Show the saved rclone above the candidate list and mark its row. Preserve a
  highlighted path across searches and show newly chosen files immediately.
- Use a flexible executable path column, clearer action labels, and contextual
  search and WinFsp messages in English and German.
- The locked quick gate passed 2,554 tests. The focused native, rclone and
  package regression selection passed 68 tests. Evidence is in
  `target/checks/d6307de13b744ebc8095c8ce004848e7/`.

## 2026-11-05 — Simplify configuration management

- Show the active file, protection and readiness in a compact Configuration
  dialog. Group source selection, backups and encryption in separate actions.
- Offer recovery next to the relevant status and move file rewrite and
  diagnostics to Technical details. Update English and German recovery guidance.
- The locked quick gate passed 2,554 tests. The focused native, rclone
  and package regression selection passed 263 tests (1 skipped). Evidence is in
  `target/checks/87b90d896eed4ae1849ca43e13dc89d8/`.

## 2026-11-05 — Continue startup to configuration selection

- Open Configuration after rclone is ready on interactive startup when no
  configuration is selected. The dialog can be dismissed and opened again
  through Tools > Configuration.
- The locked quick gate passed 2,554 tests, and 27 focused native and
  integration tests passed. Evidence is in
  `target/checks/195705cc308c431d88f12ecc5d23143f/`.

## 2026-11-05 — Remove manual verification guidance

- Remove manual verification checklists, screen-reader test instructions and
  related reporting duties from the repository documentation. The user owns
  manual verification. Keep accessibility requirements and automated test guidance.
- The locked quick gate passed 2,554 tests. All 97 checked local Markdown links
  resolved. Evidence is in `target/checks/45625aace9bc48cabf6617b483b1ef4e/`.

## 2026-11-05 — Remove project and build approval status

- Organize product requirements by workflow and remove the project status page.
  Keep technical requirements, test procedures and recorded results. The user
  decides when work or a build is ready.
- Remove the approval field from the local build manifest and report the checks
  actually run. Name test files and fixtures for their workflows.
- The quick checks passed 2,554 tests, and the focused selection passed 102
  tests, including eight real rclone Crypt workflows. Evidence is in
  `target/checks/9a779fd253af4a86ab989caf143e22c1/`.
- An isolated Windows build verified the portable ZIP and its 1,989 entries.
  The ZIP contains the updated bilingual instructions. Evidence is in
  `target/package-cdfc2c87e36a440ea44e27628f0f825d/package-evidence.json`.

## 2026-11-05 — Remove the portable release manifest

- Verify the complete portable ZIP against an in-memory SHA-256 inventory.
  Keep the archive checksum, build manifest and build-environment SBOM with
  the local build evidence. The extracted application check validates required
  files and rejects forbidden payloads.
- The quick gate passed 2,554 tests and 36 focused packaging tests.
  Evidence: `target/checks/1406b953476c4460bb5a575cdac35e0c/`.
- A Windows build produced a ZIP without the release manifest. The extracted
  application passed the structure check with 1,989 files.
  Evidence: `target/package-58fc018333894e5f9c82d0d049e188c5/package-evidence.json`.

## 2026-11-05 — Replace existing portable ZIPs after verification

- Replace the existing ZIP for the same version and platform atomically after
  the new ZIP passes verification. Keep the previous ZIP if the new build or
  ZIP verification fails.
- The quick gate passed 2,558 tests and 51 focused packaging tests.
  Evidence: `target/checks/508e4718edd1405aac25e6cb9c9e173f/`.
- A Windows build replaced an existing ZIP in a separate test directory, and
  the extracted package passed its 1,990-file inventory check.
  Evidence: `target/package-57f5026196e44e88939fb18a3e1a52af/package-evidence.json`.
  The full smoke run stopped at rclone validation and left the previous ZIP
  intact.

## 2026-11-05 — Keep build metadata outside the portable ZIP

- Store the build manifest and build-environment SBOM with the local build
  evidence under `target/package-<id>`. Ship the release manifest and license
  notices in the ZIP. Verify the extracted application against the release
  manifest.
- The quick gate passed 2,556 tests and 38 focused packaging tests.
  Evidence: `target/checks/c27a35b3cfb64ca28ae8a9e4633cbc36/`.
- Windows package smoke and the extracted package check passed. Verified the
  1,990 ZIP entries and archive checksum.
  Evidence: `target/package-a70d5f29b2414665955d0bcd79d0bd3a/package-evidence.json`.

## 2026-11-05 — Deliver the portable ZIP directly in dist

- Build and verify the onedir payload under `target` and remove it after
  publishing the verified Windows x64 ZIP directly in `dist`. Keep the
  SHA-256 and build evidence under `target` and preserve existing archives.
- The quick gate passed 2,556 tests and 38 focused package tests. The Windows
  package smoke passed for `dist/btClone-0.1-windows-x64.zip`.
  Evidence: `target/checks/ab43709357ca43e0aea1137736ed8279/` and
  `target/package-64893a6ace2642869a29c8be55654094/package-evidence.json`.

## 2026-11-05 — Discover additional language catalogs

- Discover compiled application and rclone locales for Preferences and system
  language matching. Preserve saved language codes when a resource is removed.
  Mark rclone-only locales and resolve fallback independently per domain.
- Discover added catalogs in the Windows, wheel and source distribution builds.
  Verify the compiled messages for each discovered rclone catalog.
- The quick gate passed 2,555 tests, 23 focused cases and static, catalog and
  Bandit checks. A disposable fr_CA catalog was verified in the wheel, source
  archive and the frozen runtime. The final Windows package passed its
  structure check. Transfer and scheduling smokes passed on separate retries
  after intermittent menu-readiness timeouts.
  Evidence: `target/checks/2f72f3cffd6f41419cad827cea07476f/`,
  `target/catalog-runtime-230ae751/evidence.json` and
  `dist/catalog-discovery-final/package-evidence.json`.

## 2026-11-05 — Localize Remote metadata and Mount cache modes

- Localize selected provider descriptions, field labels, help and choice labels
  from separate gettext catalogs. Generate translation entries from the
  selected rclone's public schema. Preserve original help and fall back to
  English for new or changed upstream text.
- Show localized VFS cache mode choices in Mount profiles and keep canonical
  modes for saved profiles and rclone arguments.
- Exported 4,427 entries from rclone 1.75.2 and checked live German help,
  changed-text fallback and canonical choice values. The quick gate passed
  2,551 tests, 44 focused native tests and all static, catalog and Bandit
  checks. The onedir package smoke passed.
  Evidence: `target/checks/444e13d6536f440abc8a9e780b2cebf4/` and
  `dist/localization-smoke-65168c5b/package-evidence.json`.

## 2026-11-05 — Cover Crypt option overrides within the six-pair save matrix

- Save Crypt through the native assistant once for every source/protection pair.
  Use provider defaults in five cases and override filename and directory-name
  encryption in the encrypted explicit-path case.
- Compare those two values in the staged and saved definitions against the
  provider defaults or the requested overrides. Verify that the saved binding
  retains its configuration ID, source, path and protection mode.
- The quick gate passed 2,544 tests and all static, catalog and security checks.
  All 13 selected native tests passed. The six Crypt save cases took 89.52
  seconds in total, compared with 99.25 seconds for the previous seven.
  Evidence: `target/checks/2460f27301c94e209ec0c9e1d1bbcf07/`.

## 2026-11-05 — Streamline native focus and Crypt assistant tests

- Check transfer action availability and focus on real native controls and
  worker completion using a prepared profile. Keep the real mount/transfer
  polling scenarios for both protection modes.
- Reduce repeated Remote dialog and settings-page combinations while keeping
  every launch origin, both cancellation stages, unavailable focus targets,
  read-only name navigation and a real Dropbox metadata case.
- Save Crypt defaults through the native assistant for all six source/protection
  pairs and save changed values in one additional case.
- The quick gate passed 2,544 tests and all static, catalog and security
  checks. All 44 selected tests passed serially in 4:21. The focused
  transfer-selection test took 0.39 seconds; the seven Crypt save cases took
  99.25 seconds in total. Evidence:
  `target/checks/ec42b3db9c50491caba2c2c112df6d09/`.

## 2026-11-05 — Speed up isolated integration and quick tests

- Run six directory-mount round trips and thirteen identical-file Move tests in
  the reviewed parallel group. Keep all twelve automatic-drive round trips
  serial and preserve all eighteen mount cases. Bound cleanup of owned Move
  processes and discard preview artifacts even after an assertion failure.
- Share one SQLite comparison history across the review, success and failure
  cases. Use a test clock for the wait on a real nonempty NTFS directory.
  The two focused files took 3.25 seconds, down from 6.27 seconds:
  `target/test-runs/52ce2e341d6846a6a90a08b48307082f/` and
  `target/test-runs/ad5552316c354eb5a732cbf1d3349abb/`.
- The quick gate passed 2,544 tests and all static, catalog and security
  checks. All 89 selected cases passed, including 34 in the six-worker group
  in 88.33 seconds. The 19 newly parallel cases previously accounted for
  224.88 seconds of serial case time in the full gate. The focused run does
  not measure a new full-gate duration.
  Evidence: `target/checks/4068f696a75448b1937885d4aa029790/`.

## 2026-11-05 — Run isolated directory-mount restart cases in parallel

- Share one crash-and-resume workflow across six source/protection cases with
  isolated directory mounts and two automatic-drive cases. Allow parallel
  execution for the directory cases only. Keep all eight real recovery cases,
  including explicit review, retained target/cache, exact upload and clean stop.
- Start the disposable crash worker in an owned Windows job for failure cleanup.
  Check that the mount is released before closing the outer test job.
- The quick gate passed 2,546 tests and all its static, catalog and security
  checks. The same 68 selected mount and runner tests passed with one and six
  workers. Collection and execution took 4:35 serially and 1:57 with the
  directory cases parallel, about 57% less elapsed time. Timing evidence:
  `target/test-runs/bd282d808a614740ba902c383d3cc0b8/` and
  `target/checks/ae86821cde184aa4abaedef216761c84/focused/`.

## 2026-11-05 — Coordinate same-user Windows vault operations

- Investigate a full-gate credential readback failure with isolated real parallel
  writes/deletes. Unique namespaces still share the Windows vault; uncoordinated
  cycles left test entries behind and eventually exhausted vault write resources.
  Clean only this investigation's exact test namespaces and retain diagnostics
  under `target/credential-adapter-*-summary.json`.
- Hold a private same-user global mutex around SecretStore read/write/delete
  operations and their confirmation, including source and packaged helpers.
  Bound acquisition to five seconds and missing new-write readback to one second;
  never repeat writes, accept another value or select a fallback backend.
  Plaintext workflows never acquire the mutex or initialize keyring.
- Add lock timeout/error/abandonment and write-confirmation regressions, plus six
  owned process trees performing 600 actual vault cycles and asserting complete
  exact-namespace cleanup. All 32 selected credential/persistence/helper tests
  passed: `target/test-runs/bef8e144b61748be8035bce60343e1c5/`. The independent
  integrated 600-cycle probe also passed without errors or retained entries:
  `target/credential-adapter-31d05e8c1f03-summary.json`.
- A fresh complete package smoke and independent 1,989-file structure/inventory
  check passed for `dist/beta-smoke-2026-11-05/`, including ordinary start,
  three catalog-recovery probes, configuration/helper, desktop/mount, transfers
  and all-six-pair scheduling. The portable ZIP passed the build's complete
  inventory verification; SHA-256 is
  `3876769a9badf71ad357050a3e1d1628e5742d353fb29db5d62f8311bede3ecb`.
  See the build's `package-evidence.json` for workflow evidence.
- The unchanged full locked quality gate passed 3,774 tests with nine native
  symlink skips (Windows error 1314) and no failures. Coverage is 96.04%; every
  non-UI security/domain module meets its 95% floor. Ruff, strict mypy (100 files),
  all 877 German messages, Bandit and the dependency audit passed, with no
  medium/high security findings or known dependency vulnerabilities. Evidence:
  `target/checks/06115887874040a08f95600d14c02004/`, including environment,
  tested-source hashes and `verification-summary.json`. All 447 recorded source,
  test, script, dependency and resource files remained unchanged through the
  full gate and final package verification. Earlier focused native checks also
  passed all 46 cases; historical focus failures did not recur with strict
  assertions retained, although their original cause remains unproven.
- The final locked quick gate also passed 2,546 tests:
  `target/checks/da3c8b29ce56443092e7dc94b13cccc7/`. Keyring backend, persistence,
  password delivery and English/German messages are unchanged.

## 2026-11-04 — Restore action readiness and wait for pending snapshot deletion

- Refresh native action availability after worker result delivery and queued
  continuations return to idle. Selecting a transfer during unrelated background
  work no longer leaves Review and start disabled indefinitely. Busy/closing,
  configuration and process safety checks remain in effect; focus is unchanged.
- Reproduce Windows snapshot cleanup failure with a real delete-pending file
  held by another reader. Retry only directory-not-empty for at most one second
  on the already verified directory handle. Preserve unknown children and fail
  immediately on other native errors, retaining their numeric cause.
- Add deterministic native selection/completion and real NTFS pending-delete
  regressions, plus negative cases for queued foreground work and native errors.
  Worker/queue regressions passed 20 cases; the affected native workflow files
  passed all 46 cases, including strict focus assertions; filesystem/RC checks
  passed 44 cases. Evidence: `target/test-runs/0f53b3a5f0aa476a85ee948f530d24ce/`,
  `target/test-runs/b173c4f7fcc7428c88f8e798844f2b48/` and
  `target/test-runs/fa9b1fed1f03481bbedaf6a666963b72/`.
- The initial full-suite run exposed the vault issue corrected above; fresh
  complete package verification subsequently passed. Runtime
  English/German messages, credential policy and data formats are unchanged.

## 2026-11-04 — Fix identical-file Move previews and completion reporting

- Reproduce rclone 1.75.2 emitting both a matching-file record and a report-error
  record for successful or dry-run-skipped identical-source removals. Correlate
  exact per-path pairs after both streams drain, retaining clean exit/zero-error
  checks, structured skipped-delete evidence for previews and measured deletion
  counts for actual runs. Genuine, missing, duplicate and ambiguous errors still fail.
- Keep correlation in bounded private temporary SQLite storage, separate from
  structured file evidence and durable history. Dispose actual-run stores on
  completion; interrupted stores use the existing startup cleanup.
- Exclude typed filesystem-root metadata records from relative preview rows;
  retain child-directory changes and strict file/directory path validation.
- Add real identical/mixed Move coverage in all six source/protection pairs,
  explicit-consent/data-preservation checks and a Windows denied-delete regression,
  plus negative, storage-fault and batch/entry-limit tests. Update the transfer
  guide and ADR. Existing native localized workflows provide the review UI;
  no runtime messages, credential policy or persistent metadata schema change.
- The locked quick gate passed 2,530 tests and all 45 selected integration/native
  cases, without skips, including native review in all six source/protection pairs.
  Ruff lint/format, strict mypy (99 files), validation/compilation of 877 German
  messages and Bandit (no medium/high findings) passed, as did `git diff --check`.
  Evidence: `target/checks/9394dc5134114c9e8767614be76b1dae/`, including
  `move-report-investigation.json` with reproduction and tested-source hashes.
- Full coverage, dependency audit and package build/smoke were not rerun.

## 2026-11-04 — Remove obsolete documentation

- Delete 64 historical audit, accessibility, validation and performance
  reports and archive snapshots, reducing `docs/` from 90 files to 26.
- Retain the authoritative product specification, architecture decisions,
  verification instructions and feature guides. Consolidate verification guidance
  in Testing and Known limitations. Remove stale installer descriptions and obsolete
  report references.
- Keep the assistant and native UI guides focused on current behavior. Update
  working rules to record concise results in the changelog and detailed evidence
  with the tested artifact.
- Application behavior, security, accessibility and English/German runtime
  messages are unchanged.
- `uv run --locked python scripts/check.py --quick` passed 2,478 tests, Ruff
  lint/format, strict mypy (98 files), validation/compilation of 877 German
  messages and Bandit (no medium/high findings). The initial sandbox run stopped
  after 167 passes at a disposable Hardlink fixture with WinError 5; the complete
  rerun with normal local access passed. Evidence:
  `target/checks/ae82e8fd51fe4b92a03a174e6b3e7f50/`.
- All 123 local documentation file/section links and the absence of remaining
  references to deleted reports were verified, as was `git diff --check`.
  Details: `target/documentation-cleanup-check.json`. Full coverage/dependency
  audit, integration/native and package checks were not rerun
  for this documentation-only change.

## 2026-11-04 — Remove small repository leftovers

- Remove unused pytest-mock from the development requirements, lockfile and
  local environment without upgrading other packages.
- Remove 132 obsolete German catalog entries while preserving every active
  translation and byte-identical compiled gettext output.
- Remove five directory placeholders from populated source directories and
  replace outdated descriptions in source documentation.
  Build defaults and ADR index titles were already corrected by prior changes.
- Runtime behavior, security, accessibility and active English/German messages
  are unchanged.
- The locked quick gate passed 2,478 tests and two mypy integration cases,
  including Ruff, strict mypy, catalog check/compile and Bandit. Lock consistency,
  compiled-translation equivalence and local documentation links were verified.

## 2026-11-04 — Retire the compatibility validator

- Remove the validator and its exclusive tests from local checks and packaging.
  Archive the JSON registry and document dated rclone versions, scope and
  limitations in the compatibility notes.
- Stop copying the registry into packages. Verify the complete file inventory
  and build manifest.
- Keep rclone runtime validation, regression workflows and portable ZIP checks.
- Fix desktop/transfer/scheduling package drivers to identify the owned native
  main window independently of its adopted configuration's title; reject ambiguous
  windows and retain PID-scoped interaction. Update scheduling setup to the current
  API and find its menu action independently of inserted items. Add a real native
  window/menu regression.
- The locked quick gate passed 2,478 tests and all 51 selected check/package
  cases (overlapping selections), plus static, catalog and security checks.
  A fresh 1,989-file structure build and independent check passed, as did standalone
  packaged scheduling in all six source/protection pairs. A complete package smoke
  remains open after a transfer-menu readiness timeout; failed builds remain incomplete.

## 2026-11-04 — Validate compatibility evidence

- Validate dated compatibility evidence, source/protection cases, capabilities
  and evidence paths.
- The locked quick gate passed 2,516 tests and all 71 selected policy/package
  cases (overlapping selections), plus static, catalog and security checks.

## 2026-11-04 — Remove obsolete installation-journal compatibility

- Remove the installation-journal adapter, domain models, fixture generator
  and exclusive tests. Startup and dependency probes never inspect obsolete
  installation databases or infer application-assisted ownership from them.
- Keep saved-path validation, bounded PATH/Windows registration discovery and
  native file selection. Unknown state files are ignored and remain unchanged.
  Shared held-file security coverage lives in `tests/test_owned_files.py`.
- Remove the assisted-installation display branch, refresh the English/German
  catalogs and update the product scope and working rules to the user's explicit
  removal decision.
- The quick gate passed 2,494 tests and 76 selected cases (overlapping fast
  cases), with eight privileged symlink skips. Static, catalog and security
  checks passed.

## 2026-11-04 — Make legacy installation journals read-only throughout

- Remove journal creation, writable connections, installer-run parsing/writes,
  completion/pruning and unused run/stage models from production. Keep bounded
  existing-record discovery through SQLite read-only connections and query-only
  enforcement, including identity/schema, unsafe-leaf and malformed-data checks.
- Build historical journal fixtures directly in the test suite. Retain real
  discovery and native startup regressions for preservation of unknown runs,
  staging, executable and preference bytes; cover rejected writes and absent,
  empty, foreign, damaged and oversized journals.
- UI, credential policy and English/German runtime messages are unchanged.
- The locked quick gate passed 2,520 tests and 85 selected cases (overlapping
  fast cases); eight privileged symlink cases were skipped. Static, catalog and
  security checks passed.

## 2026-11-04 — Remove obsolete dependency download and MSI verification tooling

- Remove the developer-only downloader, dependency artifact manifest, ZIP
  extractor and MSI/WinTrust/helper modules from `src/btclone`, along with the
  obsolete download/verification script and tests exclusive to those paths.
- Keep the older-rclone archive metadata and safe extraction in
  `tests/rclone_archive.py` for real retained-write upgrade regressions. Verify
  pinned size/hash before layout validation and exclusive extraction; retain
  negative ZIP tests and shared helper-pipe/dispatch coverage.
- Remove redundant PyInstaller exclusions and update current architecture,
  fixture prerequisites and ADR documentation. Existing dependency detection,
  legacy records, binaries/caches, credentials and runtime catalogs are unchanged.
- The quick gate passed 2,512 tests and 64 selected cases (overlapping fast
  cases), including four real recovery cases and native startup. Source/wheel
  and fresh Onedir/ZIP builds, independent package checks and an isolated
  packaged start passed.

## 2026-11-04 — Separate current verification guidance from historical records

- Replace the accumulated testing log with current locked
  commands, source/protection and language policies, workflow selections and
  package verification boundaries.
- Preserve both complete former documents as dated snapshots in `docs/archive/`,
  rebase their relative links and redirect incoming historical section links.
- Record future results in separate dated reports linked from the changelog;
  application behavior, tests, security/accessibility requirements and runtime
  localization resources are unchanged.
- The quick gate passed 2,556 tests and static/catalog/security checks; local
  file/section links and complete snapshot preservation were verified.

## 2026-11-04 — Refresh the documentation

- Replace removed installer/maintenance workflows with dependency detection,
  rechecking and explicit existing-rclone selection in architecture, limitations,
  ADR navigation, test guidance and the portable build instructions.
- Replace obsolete README build references with a portable build example and
  document current runtime boundaries. Application behavior, security policy,
  accessibility and English/German runtime catalogs are unchanged.

## 2026-11-04 — Show the active configuration and expose its location

- Show the adopted configuration filename in the main-window title and its full
  absolute path in a labeled, keyboard-focusable read-only field under Tools >
  Configuration. Explicit source changes update both displays after confirmation.
- Add Copy path and Open folder actions. Only the path is copied; Explorer opens
  the containing directory on the existing application worker. Missing/locked
  sources retain their confirmed location; unavailable clipboard/folder actions
  produce selectable, actionable errors without exposing exception text.
- Inspection and legacy-adoption candidates remain distinct from active
  bindings. No configuration contents, protection, credentials or storage schema
  are changed. English/German messages and compiled catalogs are included.

## 2026-11-03 — Remove remaining wording-only test constraints

- Remove stale phrase bans, a UUID word ban, a fixed review line limit and an
  arbitrary blank-line constraint. Keep checks of actual hidden identifiers,
  placeholders, errors, transfer estimates and recovery guidance.
- Check remote menu actions, availability, accelerators and context parity without
  copying captions. Native picker/assistant checks retain nonempty accessible
  labels; preview cancellation checks retain distinct visible status and actual
  cancellation behavior without copying the status paragraphs.
- Application code and English/German catalogs are unchanged.

## 2026-11-03 — Check compiled plurals against independent expectations

- Replace runtime-derived expected plural indices with hand-written cases for
  Japanese, Polish, Canadian French and Arabic, covering every form and numeric
  boundaries. Incorrect compiled plural selection now fails the test instead of
  supplying its own expected result. Application behavior and catalogs are unchanged.

## 2026-11-03 — Keep mount guidance tests independent of wording

- Remove arbitrary minimum text lengths and the copied recovery paragraph from
  mount guidance tests. Retain nonempty localized output, placeholder checks and
  distinct guidance for a configuration conflict with and without a live process.
- Keep the fault state identical when checking process presence. Application
  wording, mount safety, accessibility and runtime translations are unchanged.

## 2026-11-03 — Remove catalog-wide terminology assertions

- Remove English/German word bans and fixed terminology assertions from the
  localization tests. Wording remains a developer decision; pure text changes
  need tests only when they protect concrete behavior, security or accessibility.
- Retain technical catalog validation, compiled-resource checks, placeholders,
  plurals, fallback and locale formatting. Application text is unchanged.

## 2026-11-03 — Remove redundant upstream mypy regression tests

- Remove three subprocess cases that retested mypy's standard missing-annotation,
  invalid-return and Any-return diagnostics. Keep real checks of the project's
  Python/Windows target, local Windows stubs and quality-gate failure handling.
- Strict production type checking and application behavior are unchanged.

## 2026-11-03 — Reduce repeated native UI configuration variants

- Run six source-independent native workflows with representative plaintext and
  encrypted configurations, reducing their cases from 42 to 14 while retaining
  every assertion, cancellation/completion branch and real service call.
- Keep all six source/protection pairs in baseline native mount/transfer flows
  and configuration-specific safety integration tests. Application behavior,
  accessibility checks and runtime translations are unchanged.

## 2026-11-03 — Discover all catalogs in localization tests

- Discover every application PO catalog for validation, update, compilation and
  non-native translated-text, shortcut and locale-formatting test matrices.
  New locales automatically receive the same checks alongside English.
- Validate locale-specific plural rules and compare every compiled singular,
  plural and context message with its PO source. Add disposable Japanese,
  Polish, Canadian French and Arabic catalogs to verify detection and rejection
  of incomplete, fuzzy or malformed translations. Validate all catalogs before
  compiling any of them.
- Keep native/package workflows in English and preserve targeted terminology,
  runtime fallback and saved-language tests. Runtime behavior is unchanged.

## 2026-11-03 — Run native tests in English only

- Remove German native UI variants and use English in shared source/protection
  matrices and packaged workflow probes. Keep every source/protection pair,
  password edit shape and packaged Copy/Move/Sync case.
- Retain German catalog validation, translation/fallback and locale-formatting
  tests. Application behavior and shipped translations are unchanged.

## 2026-11-03 — Restrict and reorder the Bisync context action

- Show Initialize / resync Bisync only for Bisync profiles, immediately after
  Review and start. Preserve existing availability checks and native keyboard/
  mouse context-menu behavior in English and German.

## 2026-11-03 — Wait for visible modal preferences in native tests

- Start preferences test steps only once the dialog is modal and visible,
  including when opening dispatches messages before showing the dialog.
- Close suspended test generators on every exit so failed waits restore scoped
  keyboard modifiers immediately. Keep the existing deadlines and assertions.
- Report the timed-out wait's source location and native focus/worker state
  without window text or input values. Add EN/DE regression coverage; application
  behavior and translations are unchanged.

## 2026-11-03 — Synchronize native appearance keyboard tests

- Wait for notebook focus, Tab delivery and arrow-key selection within the
  existing deadline instead of assuming one timer tick completes native input.
- Cover immediate and delayed delivery in English/German while retaining exact
  focus, label, selection, persistence, Apply/Cancel and reopen assertions.
  Production appearance behavior and translations are unchanged.

## 2026-11-03 — Correct localized shortcut draft assertions

- Read the shortcut and appearance as separate preferences in the EN/DE native
  apply/reopen regression. The added appearance value had made the test's last
  tuple element refer to the design setting instead of the shortcut.
- Retain registration, persistence, default/cancel and focus checks. Document
  the quiet interactive desktop requirement for native tests and the existing
  quick workflow for concurrent PC use.

## 2026-11-03 — Replace Pyright with strict mypy

- Replace the Pyright development dependency and Node.js wheel with locked mypy
  2.4.1; use it in both quick and full local quality gates.
- Retain the domain/application/infrastructure scope, Python 3.15 Windows target
  and local Windows stubs. Correct variable reuse, redundant casts, decorator
  signatures and typed library boundaries without disabling checks.
- Add real positive/negative type-checker regressions and verify that type errors
  stop the quality gate before tests. Update working rules and developer docs.

## 2026-11-03 — Make Pyright Node.js provisioning reproducible

- Use the `pyright[nodejs]` development extra and lock its Node.js wheel, avoiding
  nodeenv's runtime version discovery and failure on alpha version suffixes.
- Keep the existing Pyright version and locked dependencies; Node.js is required
  only by developer tooling, with no change to application workflows.

## 2026-11-03 — Accelerate slow integration tests and failed checks

- Expand function-level parallel review to isolated Bisync, transfer-safety,
  protocol/SSH trust, Crypt and directory-mount recovery/VFS tests. Keep native
  focus, OAuth, login and automatic drive-letter workflows serial.
- Use six bounded workers by default, cap workers to the selected independent
  cases, and distribute small batches with slow measured cases first. Historical
  timings only order a freshly collected, fully verified inventory.
- Stop tests after the first failure by default; add `--keep-going` for diagnosis.
  Retain complete-execution checks, fresh combined subprocess coverage, failure
  propagation and rejection of worker crashes/incomplete results.
- Batch historical filler in the real and EN/DE native latest-result tests,
  retaining production writes across the pruning boundary and all assertions.

## 2026-11-02 — Add native light and dark appearance

- Add Preferences > Design with System setting, Light and Dark, following
  btText's native wxPython appearance selection and restart behavior.
- Apply the saved choice before creating windows. OK/Apply saves for the next
  user-controlled restart; Cancel and failed saves preserve the existing choice.
- Preserve existing preferences through a backed-up, transactional schema v6
  upgrade. Deliver English/German labels and restart guidance with native controls.

## 2026-11-02 — Restore focus after global Add remote

- Return focus to the previously focused visible control after closing the
  remote-type picker or setup assistant, including Escape from another tab.
- Parent both dialogs to the main window and retain the selected notebook page.
  Skip focus targets that have been hidden, disabled or destroyed; Tab continues
  through the visible page instead of a hidden connection list.

## 2026-11-02 — Show concrete Bisync choice defaults

- Preselect the selected rclone's actual conflict winner, conflict loser and
  final listing check instead of offering a generic rclone default entry.
- Read those defaults afresh from that executable's native flag help on the
  worker; reject missing, ambiguous or unsupported output without guessed values.
- Preserve saved overrides and keep unchanged inherited choices delegated to
  rclone. Native labels and their English/German translations remain in use.

## 2026-11-01 — Simplify orchestration and bound production complexity

- Separate mount preflight, readiness and live/exited supervision, preserving
  resource ownership, retained-write checks and durable retry accounting.
- Separate schedule event coalescing and occurrence identity from dispatch;
  isolate endpoint evidence, candidate mutations, bounded pipe reads, RC error
  classification and transfer report/log parsing from their owning workflows.
- Keep worker result classification and failure presentation separate, and
  simplify native table updates and EN/DE detail/recovery formatting without
  changing messages, focus, process options or persistence formats.
- Enforce Ruff C901 at a maximum complexity of 15 throughout production Python.
  Test matrices and local verification scripts retain their existing lint rules.

## 2026-11-01 — Remove obsolete remote workflow code

- Remove the unused standalone OAuth progress dialog, the superseded remote
  independence/setup helpers and an unreachable remote-workflow handler.
- Retain the shared native setup assistant, dependency graph and trust checks.
  Test authorization failures and cancellation in English and German through
  the current assistant, including waiting for the outcome once saving begins.
- Refresh EN/DE catalogs to retire three dialog-only messages. Preserve legacy
  installation discovery and the developer-only dependency verification tools.

## 2026-11-01 — Show affected files directly in Bisync review

- Include the bounded dry-run report in the initially focused Summary as well
  as its dedicated tab, including any truncation notice, so file changes are
  immediately reachable with the keyboard and screen readers.
- Preserve full relative file/directory paths from recognized structured rclone
  dry-run operations, including long and quoted names. Validate their framing
  like other preview paths; keep free-form diagnostics and unknown objects
  redacted, and never retain file reports in history.

## 2026-11-01 — Explain Bisync access-check prerequisites and recovery

- Explain in the native profile editor that access-test files must already
  exist at matching relative paths on both sides, including during resync,
  and remain visible through filters. Document default and custom filenames.
- Add actionable English/German guidance to failed Bisync details, including
  retained history, without replacing the redacted rclone errors, creating
  marker files or disabling the user's safety check.

## 2026-11-01 — Rescan rclone installations after a saved executable moves

- Make Check again in Installations search PATH and the existing discovery
  sources even with a saved rclone choice. Keep the old assessment visible and
  require Use selected rclone before adopting a newly validated executable.
- Route selector rechecks independently of the underlying main-window tab,
  restore keyboard focus after completion, and explain the workflow in EN/DE.

## 2026-11-01 — Make configuration guards independent of service construction order

- Keep mount and transfer workload checks in separate typed owner slots, so
  constructing either service cannot discard the other's activity or saved
  remote references. Preserve retained-mount recovery and live-mount consent.
- Derive the mount-start transfer guard from the same owners instead of manual
  startup wiring. Reject replacing an active owner before recovery or cleanup
  can touch its state; propagate unavailable checks without assuming quiescence.

## 2026-11-01 — Preserve actions waiting behind background checks

- Keep up to eight waiting user actions in FIFO order instead of replacing the
  previous action. Preserve each completion/failure callback and run accepted
  actions before further background supervision.
- Let completion follow-ups and modal dialogs finish before taking the next
  waiting action. Reject overflow explicitly with selectable English/German
  guidance and failure cleanup; release waiting actions on application Exit.

## 2026-11-01 — Keep transfer supervision responsive during slow mount checks

- Alternate worker access between ready mount and transfer supervisors, so a
  mount-status batch that exceeds its poll interval cannot indefinitely delay
  transfer progress, completion, cancellation or scheduled work.
- Keep one serialized application worker and preserve queued foreground work,
  native focus, existing English/German messages and configuration safeguards.

## 2026-11-01 — Select free drive letters in mount profiles

- Replace manual drive-letter text entry with a labelled native selection of
  currently free D:–Z: letters, queried off the GUI thread. Refresh on entry to
  manual mode or with the refresh button; retain a still-free saved selection.
- Exclude occupied logical drives and DOS-device mappings, including disconnected
  network mappings. Require a new selection if the saved letter is unavailable;
  show English/German empty/error states without inventing available targets.
- Keep folder target entry separate and preserve mount-time collision checks
  and reservations; the displayed list does not reserve a letter.

## 2026-11-01 — Preserve retained state during Bisync check-only previews

- Run `check_sync=only` previews against private disposable copies so rclone's
  error handling cannot rename actual comparison listings or recovery evidence.
- Keep review and Start bound to the original retained state; reject changed
  copies and source revisions, and dispose preview files after exit or failure.
- Preserve normal recovery previews, all check-sync choices and existing EN/DE UI.

## 2026-11-01 — Enable reviewed Bisync recovery from retained backups

- Supply disposable dry-run copies of retained Bisync backup listings when
  recovery is explicitly enabled, allowing a real preview before recovery
  without selecting resync or restoring the actual baseline early.
- Pin and recheck the retained backup revision before launch and Start;
  preserve invalid/missing-state failures, cancellation and private-file checks.

## 2026-11-01 — Bound second-instance activation

- Bound pipe connection and the complete activation request/reply by a shared
  three-second deadline, with cancellation and bounded native I/O cleanup.
- Handle pywin32's returned already-connected status so an early client does
  not leave the listener waiting for an event that will never be signalled.
- Cover real silent peers, cancellation, early connections, malformed requests
  and acknowledgements; keep same-user/session ACLs and existing EN/DE errors.

## 2026-11-01 — Add Bisync to transfer profiles

- Add real bidirectional Bisync to profiles and schedules, with a separate
  one-time initialize/resync action, preference selection, dry-run and review.
- Delegate Bisync defaults to rclone; expose conflicts, percent deletion guards,
  Force, recovery, access/hash/empty-directory options and backups on either side.
  Remove the former small numeric transfer/checker ceilings.
- Preserve private scoped comparison/recovery state across restart and
  cancellation. Reject changed reviewed state and retire only disposable dry
  listings to avoid apparent initialization after a resync preview.
- Provide a native selectable sanitized Bisync report with honest unavailable
  directional counts, English/German text and unchanged credential protection.
  Never automatically resync missing/failed/interrupted sessions.

## 2026-10-29 — Accelerate local test execution with complete evidence

- Run explicitly reviewed independent integration workflows with three bounded
  pytest-xdist workers; keep native/OAuth/mount/shared-resource cases serial and
  provide `--workers 1` for serial execution. Pin the development dependency.
- Validate collection and exact completion inventories, combine only current
  worker/subprocess/serial coverage, and retain per-step timings and JUnit reports.
  Preserve full coverage thresholds, audit checks and honest failure handling.
- Remove real rclone/vault preparation from mocked mount unit harnesses and batch
  historical filler while retaining production boundary/pruning/recovery checks.
- Keep production behavior, native accessibility and English/German messages intact.

## 2026-10-28 — Correct transfer help for automatic schedules

- Explain unattended copy, move and one-way sync in the English/German transfer
  help, including overwrites, source removals, destination deletions and running
  mounts. Retain background previews, safety checks, filters, backups and limits.
- Scope per-start confirmation and mount consent to manual starts; describe
  manual scheduled review, runtime requirements and pause/recovery behavior.
- Preserve the selectable native help dialog and execution/credential policies.

## 2026-10-28 — Recover consumed schedule deadlines after clock corrections

- Advance an already-used interval/daily deadline to its next future occurrence
  after a backwards clock correction and re-enablement, including after restart.
  Skip the consumed occurrence without launching another preview or transfer.
- Persist the cursor within the existing claim transaction while retaining
  history, automatic approval and rules. Active reservations, newer schedules
  and duplicate login/event triggers keep their existing guards; failed writes
  roll back the cursor and remain retryable.
- No new UI, messages, configuration/credential access or database migration.

## 2026-10-28 — Release discarded manual transfer reviews

- Revoke a cancelled manual review on the application worker so enabled schedules
  can run again. Cover Cancel, Escape/window close, declined mount consent and
  abandoned preparation/start checks; a delayed dismissal cannot revoke a newer run.
- Expire stale manual authority before idle schedule dispatch, while retaining
  active review guards and deferred automatic previews. Preview catalogs and
  history remain readable; discarded reviews cannot authorize execution.
- Preserve native focus restoration and existing English/German controls and
  messages. No configuration, credential or database migration is required.

## 2026-10-28 — Commit scheduled failure results and pauses atomically

- Save terminal occurrence history, release its active reservation and pause
  unsuccessful schedules in one SQLite transaction. Storage failures or process
  exit between those writes retain recoverable intent instead of enabling an
  unattended retry after restart.
- Suspend dispatch if persisting the failure also fails; retain ownership of
  live children. Preserve current approved remote revisions, rules and history.
- Reuse existing English/German storage and interrupted-outcome messages; no
  configuration, credential or schedule-schema migration is required.

## 2026-10-28 — Pin scheduled remote execution authority

- Bind unattended execution to the approved source/destination/backup remote
  dependency settings. Retargeted aliases, changed account grants and wrapper
  settings pause before an automatic write, even after configuration reload.
- Persist only the approved configuration file revision; keep comparison
  evidence in memory. Verified access-token renewals and unrelated edits retain
  consent in the current session. A changed revision after restart requires
  review instead of adopting current remote settings silently.
- Existing automatic schedules require one deliberate reapproval after upgrade.
  Preserve profiles, rules and history; add actionable English/German guidance.

## 2026-10-28 — Conditional dependency setup guidance

- Show overview setup guidance only when rclone is unselected/missing or WinFsp
  is missing. Hide it at startup while checking and when dependencies are ready.
- Refresh the hint immediately after discovery or rclone selection; keep actual
  dependency failures visible in the status text.

## 2026-10-28 — Selectable overview information

- Present dependency status, setup guidance and configuration status in one
  labelled native read-only multiline field, with keyboard selection/copying.
- Show detected WinFsp as Installed/Installiert without the mounting-not-tested
  notice in summaries and installation details. Mount readiness checks remain.

## 2026-10-27 — Contextual schedule information

- Show only the selected interval, daily, Windows-login or successful-transfer
  explanation in the schedule editor, updating immediately when the trigger changes.
- Match automatic/manual execution guidance to the checkbox. Keep the native
  selectable information field, keyboard focus and neutral German translations.

## 2026-10-27 — Local Windows schedule time

- Remove the time-zone field; daily schedules use current Windows time and DST rules.
- Rebase legacy and changed-zone deadlines without immediately replaying old times.
- Display local next-due labels and update English/German guidance and regressions.

## 2026-10-27 — Neutral German schedule wording

- Replace informal direct address in the schedule information and validation
  messages with neutral wording, preserving all execution and recovery guidance.

## 2026-10-27 — Remove desktop and recovery help

- Remove the Desktop and recovery guidance Help entry, its dialog and the
  associated English/German texts from the application resources.

## 2026-10-27 — Dependency detection and existing-rclone selection only

- Remove rclone/WinFsp installation, download/progress dialogs, installer helpers,
  elevation and dependency update/maintenance/rollback actions. Dependencies are
  installed and maintained outside btClone.
- Keep detection, validation, selection of detected rclone installations, native
  file browsing and rechecks. Missing WinFsp still blocks only mounting.
- Preserve old executables, installer evidence, configurations, credentials and
  caches. Existing installation records are read-only discovery hints; fresh
  startup creates no installation journal and never resumes installer work.
- Update the product specification, repository rules, ADRs, user guidance
  and English/German resources. Current verification is in TESTING.md.

## Run scheduled transfers without confirmation — 2026-10-27

- Replace the additions-only checkbox with **Run transfers automatically without
  confirmation**, with a concise English/German note about profile-dependent
  overwrites, moves and deletions. Automatic COPY/MOVE/SYNC jobs run without
  approval, also while mounts are running. Background validation and profile
  limits remain; errors and interruptions pause without automatic retries.
  An open dialog defers an automatic start without requesting manual review.
- Preserve existing schedules without extending their former additions-only
  consent. The new option needs explicit activation once. Manual transfers and
  schedules without automatic execution keep their existing review behavior.

## Scheduling and controlled maintenance — 2026-10-27

- Persist interval/daily IANA-time/login/success-event schedules, bounded serial
  event fan-out, deduplication, restart/missed-run policy and exact source/profile
  binding. Pause unknown, interrupted, failed or changed jobs.
- Require fresh previews; optionally copy additions using `--ignore-existing`.
  Explicit opt-in requires exclusive destination access: independent writers
  can race with rclone's existence check. Show the exact profile and conditions.
  Known overwrites, move/sync and running mounts retain interactive review. Use current
  verified protection without a plaintext vault prerequisite.
- Add native English/German schedule editing/history/state and backed-up additive
  notification preferences with quiet mode and rate-limited completion balloons.
- Show real VFS queue/cache/capabilities. Forget supported directory metadata only
  after consent and fresh clear-write evidence. Retain all content/upload/cache
  data; queue names stay out of logs.
- Maintain app-assisted rclone through explicit checked side-by-side installs,
  current-config/API probes and guarded selection rollback. Preserve external
  ownership, WinFsp, configurations and credentials.
  Expose native progress/cancellation and publish selection success only after
  compatibility and commit; retain safe terminal failure status and focus.
- Prepare portable **1.0.0rc1** with runtime time-zone data and upgrade and rollback
  procedures.

## Refresh stable dependencies and Python — 2026-10-26

- Pin CPython 3.15.2 x64, require its security fixes, and update 22 locked
  runtime/development/build dependencies to their latest stable versions.
  Pin the isolated Hatchling build backend to 1.32.4. Retain wxPython 4.3.2,
  PyInstaller 6.22.3 and the current stable HTTPX series; exclude prereleases.
- Refresh the missing-dependency rclone offer to 1.75.2 with a verified signed
  release checksum, archive size and member list. Keep the current stable
  WinFsp 2.1.25156 offer. Existing local rclone 1.75.2 and WinFsp 2.1.25156.0
  already match those releases; no external installation is overwritten.
- Key reviewed integration-test artifact caches by approved versions, preserving
  old review evidence and explicit cache overrides. Keep native UI, credentials,
  configuration and English/German messages unchanged.
- Align the WebDAV overlap regression with existing durable preparation-error
  history and immutable review invalidation. Assert retained safe error details
  and forbid launching an unsafe or changed reviewed transfer.
- Wait for the complete native label/table pair in the package smoke, including
  missing/expired handles. Preserve the exact label association, other native
  errors and the existing deadline; add six negative/readiness regressions.

## Patch development and build dependencies — 2026-10-26

- Update filelock to 4.2.1, setuptools to 84.1.0 and virtualenv to 21.14.10
  to address the eight dependency-audit findings from review problem 6.
- Add resolver security floors for all three packages, retaining the existing
  certifi constraint and all other locked package versions.
- Make the packaged transfer smoke wait for native review-control construction
  and the observed enabled Start button. Retain timeouts and refuse a click
  while the control or preview readiness is unavailable.

## Keep the last transfer result for every profile — 2026-10-26

- Resolve profile status, counters and details independently of the displayed
  200-row history page. Retain the last run of every saved profile, including
  clean successful runs, while preserving all existing error retention rules.
- Add an indexed, backed-up schema-v1 to v2 upgrade without rewriting payloads.
  Recover old retained previews on restart, preserve results after size-unit
  changes, and keep all database work on the worker.
- Use English/German No recorded run wording when no retained result exists;
  already pruned historical results cannot be reconstructed.

## Show file property changes in transfer previews — 2026-10-26

- Include rclone's planned file modification-time and metadata updates as
  destination-side property rows, even when file content compares equal.
  Keep directory grouping, filtering and explicit review/start behavior.
- Require matching property evidence and rows before a preview can authorize
  execution. Keep property sizes separate from copied content and old backups;
  missing or conflicting observations remain unknown.
- Use English/German Update properties captions with file- or directory-specific
  selectable explanations. No durable history schema or counter changes.

## Bound configuration journal writes safely — 2026-10-26

- Enforce the existing 16-MiB configuration database limit inside SQLite on
  every connection. Capacity exhaustion rolls back growing writes while keeping
  active bindings, pending recovery intent and retained history readable.
- Move complete pending journal bytes into history in one transaction, reusing
  their pages instead of allocating a second payload copy. Preserve all remote
  identity snapshots and required credential generations; never prune recovery
  material or automatically repair an already oversized database.

## Isolate source password-helper imports — 2026-10-26

- Start the source password helper in Python isolated mode so configuration
  directories, user-site packages and Python import overrides cannot replace
  its code or dependencies. Keep the approved rclone working directory and
  installed application environment.
- Preserve private-pipe credential delivery, old/new password generations,
  plaintext operation without a helper and packaged helper dispatch. Add
  shadow-module regressions and real source/protection read/rotation checks.

## Reject wrapped Windows namespaces in transfers — 2026-10-26

- Apply the existing ordinary local-drive and path-component policy to effective
  transfer roots, including existing alias/Crypt/chunker and local remotes.
  Reject extended, device and UNC namespaces before filesystem inspection so
  prefixes cannot hide protected configuration/application storage or overlap.
- Recheck resolved roots and repeat the policy in the final scan before launch.
  Preserve external configuration contents, protection, credentials and ordinary
  disjoint local transfers. Reuse the selectable English/German input error.

## Resolve transfer history access-key collision — 2026-10-25

- Use Alt+W for English Newest runs so Alt+N continues to open the
  Transfer menu. Retain the German labels and access keys.

## Shorten transfer menu captions — 2026-10-25

- Use Edit and Remove in the Transfer main and context menus, matching
  Remotes and Mounts in English and German. Retain shared captions,
  access keys, availability and confirmation behavior.

## Preserve transfer previews across equivalent configuration updates — 2026-10-25

- Accept verified same-source token renewal and unrelated remote edits after a
  successful preview and before an explicitly confirmed transfer start.
- Pin the complete source/destination/backup dependency settings using private
  session-only evidence. Changed accounts, grants, paths, keys, configuration
  protection/access or executable still require a fresh reviewed preview.
- Show New preview required for incompatible changes instead of claiming rclone
  failed. Distinguish successful rclone completion from btClone validation errors
  in English/German details; preserve actual counters, exit codes and history.

## Add transfer preview access keys — 2026-10-25

- Add distinct English/German Alt access keys to search, all filter/sort choices,
  the planned-change list and displayed-change count using preceding native labels.
- Use Alt+V for the German Refresh preview button to avoid the existing Alt+A
  collision with Cancel. Preserve Ctrl+F and explicit review/start safeguards.

## Show mount recovery actions only for reported problems — 2026-10-24

- Hide Resolve problem in the Mount main and context menus when the selected
  profile has no reported issue, including unobserved profiles and empty selection.
  Restore the shared English/German action in its original position when an issue
  appears; keep it disabled during busy/loading/shutdown states.
- Reject stale or direct problem-dialog calls after the issue clears. Preserve
  the existing guarded recovery, cache retention and explicit confirmation paths.

## Make list context menus selection-aware — 2026-10-24

- Put Review and start first in transfer-profile context menus.
- Hide row actions in Remote, Mount and Transfer context menus when no row is
  selected. Keep Add visible and retain Reload for Remotes, with their existing
  availability checks. Keyboard invocation preserves an empty selection even
  when a previously selected row still has native focus.
- Preserve shared English/German captions, handlers, focus restoration and all
  transfer preview/confirmation and mount safety checks.

## Remove the stationary preview progress bar — 2026-10-24

- Remove the indeterminate gauge and its animation timer from preview preparation.
  Comparison totals are unknown; retain native English/German status text and
  selectable observed counts without implying measurable completion.
- Keep Cancel, Escape and window-close cancellation waiting for observed worker
  completion, followed by fresh review and explicit start confirmation.

## Simplify transfer preview review — 2026-10-24

- Remove the Preview status input and redundant ready/loading start guidance
  from the native English/German review dialog. Keep Summary, Planned changes
  and the explicit Start button together, with Cancel as the default.
- Show a text warning only for an invalid or expired preview. Loading,
  incomplete/error lists and expired review authority still block execution;
  refreshing requires a new preview and explicit consent.

## Retain and show preview and transfer failures — 2026-10-24

- Open a selectable native error dialog once for each failed preview/transfer.
  Preserve safe preparation/start errors and completed results when subsequent
  configuration readback fails; never authorize a preview after failed readback.
- Keep failed, uncertain and diagnostic-bearing runs beyond ordinary history
  pruning. Add English/German Older runs and Newest runs buttons, reading at most
  200 rows per page. Closing dialogs, retries, profile deletion and restarts do
  not erase retained failures. Existing secret redaction and message limits apply.

## Verify remaining time during transfers — 2026-10-24

- Retain the existing measured ETA column: real bandwidth-limited transfers
  report positive, decreasing remaining seconds before completion. Add regression
  coverage across all configuration source/protection pairs and native EN/DE
  updates, including an estimate becoming unavailable again without stale values.
- Keep unavailable estimates Unknown. Short transfers, startup, missing totals
  or zero measured speed can leave no usable estimate; a zero byte-transfer ETA
  does not establish successful completion. No estimate is invented from preview
  counters and no production behavior or configuration is changed.

## Show file sizes in the transfer preview list — 2026-10-24

- Add Size / Größe to the planned-change list using the saved Standard, Bytes,
  KB, MB or GB display and localized two-place rounding.
- Read byte sizes from structured dry-run evidence. Keep transfer-content sizes
  separate from old destination/backup sizes; unavailable or conflicting sizes
  remain Unknown and directory rows have no size. Collection stays on workers in
  the bounded private session catalog, preserving review and execution safeguards.

## Choose the transfer size display unit — 2026-10-24

- Add a native labeled General preference for Standard (automatic), Bytes, KB,
  MB or GB. Successful OK/Apply immediately updates measured list sizes/rates and
  subsequent review/history details. Fixed units retain the selected unit with
  two-place decimal half-up rounding; unknown values remain unknown.
- Persist the selection with settings schema v4 and a protected original backup
  before upgrades from v1/v2/v3. Preserve existing preferences, conflict handling,
  Cancel/error drafts, stored byte metrics, precise bandwidth limits and EN/DE
  native keyboard/focus behavior.

## Adapt transfer size units automatically — 2026-10-24

- Show decimal KB/MB/GB automatically with exactly two localized decimal places
  and half-up rounding in transfer rows, previews and history details. Promote
  rounded 1,000 KB/MB to the next unit; speed uses the same units per second.
- Place units directly after values and remove units from column captions in
  English/German. Preserve unknowns, stored byte counters, precise saved bandwidth
  limits and native selection/focus behavior.

## Searchable transfer preview items — 2026-10-24

- Add a native virtual change list to transfer review, with Name first and an
  explicit Source/Destination side on every row, independent of the action.
- Search names/paths, filter by action/type/side, sort through keyboard-accessible
  choices, and open selectable item details with Enter or the matching context action.
- Include affected directory groups and structured rclone directory operations;
  never infer directory creation/deletion from a changed descendant alone.
- Collect bounded private session catalogs on disk without adding paths to history
  or diagnostics. Verify file rows against structured dry-run evidence and refuse
  ambiguous paths, incomplete reports or storage limits before start authorization.
- Keep expired previews readable and provide explicit Refresh preview followed by
  fresh review. Preserve single-use consent, final revalidation and default Cancel.
- Deliver English/German controls and help. Bisync remains outside this change.

## Omit process exit codes from transfer review — 2026-10-23

- Remove the exit-code line from the transfer review window in English/German.
- Preserve error messages, redacted diagnostics and exit codes in history details;
  process failure detection and explicit start consent remain unchanged.

## Describe preview work as planned transfers — 2026-10-23

- Remove runtime speed and remaining time from preview details and review.
- Show To transfer and Files to transfer instead of transferred/completed values;
  count planned files from new/differing comparison results. Describe expected
  source removals as future changes and keep measured comparison results.
- Preserve actual-run metrics, stored counters, deletion placement and start consent.

## Refine transfer readiness and deletion placement — 2026-10-23

- Show Ready to transfer / Bereit zur Übertragung after a validated preview.
  Starting still requires explicit confirmation.
- Move deletion counts to the end of the corresponding file-count section in
  preview reviews and execution details, retaining estimate/actual distinctions.

## Clarify transfer review and history details — 2026-10-23

- Remove internal UUIDs from transfer summaries and put actual deletions and
  expected preview changes ahead of supporting details.
- Use compact English/German wording, readable dates, explicit empty/default
  settings and decimal MB/s bandwidth. Preserve paths, limits, filters, backup
  settings, measured counters and redacted error details.
- Keep the selectable native review, Cancel default, focus restoration and
  explicit fresh-preview/start safeguards.

## Reject linked storage leaves and SQLite sidecars (R4) — 2026-10-23

- Inspect application storage files with one non-following metadata observation.
  Reject symbolic links, dangling links, reparse points, directories and hardlinks
  for database files and their WAL, shared-memory and journal sidecars.
- Treat access/metadata failures as safe storage errors, rather than absence.
  Mount/transfer stores check before attempting initial private-file creation.
  Current and rotated Activity logs reuse the same guard.
- Preserve file contents, ACLs, existing configuration-link support and R1-R3
  safeguards. Reuse the existing selectable English/German storage error; no
  migration, credential policy or new UI string is introduced.

## Preserve operation outcomes when Activity cannot be saved (R3) — 2026-10-23

- Deliver successful saves and their real results even if subsequent Activity
  persistence fails. Keep original operation failures and configuration-before-
  continuation ordering; do not roll back a committed hotkey or retry a mutation.
- Retain up to 200 safe log events in memory and retry only logging on the worker,
  at most 20 writes per turn with a five-second delay after failures. Preserve
  original timestamps and pending entries when Activity is deliberately reloaded.
- Show a separate, nonmodal English/German storage warning. Overflow remains
  visible for the session; unsaved entries can be lost on application exit.

## Protect physical targets of linked configurations (R2) — 2026-10-23

- Exclude both the approved configuration path and its verified physical target
  from local transfer sources, destinations and backup directories, including
  paths reached through aliases. Existing profiles are rechecked before use.
- Preserve direct use of linked configurations, safe sibling transfers and the
  existing source/protection identity checks. No configuration relocation, ACL
  rewrite, credential change, migration or new English/German UI text is needed.

## Reject links inside local transfer trees — 2026-10-23

- Check descendants of local source, destination and backup directories before
  saving, previewing and executing, and recheck at the actual child launch.
  Refuse existing junctions/reparse points, including dangling and excluded links.
- Refuse `copy_links` and `links` on contacted local backends, including those
  reached through wrappers, without rewriting configurations or saved profiles.
- Bound read-only inspection and cancellation on the worker; preserve ordinary
  copy/move/sync, backups, native English/German errors and explicit review.
  Independent writers must remain stopped; validation is not a namespace lock.

## Reject transfers between overlapping remote roots — 2026-10-23

- Include configured WebDAV URL directories in source/destination/backup overlap
  checks. Different credentials, vendor/default options or host ports no longer
  hide overlapping storage. Normalize URL paths and reject ambiguous locations.
- Retain wrapper-root protection and revalidate existing profiles before preview
  and execution. Refuse differing same-backend definitions when their root mapping
  cannot be established safely; preserve saved profiles and configurations.
- Add real six-source/protection WebDAV regressions and document the conservative
  boundaries. Existing English/German validation messages and native UI remain.

## Display transfer sizes in MB — 2026-10-23

- Show measured transferred/total sizes in MB and speed in MB/s in the native
  transfer list, review and history details. Use decimal SI units
  (1 MB = 1,000,000 bytes), with up to six localized decimal places so small
  files remain visible. Preserve unknown values and byte-based stored metrics.
- Update English/German unit labels without changing focus, transfer settings,
  configuration protection or execution safeguards.

## Check transfer configuration automatically — 2026-10-23

- Remove Check configuration from the Transfer menu, context menus and page.
- Automatically recheck the same source when the active Transfers page is
  blocked or a configuration-related operation fails. Defer during active work
  and modal input; open existing recovery for unresolved prerequisites once.
- Preserve deliberate F5/Ctrl+R retry, selectable English/German guidance,
  profiles/history and explicit fresh transfer review. Do not restart jobs.

## Clarify German Add connection caption — 2026-10-23

- Rename the German remote context-menu action to Verbindung Hinzufügen,
  including the shared main-menu caption. Preserve Ctrl+N, the H mnemonic and
  the existing creation workflow and availability guards.

## Keep Add connection visible in context menus — 2026-10-23

- Keep Add visible in the native remote context menu with or without a selected
  connection. Preserve English/German captions, Ctrl+N and the existing creation
  workflow, availability checks, mouse/keyboard targeting and focus restoration.
- Show Add disabled for read-only/unavailable configurations, busy work and
  shutdown, matching the main menu.

## Restore Add mount in context menus — 2026-10-22

- Keep Add mount visible in native context menus with or without a selected
  profile. Retain its English/German caption, Ctrl+M shortcut, existing creation
  workflow and main-menu availability guards, including disabled states.
- Preserve Mount/Unmount ordering, mouse/keyboard targeting and focus restoration.

## Confirm transfers with running mounts — 2026-10-22

- Allow transfer profile changes and previews while existing mounts run.
- Before execution, require a native Yes/No warning only for a live owned mount
  process. No is the default; Yes applies to this start only. Explain concurrent
  access risks in English/German and restore focus after dismissal.
- Recheck live state on the worker and retain fresh review, single-transfer,
  source/protection, endpoint and new-mount/recovery safeguards. Keep mount
  processes, caches and pending writes intact.

## Combine transfer preview and review — 2026-10-22

- Review and start now creates a fresh dry-run, shows cancellable native progress,
  and opens the review automatically after successful final validation.
- Remove the separate Preview / retry action from the main and context menus.
  Keep explicit Start confirmation, expiry, single-use review and all execution
  checks. Cancelling either dialog never starts a transfer.
- Show observed comparison counts and indeterminate progress when the total is
  unknown, with English/German text and keyboard cancellation/focus restoration.
- Update the packaged transfer probe to follow the combined menu action and
  automatic review; running it still requires a freshly built package.

## Retain transfer error messages — 2026-10-22

- Store bounded, redacted rclone error messages with each transfer/preview and
  show them in selectable native Transfer details, including after restart.
- Point failed-run status to Details. Show missing historical details and
  diagnostic limits honestly; keep upstream text in its original language with
  English/German guidance. Add no repeated modal alerts or focus changes.
- Redact sensitive fragments before persistence, exclude unrelated JSON fields,
  and discard oversized lines completely. Keep byte/error counters, exit-code
  classification, fresh preview/review requirements and existing history intact.

## Narrow first-release scope — 2026-10-22

- Remove management profiles for multiple managed installations and their
  import/export from the implementation plan.
- Remove the btClone application installer, its signing prerequisite and lifecycle
  checks. Deliver the application as a portable onedir ZIP.
- Retain mount/transfer profiles, configuration protection/recovery safeguards,
  and external rclone/WinFsp installation and controlled maintenance.

## Recover blocked transfers after restart — 2026-10-22

- Keep Check configuration available in the Transfer menu, native Transfers
  button and context menus without a selection or ready configuration. F5/Ctrl+R
  rechecks a blocked configuration instead of only rereading transfer history.
- Revoke old review authority, revalidate the same source on the worker and
  restore profile actions after successful readback. Open Configuration or
  Installations when prerequisites still need user action; never follow a changed
  default path or start a transfer automatically.
- Show New preview required for interrupted/expired dry-runs, including older
  interrupted preview records. Preserve counters and completion timestamps;
  retain unknown-outcome warnings for interrupted actual transfers.
- Deliver English/German guidance and native restart, recovery, keyboard and
  source/protection regressions.

## Report preview completion failures accurately — 2026-10-22

- Persist and display a failed preview when final configuration/endpoint
  validation rejects an otherwise successful dry-run. Do not leave native rows
  on Preparing preview or history incorrectly on Ready for review.
- Reload the same configuration after previews too, including token changes.
  Preserve the original review context, invalidate rejected previews and require
  a fresh preview; no transfer is started automatically.
- Reuse selectable English/German errors and add real native source/protection
  regressions for configuration changes, visible failure and safe retry.

## Correct transfer directory validation and error dialogs — 2026-10-22

- Accept `/test` and `/` as paths relative to the selected remote in the profile
  editor. Keep an empty backup disabled regardless of its location choice.
- Replace the editor's validation text field with separate selectable error
  dialogs. Explain invalid directories/numbers and incompatible backup locations
  without blaming a disabled backup; restore focus for correction.
- Preserve drafts, saved values, worker error dialogs and transfer safety checks.
  Update English/German messages and native persistence/error regressions.

## Retain transfer profiles after save errors — 2026-10-22

- Keep the same profile editor and all entered values open until worker validation
  and storage succeed. After dismissing an error, correct and retry or cancel;
  an unsuccessful edit leaves the saved profile unchanged.
- Prevent duplicate submissions and dismissal while saving, preserve draft UUIDs
  across retries, and restore keyboard focus after errors. Reuse English/German
  messages and add native source/protection regressions.

## Rclone transfer tuning defaults — 2026-10-22

- Populate new profile settings from the selected rclone's public `options/info`
  defaults, freshly queried on the worker. Save the shown numeric/checksum values;
  future upstream changes affect new profiles, while saved values/history remain
  authoritative. Fill legacy unset fields when editing; reject empty numeric input.
- Reject missing/unsupported metadata instead of inventing replacement defaults.
- Pass saved disabled checksum comparison explicitly so a future rclone default
  change cannot alter an existing profile's Boolean setting.
- Remove fixed connection/idle timeouts, low-level retries, backlog size and
  delete-after timing. Keep mandatory review, single job attempts and observable
  move reports. Default filters/checksum/backup already match rclone behavior.
- Explain default origin in native English/German forms. Add live metadata,
  changed-default, saved-value, failure and native worker regressions.

## Transfer folder picker visibility — 2026-10-22

- Show source, destination and backup folder picker buttons only for local
  locations, including when opening saved remote profiles. Restore each button
  when switching back to Local folder and preserve the entered directory.
- Keep hidden buttons out of keyboard traversal and reject local picker calls
  for remote endpoints. Add native English/German switching and picker regressions.

## Unlimited sync deletion limit — 2026-10-22

- Accept -1 for unlimited destination deletions and use it for new transfer
  profiles. Preserve all saved limits, including zero; enforce finite limits
  during preview review and actual rclone execution.
- Explain -1 and zero in the native English/German field label and transfer help.
  Keep mandatory preview/confirmation and add persistence, real-rclone and native
  regressions.

## Transfers and previews — 2026-10-22

- Add real rclone copy, move and one-way sync with config/remote UUID profiles,
  filters, bandwidth/concurrency limits, optional version backups and backend-aware
  integrity comparisons in both configuration protection modes.
- Require a real dry-run and explicit, expiring review before every execution.
  Enforce conservative deletion limits, disjoint endpoints, owned-process
  cancellation, workload locks, fresh retry and interrupted-run recovery.
- Add native English/German Transfers menus, measured progress, selectable
  review/details and bounded history. Keep external dependencies unbundled,
  plaintext free of credential-store access and secrets out of diagnostics.
- Require and lock virtualenv 21.14.9 for development tooling after the full
  gate's dependency audit identified CVE-2026-113722 in 21.14.7. Record the
  corrected audit and focused regression separately from that original exit.

## Localized shortcut key names — 2026-10-21

- Display shortcut key names in the running interface language, including
  Strg/Umschalt and German special-key names, when opening Preferences,
  recording a combination or restoring the default.
- Accept the displayed names in the editable field while preserving portable
  shortcut values in settings and the existing registration/validation rules.

## Native preferences tab focus — 2026-10-21

- Keep focus on the tab headers when changing preferences pages with Left/Right.
  Let native Tab/Shift+Tab enter or leave page controls, as in btText. Preserve
  recording cancellation on page changes and explicit validation-error focus.
  Add English/German native arrow-navigation regressions.

## Keyboard shortcuts preferences tab — 2026-10-21

- Move shortcut editing and recording to the native Keyboard shortcuts tab in
  Preferences. Keep language, login startup and close behavior on General.
- Preserve drafts and shared OK/Cancel/Apply across pages, show save status on
  both pages, open the shortcut page on validation errors and stop recording
  when changing pages. Deliver German tab labels and native keyboard regressions.

## Shortcut recording focus — 2026-10-21

- Return focus to Record shortcut after capturing a combination, including the
  currently registered global shortcut. Tab then reaches Use default shortcut.
  Add English/German native focus regressions; reuse existing localized text.

## Global window shortcut — 2026-10-21

- Show/hide btClone globally with Ctrl+Alt+Shift+C by default. Follow btText's
  shortcut model and native recording workflow in Preferences; OK/Apply changes
  the binding immediately, while Cancel discards the draft.
- Preserve the old shortcut on conflicts or failed saves; expose startup
  registration failures with explicit retry. Back up v1/v2 preferences before
  adding the durable shortcut field. Keep mounts running while hidden, protect
  modal dialogs and shutdown, restore focus, and prevent key auto-repeat toggles.
- Deliver English/German native labels, instructions and errors without adding
  keyboard hooks, elevated operations or configuration/credential access.

## Separate preferences dialog — 2026-10-21

- Move interface language, Windows login startup and close-to-tray settings from
  the main notebook into a resizable native dialog through Tools > Preferences...
  (Ctrl+,), also available from the notification-area menu.
- Follow btText's OK/Cancel/Apply pattern with worker-based saving, saved-value
  reopening, focus restoration, failure correction and pending-save guards.
  Preserve explicit startup consent and English/German native accessibility.

## Unique menu and dialog mnemonics — 2026-10-21

- Give existing English/German ampersand mnemonics unique keys within each
  window or menu, including labels, stock buttons, menu-bar/page interactions,
  remote/mount context menus and the notification-area menu. In German,
  configuration actions retain Alt+A; choosing a configuration file uses Alt+D.
- Preserve native controls, command handlers and fixed shortcuts such as F2,
  Ctrl+E and Ctrl+Q. Add native collision checks for both shipped languages.

## Generated configuration password display — 2026-10-21

- Show each newly generated configuration password once in a labeled, selectable
  native field, with secure-storage guidance in English and German. Clear the
  display before closing and return focus to the masked password form.
- Keep confirmation and cancellation available; generating another password
  shows the new value once. Validation and submission do not reopen the display.

## Recovery-password wording — 2026-10-21

- Remove the sentence about screen readers and other people from the
  English/German recovery-password confirmation. Keep explicit confirmation,
  secure-storage guidance and the selectable native password display.

## Configuration password validation — 2026-10-21

- Validate empty or mismatched configuration passwords before closing the native
  dialog. Keep it editable after the error and focus/select the field needing
  correction; allow another submission or cancellation without reopening a loop.
- Cover English/German labels, masked fields, correction, cancellation, generated
  passwords, Enter/Escape and clearing the controls before destruction.

## Support-package removal — 2026-10-21

- Remove the support ZIP export, its Tools command, export messages and technical
  report appended to desktop guidance. Keep Activity, installation details and
  recovery guidance available in English and German.
- Remove the requirement from the implementation plan and update usage, release
  instructions and verification selections.

## Exit shortcut — 2026-10-21

- Add Ctrl+Q to the native accelerator table and English/German Exit menu item.
  Use the existing safe Exit workflow, including when close-to-tray is enabled.

## Activity label wording — 2026-10-21

- Remove the redundant selectable-text hint from the English/German Activity
  field label; retain the explanation of entry order and the native text control.

## Independent mount profile editing — 2026-10-21

- Keep Edit available for stopped profiles while another mount's background status
  check is running. Queue the editor read behind that check; active profiles,
  retained launches, foreground operations and shutdown retain their edit guards.

## Automount wording — 2026-10-21

- Clarify in the English/German mount profile editor and Details that automatic
  mounting requires btClone to start with Windows. Manual application launches
  continue to leave profiles unmounted; startup consent remains separate.

## Tray default activation — 2026-10-21

- Make Show btClone the notification icon's default activation action, in
  addition to double-click and the existing localized menu command. Restore the
  current page and focus through the existing guarded window activation path.

## TLS trust-store security correction — 2026-10-21

- Constrain and lock certifi to the security-fixed 2026.10.19 release for
  GHSA-6q48-6c7w-9gw2 / PYSEC-2026-4320. Remove the affected emSign ECC Root CA - G3
  from the HTTP client's real trusted certificates while retaining certificate
  and hostname validation. Rebuild the portable candidate with the corrected
  bundle.

## Desktop integration — 2026-10-20

- Add explicit per-user Windows login startup and selective per-profile automount
  through the existing source/config UUID, credential and mount safety services.
  Retained launches still require review; plaintext never needs an unlock store.
- Add native notification-area restoration, mount menu parity and observed status,
  saved close-to-tray behavior and a separate safe Exit application command.
- Consolidate rotated sanitized Activity. The support export originally added
  here was removed at the user's request on 2026-10-21.
- Back up and transactionally migrate preferences; preserve old profiles with
  automount disabled. Add German text and native keyboard/focus regressions.
- Produce a verified portable ZIP, release inventory, SBOM, notices and
  bilingual recovery guidance.

## Focused native mount tests — 2026-10-20

- Separate source-independent English/German form, label, target, preset and
  modal Save checks from real mount controller workflows.
- Run the real lifecycle once per source/protection pair, assigning languages
  to retain every source/language and protection/language pair. Preserve worker,
  refresh/conflict, safe-stop, stale-editor, redaction, remount and Exit assertions;
  enforce the selection contract with a fast regression. Production behavior,
  security rules and catalogs are unchanged.

## Automatic mount configuration refresh — 2026-10-20

- Resolve safe live configuration changes through fresh rclone validation and
  authenticated readback from the owned mount before reporting a conflict.
  Ordinary access-token/expiry renewal under the same authorization and mounted
  settings, formatting changes and unrelated remote edits no longer demand an
  unmount. Preserve the process, target, cache and existing retry accounting.
- Retry an ordinary new mount once after a safe same-source preflight refresh.
  Never replay a configuration write, existing process or retained-write resume.
- Keep source/protection/permission changes, different authorization grants,
  mounted options/Crypt keys, stale reads and remaining write/health errors
  actionable. Publish fresh public configuration state before operation results;
  retain English/German instructions for problems that remain after refresh.
- Restore the selected remote by stable IDs after temporary same-source
  unavailability, without preserving stale actionable rows or stealing focus.
  Revalidate exact in-place configuration reversions after a failed refresh
  without silently regranting automatic-recovery authority.

## Actionable mount problems — 2026-10-20

- Add Mount > Resolve problem to the main and mouse/keyboard context menus.
  Show a persistent selected-profile error hint and put concrete recovery
  instructions before technical Details in English and German.
- Route the native problem dialog to status checks, safe unmount, reviewed
  retries, profile editing, Configuration, Remotes and Installations through
  existing guarded workflows. Explain external Windows actions when needed.
- Explain live configuration changes, including possible rclone token refresh,
  without treating them as an authentication failure. A live mount keeps its
  launch context; applying changed settings requires safe unmount and review.
  Keep write-back, force-stop and retained-cache consent boundaries intact.

## Saved automatic recovery — 2026-10-20

- Save automatic recovery per mount profile, including while unmounted or awaiting
  interrupted-write review. Expose the choice in the native profile dialog and
  English/German main/context menus; distinguish saved choice from active recovery.
- Apply it on each regular mount or confirmed resume without repeated activation.
  Preserve it through clean stops and application restarts, retain the five-attempt
  budget across automatic restarts, and keep explicit review before replay after
  a manager restart. Disabling persists the choice and revokes current retries.
- Preserve existing profile settings and all retained launch/cache records. Legacy
  profiles stay disabled until opted in.
- Revoke current recovery on start cancellation or policy-storage failure without
  forgetting the saved choice. Read back partial preference saves after errors
  so the native UI cannot leave stale activation state actionable.

## Mount readiness recovery — 2026-10-20

- Treat a missing mount filesystem as an actionable verification fault even when
  authenticated RC remains responsive. Apply the existing five-attempt health
  budget and backoff without restarting a live process or discarding its cache.
- Clear previous health faults only after verified filesystem recovery. Add
  regression coverage for exhausted retries, clock changes, explicit reset and
  retained writes across all configuration sources and both protection modes.

## Mount status wording — 2026-10-20

- Explain that upload status is checked when mounting an inactive profile,
  including retained profiles after restarting btClone. Use plain English/German
  wording when safe unmount cannot yet be confirmed; preserve measured counters,
  stop safeguards and keyboard focus in the table and Details.

## Mount resilience and recovery — 2026-10-18–19

- Add desired/actual mount supervision with durable bounded retry budgets,
  exponential delay/jitter, explicit enable/pause/reset, conservative manager
  restart reconciliation and English/German recovery actions and diagnostics.
- Show the actual session recovery authority in operation results and Details;
  offer Pause only when recovery is enabled, separately from desired mount state.
- Preserve owned processes and pending caches through live health, configuration
  and disk-space faults. Revalidate external executables/capabilities before
  launches without historical executable fingerprint gates for retained writes.
- Coordinate protection/password changes with confirmed graceful stops and
  optional fresh-mode restarts; defer mutation when any writer cannot quiesce.
- Add policy/corruption, real crash/payload, source/protection, native recovery
  and maintenance regression coverage.
- Define thread-local modifiers in native F2 tests, preserve real modal and action
  guards, and verify Ctrl/Shift rejection and input-state restoration after errors.
- Drive native settings navigation across Windows message turns, retaining exact
  focus checks and verifying queued input is delivered before deferred assertions.
- Complete the unchanged full gate (1,687 passed, one privileged-link skip,
  94.92% overall coverage) and package smoke and credential-helper checks.

## Real mounts and VFS controls — 2026-10-16

- Add real independent WinFsp mounts, persistent configuration/remote UUID-bound
  profiles, fixed/network drive and fixed-folder targets, reservations and preflight.
- Connect validated VFS presets/limits to actual rclone arguments with private
  per-profile caches and remote-specific polling feature checks.
- Add authenticated per-mount status/queue/root refresh, owned processes,
  continuously bounded diagnostic draining, native English/German menus/forms,
  keyboard/context parity, Explorer action and explicit stop/remount/Exit consent.
- Block unsafe configuration changes during mounts and preserve uncertain caches
  after a crash or force stop.

## Unreleased

- Exercise F2 rename with a real automatically cancelled native dialog and
  keyboard messages addressed to the verified test control. Preserve native
  accelerator, cancellation and action-availability assertions without sending
  system-wide input to another foreground application. Keep native mount fixture
  configuration readbacks on the serialized worker, dispose the label-only form
  before live workflows and retain strict focus checks with safe diagnostics.
  Prepare shared setup/reauthorization fixtures before showing the GUI, keep
  configuration/file observations and browser waits responsive, and preserve
  the existing modal-save helper and all protection/cancellation/Save assertions.

- Reset mount-start actions on exceptions and automatically reload measured rows,
  including retained recovery with no active process. Keep actions disabled until
  readback, preserve the original sanitized error, owned processes and cache data,
  and cover all three launch-failure paths with real English/German native tests.
  Verify initial native focus after page changes in start-failure/Activity tests
  and retain strict final focus assertions with sanitized failure diagnostics.

- Persist background mount failures, degraded control/readiness and failed uploads
  in Activity once per profile/fault transition, including verified status recovery.
  Retain bounded log-write retries without hiding measured failures or touching
  recovery records/caches. Keep unchanged Activity text and keyboard selection
  stable; add English/German messages and real owned-process failure regressions.

- Remove historical definition/token/executable fingerprint gates and the
  missing-history gate for old mount recovery records. Let rclone process current
  backend settings, preserve schema-v1/v2 recovery and accept supported revalidated
  executable updates. Keep actual cache/queue safety checks and affected-rename
  guards.

- Prevent orphaned retained writes after remote renames or backend changes.
  Persist rclone-reported inner cache paths, block affected renames until clean
  recovery, and preserve retained writes if a different empty namespace opens.
  Add English/German guidance, schema-v1 preservation and real source/protection
  regression coverage. The initial historical hash/legacy gates are superseded
  by the policy above.

- Record the mount implementation audit.
  Reconcile the specification with the implemented UI and document missing
  background-failure Activity events, exceptional-start UI cleanup, a reproduced
  orphaned-write/false-clean recovery blocker after remote rename, and remaining
  backend/package evidence. Record the two full-gate failures, reproduced F2
  focus-precondition failure and unresolved snapshot-cleanup cause.
  Production behavior is unchanged.

- Remove the repetitive Notes column from the native remote list in English
  and German.

- Skip `config_fs_advanced` when every applicable advanced field is already
  answered, including accepted form defaults. Keep genuinely open fields and
  provider authorization questions available; finish completed advanced rounds
  without another Yes/No question. Only Save publishes the draft.

- Reuse applicable form values and accepted defaults as native rclone answers
  when creating remotes with additional provider questions. Crypt filename and
  directory encryption settings no longer repeat during advanced question rounds;
  blank private/required inputs remain available for provider questions.

- Place Unmount before Edit and Remove in active mount context menus, matching
  the existing Mount-first order for stopped profiles in both languages.

- Place Mount before Edit and Remove in mount context menus. Hide Add in mount
  and remote context menus while a profile or remote is selected; keep Add in
  both main menus with the existing availability checks and shortcuts.

- Remove the redundant action-button row from the Mounts tab. Keep adding,
  mounting, unmounting, Details and start cancellation available through the
  main menu and context menu with their existing availability checks.

- Display keyboard shortcuts, including F2 for renaming, in remote context menus
  opened by right-click or keyboard, matching the English/German main menu.

- Allow F2 to rename the selected remote through the existing guarded workflow;
  show the shortcut in the English/German menu and remote help.

- Prefill the rename dialog with the current remote name while keeping it editable.
  Preserve cancellation and the empty name field when duplicating a remote.

- Remove the redundant configuration-file confirmation from remote duplication
  and renaming, including renames after dependent-graph review. Retain Crypt,
  dependency, removal and mount-safety confirmations and all write safeguards.

- Run reauthorization through the same native assistant as remote creation and
  editing, without another configuration-file confirmation. The explicit action
  answers rclone's initial token-renewal question; browser sign-in starts on Next
  and the renewed token remains a draft until Save. Preserve other provider
  questions, cancellation, Back, source identity and same-mode conflict checks.

- Standardize remote and mount removal actions as Remove/Entfernen in native
  main/context menus, confirmations, keyboard help and related safety guidance.

- Shorten singular remote actions in the shared main/context menus in English
  and German. Retain plural reload/dependency captions, mnemonics and shortcuts.

- Standardize the German mount action as Einhängen across main/context menus,
  the mount button and related mounting guidance, retaining native mnemonics.

- Shorten mount editing/removal menu captions to Edit/Remove in English and
  Bearbeiten/Entfernen in German, shared by the main menu and context menu.

- Show only available runtime actions in mount context menus. Keep Edit, Delete
  and Details visible with their existing enablement rules; omit Cancel start
  outside startup and stop/remount/Explorer/cache actions when unavailable.
  Preserve native mouse/keyboard parity and existing English/German captions.

- Simplify English/German unmount, force-stop and exit confirmations with plain
  instructions and clear consequences. Retain native dialogs, default refusal,
  upload/cache safety checks and the explicit forced-stop data-loss warning.

- Use full VFS caching for the General purpose preset and new mount forms,
  caching reads as well as writes. Preserve saved profile values and the
  Conservative and Read-only presets.

- Recognize saved VFS presets from all persisted settings when reopening a mount
  profile, instead of always displaying Custom. Keep every visible VFS field in
  sync on preset changes and preserve custom settings and cancellation. Add
  English/German native preset transition, durable readback and validation tests.

- Refresh the visible configuration and remote rows together after the last
  clean unmount, including configuration changes made by rclone while mounted.
  Deliver the validated revision before remount or other completion actions;
  revoke stale GUI readiness on reload failures. Preserve selected remote UUIDs,
  keyboard focus, redacted Details and strict stale-editor rejection. Add real
  English/German mount/unmount/Details/remount regressions across all configuration
  sources and both protection modes, plus negative delivery/stop cases.

- Keep saved mount profiles usable after restarts. Refresh UUID-derived remote
  names after configuration delivery and validate rclone's final configuration
  after the last clean stop. Add explicitly confirmed interrupted-mount resume
  using the exact retained target/cache, with native reservation/handle checks
  and preserved launch intent on failures. Retain pending VFS uploads for rclone
  to resume, without automatic replay. Correct mount confirmation call signatures,
  including normal unmount and Exit. Add English/German recovery guidance and
  real child-process crash/upload and native cancellation regressions.

- Keep measured upload/queue/error counters visible while native cache handles
  remain in use. Distinguish waiting for handle release from an unavailable
  handle check in English/German, and explain automatic recovery after delayed
  rclone/Windows closes. Recheck RC counters after an apparently clear cache probe
  so uploads enqueued during native handle release cannot reuse earlier zero
  counters. Retain conservative normal-stop checks and all caches.

- Correct native workflow test synchronization: keep real configuration readbacks
  on the worker, wait for deferred setup forms to finish, and deliver pending
  native messages before assigning initial focus. Retain strict focus, threading,
  cancellation and safety assertions without increasing timeouts. Collect native
  window states only on focus assertion failure, excluding field values/titles.

- Remove the repeated configuration-file confirmation after confirming remote
  deletion. Keep the definition-only deletion warning, cancellation, dependency
  blocking, revision checks and mode-preserving transactional backups.

- Reuse one operation-scoped source readback when preparing remote creation and
  edits. Remove the duplicate source controller while retaining fresh credential,
  executable, source identity/byte checks, same-mode backups, candidate readback
  and explicit Save validation. Expire the snapshot before returning to a dialog;
  reject changed context, copied/expired scopes and source changes during copying.

- Reuse one bounded HTTP connection pool per short-lived rclone configuration
  controller, including readiness and OAuth polling. Close it on every exit and
  discard endpoint/authentication state before native cleanup. Retain fresh
  controller/configuration lifetimes, verified executable and credential checks,
  timeouts, response bounds and safe error mapping; never replay response cookies.

- Build configuration and remote-list views from one fresh rclone read on the
  worker, including revision-bound remote UUIDs. Reuse the committed view after
  remote Save instead of starting another reload/list cycle. Retain source,
  executable, credential, revision and transaction checks; preserve native list
  selection and focus without caching configuration values or changing labels.

- Populate existing remote passwords directly in native protected password fields
  masked with asterisks. Preserve unchanged values, save actual edits and retain
  native partial editing; remove the separate saved-password display. Clearing a
  loaded optional password removes it; required passwords still need valid input.
  Keep decoded values in memory only and exclude them from review, diagnostics,
  logs and command-line arguments. Translate empty/unavailable states in German.

- Focus the advanced-settings checkbox when entering a remote settings page
  without visible provider fields, including Dropbox. Make the page change
  apparent to keyboard/screen-reader users and retain normal field focus for
  other providers. Add English/German native navigation and real-metadata tests.

- Update the Windows x64 baseline to CPython 3.15.0 and wxPython 4.3.2.
  Refresh the uv lock and development targets, and require the Python 3.15
  runtime and wx extension in standalone packages. Reject obsolete Python 3.14
  replacements in package regression tests. Existing dated validation reports
  retain their original runtime.

- Reduce repeated rclone work in synchronous remote operations. Reuse executable
  hash validation only while Windows handles prevent mutation/replacement, and
  cache one public provider schema per executable and launch context. Retain
  fresh configuration, credential, source/revision and candidate readback checks;
  release executable leases before waiting for the next user decision.

- Add an explicit quick development check with the fast pytest layer and existing
  static/catalog/Bandit checks. Support additional selected integration/native
  files or node IDs without marker exclusions. Preserve the default full quality
  gate, coverage thresholds and dependency audit; document focused selection and
  the distinction between development feedback and the full check suite.

- Preserve valid backend names containing spaces in configuration metadata and
  the native Configuration list. Share the existing bounded identifier rule
  across metadata, providers and remote identities, retaining invalid-value
  redaction. Add real-rclone source/protection and English/German native regression
  coverage for audit A3 without changing backend option semantics or config data.

- Let rclone own backend option semantics through authenticated HTTP RC. Replace
  blanket Crypt flag restrictions and independent Crypt/FTP semantic checks with
  explicit Crypt risk acknowledgement, rechecked before candidate publication.
  Preserve imported Boolean spellings visibly, explain content/integrity risks in
  English/German and qualify the Crypt table label. Retain trust, secret,
  dependency and config-transaction safeguards. This supersedes the earlier A2
  option-ban policy below.

- Match rclone's exact boolean interpretation in remote safety checks. Reject
  imported Crypt data-encryption/integrity bypass flags such as `t`, fail closed
  on malformed security flags, and validate both FTP TLS modes. Add real-rclone
  regressions for all configuration sources/protection modes, candidate
  publication, unchanged source data and actual encrypted content (audit A2).

- Validate the complete selected dependency path before every connection test.
  Reject unknown wrappers and unsafe nested SFTP options before backend contact,
  while retaining independent safe tests and stricter whole-graph mutation
  checks. Explain blocked tests in English/German and add real-rclone/SFTP
  regressions across configuration sources and protection modes (audit A1).

- The audit reproduced underlying-wrapper trust and imported Crypt boolean
  safety defects and identified valid backend names shown as unknown.

- Rename the application to btClone throughout native UI, English/German catalogs,
  Python package/imports, helper commands, metadata, scripts and documentation.
  Deliver `btClone.exe` with Windows product/version information and `btclone` source,
  wheel, command and gettext identities. Use btClone application directories,
  credential services, activation pipes and configuration mutexes. Remove obsolete
  product aliases and storage/credential fallback selection. Keep native storage
  validation and plaintext operation without credential-store access.

- Populate remote edit fields with saved server addresses, usernames and ordinary
  URLs from rclone. Respect the distinction between Sensitive diagnostic metadata
  and password input without backend/field allowlists. Preserve saved passwords,
  tokens, private-key bodies and credential-bearing URLs, redact review/diagnostics,
  and keep nonpassword OAuth answers private without password obscuring.

- Keep the read-only remote name keyboard-focusable when editing. Tab and
  Shift+Tab reach the labelled native edit instead of the identity panel;
  Back restores name focus and typing still cannot rename the remote.

- Save remote drafts and configurations directly to the selected configuration
  without repeating the configuration-path confirmation. Retain binding/revision
  checks, same-mode backups, conflict rejection and separate destructive warnings.

- Start provider setup and supported browser OAuth directly on Next from remote
  settings, including expanded advanced settings. Use rclone's own default client
  credentials when available. Keep authorization in a validated private draft
  until explicit Save; Back/Cancel discards it without changing the bound config.
  Open setup outside the result-timer callback so modal workers can deliver results.

- Complete provider questions and browser OAuth inside the native remote setup
  dialog. Keep optional client IDs/secrets/tokens under advanced settings, offer
  browser sign-in only from rclone's actual continuation, and retain private
  manual-token input. Show selectable progress/errors, reopening and cancellation
  until verified publication; save only after the full setup succeeds.

- Implement genuine Crypt setup/edit, existing-target selection and key-loss
  warnings independently of configuration encryption. Add exact Crypt/alias/chunker
  dependency graphs, reviewed rename propagation and guarded deletion with shared
  same-mode backup, UUID and recovery transactions.
- Support real rclone browser OAuth and reauthorization using owned async RC jobs,
  private-loopback browser opening, observable progress, cancellation/timeouts and
  conflict-safe token publication. Keep codes/tokens/client secrets out of diagnostics.
- Deliver English/German native controls and disposable Crypt local/WebDAV, OAuth
  peer, recovery and negative-path regressions.

- Consistently use Remote/Remotes in English menus, setup, help, validation and
  diagnostics. Preserve German Verbindung/Verbindungen wording and translations;
  network-connection guidance retains its distinct meaning.

- Remove the Actions and Reload buttons from the Connections tab. Keep reload
  and all contextual commands in the connection menu and native context menu,
  with existing keyboard shortcuts, availability checks and focus restoration.
  Refresh English/German catalogs and native menu/worker regressions.

- Show connection-test outcomes immediately in a selectable native result dialog.
  Display success, classified failure or unsupported listing in the Validation
  column, with English/German text and focus restored to the connection list.
  Keep changed configuration/remote identities untested until a new check.

- Label connection-type selection explicitly and consistently use "Verbindung"
  throughout the German interface, including menus, help, diagnostics and errors.
  Refresh compiled translations and add catalog/native selection regressions.

- Focus the read-only current-configuration details when opening or reopening
  configuration management. Keep background refreshes from moving keyboard focus.

- Open rclone installation selection at startup only without a saved choice or
  when its executable fails revalidation. Keep valid selections in the background
  and retain Tools > Installations, exact-path checks and dismissal behavior.
  Add English/German native restart, missing/invalid/timeout and focus regressions.

- Use native, non-editable dropdown lists for Vendor and every suggested-value
  option. Preserve saved/custom defaults and allow nonexclusive custom values
  through labelled field Details, with German translation and native regressions.

- Replace the connection assistant's advanced-settings expander with a native
  checkbox, localized as "Erweiterte Einstellungen anzeigen" in German.
  Preserve input when hiding fields; select the checkbox on advanced validation errors.

- Move Remotes to the first, initially selected tab. Keep Activity/Preferences
  shortcuts and context-sensitive help bound to their actual pages.

### Guided connection setup

- Replace the technical remote form with a native Name / Connection settings /
  Review and save assistant, with Back/Next navigation and collapsed advanced
  settings. Use direct editable fields instead of repeated Keep/Set/Remove choices.
- Track actual field changes, preserve blank saved secrets and redacted URLs,
  and expose intentional saved-value removal through compact field details.
  Review field names without displaying submitted values or credentials.
- Add complete German messages, native navigation/preservation regressions and
  refreshed accessibility procedures. Existing transactional services, source
  identity checks remain in force.

### Dynamic remote configuration

- Discover providers and typed option metadata from the selected external rclone;
  add native English/German Basic/Advanced forms, secure secret preservation,
  explicit Keep/Set/Remove and noninteractive continuation.
- Add a functional Remotes view, keyboard/menu/context actions, selectable redacted
  diagnostics and real bounded read-only connection tests with distinct outcomes.
- Add same-mode candidate/backup create/edit/duplicate/rename/delete using supported
  authenticated RC APIs, conflict/readback validation and conservative wrapper
  blocks. Schema 2 adds nonsecret config-scoped remote UUIDs, atomically coupled to
  binding/journal completion and crash reconciliation. Support both helper schemas.
  Verify a private recovery copy before schema-1 migration; bind new forms to the
  reviewed configuration revision and bound retained test snapshots.
- Add real local/WebDAV/SFTP/FTP and private-key fixtures, both protection/source
  modes, native worker workflows, cancellation/faults, migration and package probes.
  Backend credentials never enter process arguments, logs or manager databases.

### Security coverage and installer outcome validation

- Added recovery, candidate/readback, credential-identity, metadata, archive,
  trust, process/Job, IPC and native resource failure regressions. Real adapters
  remain exercised with disposable files and isolated credential namespaces.
- Measure the complete production source tree, including unimported namespace
  adapters, and enforce 95% per non-UI module and 85% overall in the manually
  invoked local quality gate. Missing measurements cannot bypass the gate.
- Reject non-object or malformed installer-helper responses as unknown outcomes,
  preserving installation evidence instead of exposing an unhandled exception.
  No installer is retried automatically and no security threshold is reduced.

### Rclone compatibility evidence

- Replaced the discovery-only registry with version-specific Windows amd64
  evidence: 1.75.1 dependency checks and the 1.75.2 configuration integration
  baseline, covering all three source modes and both protection modes and the packaged helper.
- Documented operation/protection prerequisites, future unverified capabilities
  and outstanding manual gates. The coverage follow-up closes the earlier metric
  gap. The baseline is not a runtime version
  cutoff or permission to bypass probes, switch binaries or update installations.
- Added local policy consistency/evidence validation and negative regressions.
  New Onedir builds include the policy snapshot and its SHA-256 manifest binding;
  missing, contradictory or mismatched policy blocks new delivery.

### Local verification workflow

- Removed the GitHub Actions workflow and hosted automation requirements from
  the product specification and contributor documentation.
- Retained the manually invoked local quality, integration and packaging commands
  and their existing security, accessibility and localization requirements.

### Configurations, protection and recovery

- Added native English/German source selection, direct default/explicit use,
  optional private creation/import, actual protection/readiness and redacted
  remote metadata. Opening preserves existing bytes, permissions and passwords.
- Added UUID-bound immutable launch contexts, exact rclone-led default discovery,
  approved location snapshots and explicit review of external/source changes.
  Plaintext operations never require keyring, credentials or password helpers.
- Added lazy explicit Windows WinVaultKeyring with same-user local persistence,
  immutable password generations and a registered-reference private-pipe helper
  that works in the windowed package without storing secrets in arguments,
  environment values, SQLite, diagnostics or password files.
- Added authenticated bounded loopback RC, real rclone save/conversion/rotation,
  mode-preserving backups/exports, verified restore and explicit missing-file/
  missing-credential recovery. Private candidates, held file identities and
  durable intent retain unknown outcomes instead of overwriting newer data.
- Added native process Job ownership, bounded descendant cleanup, exact backup
  deletion authority and retained credential generations. Configuration protection
  changes preserve crypt fields, token values and unknown backend options.
- Added real source/native/package and failure regressions, both-language
  workflows, catalog validation and packaged encrypted helper verification.
  Included the pywin32 timezone dependency needed by held file inspection.

### Compact installation UI

- Replaced the permanent dependency selector with a native status overview and
  a reusable installation dialog, opened once at startup and through Tools.
  Rechecks and background results never reopen a dismissed selector.
- Replaced routine read-only status fields with wrapping native text, moved
  selectable technical evidence to Details and installation instructions to Help.
  Show installation buttons for missing dependencies and cancellation while active.
- Preserved real worker services, explicit selection/installation consent, safe
  ownership and error handling. Added English/German messages and native startup,
  menu, focus, selectable-detail and progress regressions.

### Runtime and dependency discovery verification

- Fixed English fallback for empty/truncated German MO catalogs and invalid
  catalog character sets without altering damaged resources or suppressing
  unrelated failures. Added parser and real startup/diagnostic regressions.
- Extended standalone smoke with three real corrupt/missing-catalog recovery
  starts and guaranteed restoration of the fresh build's original resource.
- Passed the 174-test locked quality gate and rebuilt the Onedir package with
  two language starts, three recovery starts and external-payload exclusion.

### Runtime and dependency discovery audit

- Recorded a fresh 163-test locked quality run and retained-package validation,
  separating current checks from earlier network/build evidence.
- Reproduced an unhandled truncated-catalog error
  that prevents the required English fallback. That audit changed documentation
  only; the completion entry above records its subsequent correction.

### Dependency discovery and selection

- Added explicit native English/German dependency-installation consent, version/
  source/destination review, real byte/stage progress, download cancellation,
  selectable outcomes, restart-required state and repair guidance.
- Added reviewed signed-checksum rclone and signed-publisher WinFsp sources,
  bounded HTTPS/redirect/size/hash checks and complete ZIP-layout validation.
- Added separate private rclone installation, atomic non-overwriting directory
  commit, real PE/version re-probe and explicit selection. Existing installations,
  application settings, configurations and global PATH are preserved.
- Added Windows MSI trust/revocation/certificate verification and full-interface
  UAC installation through an owned bounded helper. Closing never terminates an
  external MSI or converts uncertainty into successful cancellation.
- Added independent durable ownership/installation/restart metadata, held Windows
  identities and fixed-leaf cleanup. Interrupted/unknown outcomes reconcile without
  repeating installations; unverified evidence is retained.
- Added negative, native and real integration regressions, reproducible source
  verification and onedir manifest/helper proof.

### Packaging

- Removed obsolete build outputs and intermediate packaging directories at the
  user's request. Retained the verified historical Onedir package
  and changed build/documented paths to tool-independent names.

- Switched the implementation plan, locked build tooling and Windows packaging
  to PyInstaller 6.22.3 with explicit Onedir mode, `_internal` resources, no UPX
  and no compiler requirement. Removed superseded packager dependencies.
- Preserved German catalogs, Windows bindings, license notices, build manifest,
  environment SBOM and external dependency exclusion. Builds reject existing
  output roots and retain incomplete artifacts and isolated smoke evidence.
- Kept frozen Windows DLL lookup local to the manager so external rclone probes
  do not inherit the bootloader's bundled-library search directory.

### Native runtime

- Added the real native Dependencies, Activity and Preferences application,
  keyboard/menu actions, selectable errors and bounded background work.
- Added transactional SQLite nonsecret settings, local private state checks,
  schema v1, revision conflict detection, corruption preservation, and same-user
  session-scoped single-instance activation.
- Added external rclone PATH/registration discovery, explicit selection and
  restart revalidation, held x64 executable/version/identity checks, bounded
  cancellable process output, and separate real WinFsp runtime/version detection.
- Added locked CPython 3.14.7/wxPython 4.3.1 tooling, strict core typing, regression
  and native tests, Babel/gettext English/
  German resources, and catalog coverage/placeholder/plural checks.
- Added standalone build/smoke, German wheel/sdist resources, forbidden external
  payload gates, license notices, manifest and labeled build-environment SBOM.
- Updated architecture and limitations.

The structural-preparation entries below describe the preceding repository state.

### Added

- Set up layer directories, resource, test and script locations, and contributor
  documentation.

### Changed

- Renamed the existing implementation plan to `docs/IMPLEMENTATION_PLAN.md`,
  matching AGENTS.md references.
- Aligned AGENTS.md, the plan, and scaffold documentation on CPython 3.14 x64
  and the latest stable wxPython release (4.3.1 verified on 2026-10-13).
