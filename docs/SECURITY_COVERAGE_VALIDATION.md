# Security coverage and installer response validation

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Date: 2026-10-13. Scope: audit point 3, the 95% security/domain coverage target.
Existing compatibility/local-workflow changes are preserved. No Phase 4 feature,
commit, publication, production configuration or driver installation is included.

## Measurement and enforced scope

The old `source = ["btclone"]` package discovery omitted an unimported
adapter in a namespace directory: `infrastructure/windows_trust.py`. The new
filesystem source measures every Python file under `src/btclone`, including
that adapter and modules not imported by a particular test run. No `omit`,
coverage exclusion or `pragma: no cover` is introduced.

`scripts/check_coverage.py` checks the complete production inventory and exact
line counts. Every non-UI module must reach 95% individually: domain models,
application services/coordinators, infrastructure adapters, main/verification
entry points and password/trust/MSI helpers. UI presentation remains included in
the overall 85% threshold. New non-UI files inherit the stricter policy. Missing
or foreign measurements and malformed counts fail the command; empty initializer
modules are accounted for without pretending they contain executable lines.

The manually invoked `scripts/check.py` runs a fresh full pytest coverage session,
writes `coverage.xml` and `target/coverage.json`, then runs this gate before
Bandit/audit. A failed pytest run stops the command before coverage acceptance.
The measured percentages describe executed lines, not full branch, account,
screen-reader, driver or machine-crash acceptance.

## Behavioral regressions and correction

New tests check unchanged live bytes and active bindings after stale previews,
cancelled/invalid candidates, conflicting source/context/defaults, unsupported
protection commands, failed save validation and readback. Reconciliation cannot
repeat a write; original/candidate/missing/unknown outcomes retain or resolve only
the corresponding durable intent. Encrypted cross-identity restore registers a
target-owned immutable generation and preserves the source and old generation.
Backup bounds, malformed metadata and denied recovery reads preserve evidence.

RC tests cover readiness/output/deadline/cancellation, malformed/oversized input,
stream failure and exact-byte auth cleanup. Job/probe/IPC tests check ownership,
redacted errors, cancellation and closed handles. Storage tests cover unsafe
owners/ACLs, linked or unavailable paths, corrupt/oversized metadata and exhausted
records. Archive tests reject invalid layouts, truncation, excess bytes and
cancelled extraction. Installer tests retain unknown launch/reboot/commit evidence
without downloading again, overwriting existing tools or killing unrelated MSI.

Win32 ABI, HTTP and installer outcome fixtures exist only in tests and supplement
real Windows filesystem/vault/pipe/rclone/Job tests. The actual signed cached MSI
and an unsigned fixture also exercise the measured native trust adapter read-only.
No fixture is evidence that UAC or a driver installer succeeded.

A new malformed-helper regression exposed an installer response bug: JSON lists
could raise an uncaught `AttributeError` when used as dictionaries. The production
`msi_process.py` now validates the object, issue-string and integer-exit-code
types before use. Invalid responses become `OutcomeUnknown`, preserving the
coordinator's existing journal/no-repeat policy. Boolean exit codes are rejected.
No exception text or backend secret reaches normal diagnostics.

Main files: `pyproject.toml`, `scripts/check.py`, `scripts/check_coverage.py`,
`infrastructure/msi_process.py`; focused boundary/reconciliation tests and
`tests/native_faults.py`; testing/status/limitation/compatibility documentation.
No UI layout, widget labels or application messages change. The existing 246
German messages remain the localization scope; manual accessibility is separate.

## Verification

Locked Windows x64 CPython 3.14.7, wxPython 4.3.1 and keyring 25.7.0. Real rclone
fixtures use the external executable; credential entries have unique
`btClone-test-*` namespaces and are individually cleaned. Test state lives
in disposable local directories, never production configs or cloud accounts.

Focused development runs: 47 configuration/RC/Job/gate tests passed in 37.95s;
74 trust/MSI/helper/storage tests passed in 1.41s; 84 recovery/archive/process/IPC
tests passed in 61.26s. The last run's runpy fixture warning was corrected without
suppressing warnings. These subsets are not substitutes for the final full gate.

Final `uv run --locked python scripts/check.py`: **464 passed, 1 skipped in
377.38s**. Ruff lint/format, strict Pyright (0 errors/warnings), compatibility
policy, Babel validation/compilation, the exact coverage gate, Bandit and
dependency audit passed. German: 246 complete messages. Bandit: six reviewed
low findings, zero medium/high; pip-audit: no known dependency vulnerabilities.
The native symlink test still lacks the Windows privilege (error 1314); it is
unrun success-path acceptance, not a passing test. No warnings occurred in the
final full run. Quality log: `target/security-coverage-quality.log`.

The corrected inventory is **59 production modules, 4071 executable lines**;
**3766 covered = 92.51% overall**. All 46 non-UI modules reach at least 95%
individually; all domain modules reach 100%. The former 3999-line inventory
omitted the 64-line trust adapter; the 8 additional lines are the typed installer
response checks. The overall figures therefore use a corrected denominator.

| Security boundary | Current line coverage |
|---|---:|
| Config binding service | 141/144 = 97.92% |
| Config commit coordinator | 87/88 = 98.86% |
| Config transactions | 197/199 = 98.99% |
| Config file adapter | 117/120 = 97.50% |
| RC controller | 135/135 = 100% |
| Process/Job adapters | 62/62 and 79/79 = 100% |
| Native trust / trust policy / helper | 64/64, 39/39 and 24/24 = 100% |
| Installation coordinator / MSI / IPC | 178/178, 114/114 and 107/107 = 100% |
| Credentials / password helper | 51/53 = 96.23%; 53/54 = 98.15% |
| Remaining non-UI modules | 95% or higher individually |

The raw JSON/XML reports retain missing-line details, not only rounded summaries.
Native API failure fixtures still do not prove every corresponding physical
failure, power loss, privilege, account or driver scenario. No claim of 100%
branch coverage is made.

Fresh `uv run --locked python scripts/package.py --smoke --output-dir
dist/security-coverage-2026-10-13` passed. The Onedir artifact contains 1963 files,
two language starts and three catalog-recovery starts. Configuration evidence
records four plaintext and four encrypted starts with real external rclone
1.75.2, password-helper access/deletion rejection and cross-UUID delivery. All
requested gates completed; no `build.incomplete` remains. The compatibility
snapshot is manifest-bound; neither rclone nor WinFsp is bundled.

Artifact: `<historical-delivery>.exe`.
SHA-256: `5B328315CF623CAB16183D49AC907705AF0CFD1F04874F9DD9B82BBE7F44A12C`.
Build log: `target/security-coverage-package.log`; summary:
`dist/security-coverage-2026-10-13/package-evidence.json`; configuration evidence:
`target/phase3-package-e12c9faa-fe27-4530-b91a-32fa113240f7/package-config-evidence.json`.
The unsigned development artifact does not constitute manual release acceptance.

Final `uv lock --check`, `scripts/check_coverage.py`, `scripts/rclone_policy.py`,
`scripts/package.py --check-only <historical-delivery>`,
Ruff lint/format and `git diff --check` passed. Python commands used
`uv run --locked`; no dependency or lockfile change was required.

## Remaining acceptance

Physical-keyboard packaged NVDA/JAWS, scaling/high contrast, fresh same-user login,
other-account/clean-machine and privileged native-symlink acceptance remain
separate. Real WinFsp UAC/license/cancellation/rollback/restart checks still require
the deferred disposable Windows environment. No live cloud account is used.
Phase 3 remains `Implementation complete — acceptance pending`; successful
coverage does not waive these obligations.
