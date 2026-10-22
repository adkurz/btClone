# Phase 9 verification — 2026-10-22

Status: **Implementation complete — acceptance pending**. Phase 9 implements real
directory copy, move and one-way sync, UUID-bound profiles, mandatory previews and
explicit review, measured progress, cancellation, fresh retry, filters, limits,
version backups, backend-aware integrity checks and durable history. Scheduling
and bidirectional synchronization are outside this phase. The first release
remains version 1.0 after Phase 10 release acceptance.

Implementation and policy: [ADR 0009](adr/0009-transfers.md).
Usage: [Transfers](TRANSFERS.md). No commits or publishing were performed.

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
