# Rclone compatibility evidence correction

Historical report: the phase-based registry validator was removed on 2026-11-04.
The commands and package resource below describe the original verification.
See [current compatibility notes](../compatibility/README.md) for tested versions
and [current verification](TESTING.md) for the beta/release workflow.

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Historical Phase 3 correction evidence below is retained. The user subsequently
accepted Phase 3 live/NVDA tests on 2026-10-13. Current Phase 4 capability and
package results are recorded in [Phase 4 validation](PHASE4_VALIDATION.md).

Date: 2026-10-13. Scope: the stale discovery-only registry (audit point 2), local
validation and new Onedir delivery. Phase 3 remains **Implementation complete —
acceptance pending**. No commit or publication.

## Corrected evidence and behavior

`compatibility/rclone.json` schema 2 retains **1.75.1 dependency-only evidence**
and records **1.75.2** for seven proven Phase 3 capability groups: executable and
config discovery, config management, encryption, authenticated RC, source/package
password helper and recovery. It links version-specific reports and applicable
test/probe files. All three source modes and both protection modes are recorded
for the complete Phase 3 baseline.

`minimum_api_version` is the lowest complete **recorded integration baseline**,
not an upstream introduction version or numeric runtime cutoff. Listed and
unlisted versions retain the real executable/operation/protection checks.
The installed directory's `1.75.1` label does not override process output:
the current production dependency adapter reports **1.75.2 ready amd64**.

Future provider workflows, OAuth refresh, crypt content operations, mounting,
transfers and schedules remain unverified. Preserved crypt/token fields and local
authenticated RC fixtures do not establish those workflows. Manual/coverage gates
remain pending. See [registry semantics](../compatibility/README.md).

`scripts/rclone_policy.py` checks schema, scope contradictions, evidence paths,
per-version modes, pending acceptance and numeric baseline ordering. The local
quality command runs it. Validation checks recorded-claim consistency; it does
not treat the presence of a report/test file as proof that a test passed.

New packages include the exact validated `compatibility/rclone.json` snapshot.
`build-manifest.json` binds it by SHA-256. Source policy is checked before a new
output root is reserved; assembly checks require the policy, and completed
delivery/`--check-only` also require its manifest. Missing, malformed, contradictory
or hash-mismatched snapshots fail without rewriting retained artifacts.
Earlier packages remain unchanged historical evidence. Neither external
dependency is added to application payloads.

Main files: `compatibility/rclone.json`, `compatibility/README.md`,
`scripts/rclone_policy.py`, `scripts/check.py`, `scripts/package.py`,
`tests/test_rclone_policy.py`, `tests/test_package.py` and linked phase/testing/
limitation documentation. No production credential/file-operation or UI behavior
was changed. No application strings were added; English/German remains at 246
validated messages. No new manual accessibility acceptance is claimed.

## Actual local verification

Windows x64; locked CPython 3.14.7, wxPython 4.3.1, keyring 25.7.0,
PyInstaller 6.22.3; external rclone **1.75.2**. Disposable fixtures and unique
`btClone-test-*` vault entries only; no production configs or cloud data.

| Command/check | Observed result |
|---|---|
| `uv run --locked pytest -q tests/test_rclone_policy.py tests/test_package.py` | 45 passed; repeated after the final mandatory-manifest check, 45 passed |
| `uv run --locked python scripts/check.py` | Ruff lint/format, strict Pyright, policy validation, Babel check/compile, pytest, Bandit and dependency audit passed |
| Full pytest component | 289 passed, 1 native-link skip, 310.18 seconds; 3415/3999 lines = 85.40% overall; domain 100% |
| Final `uv run --locked ruff check .` and `uv run --locked ruff format --check .` | Passed; 134 files formatted |
| `uv run --locked python scripts/rclone_policy.py` | 2 versions, 7 verified capability groups, manual acceptance pending |
| `uv lock --check` | Passed; lockfile unchanged |
| `uv run --locked python scripts/package.py --smoke --output-dir dist/rclone-compatibility-2026-10-13` | Fresh Onedir build, resource/payload checks and actual source/package integration passed |
| `uv run --locked python scripts/package.py --check-only <historical-delivery>` | Passed; 1,963 files, required policy/manifest and no forbidden dependency payload |
| Source/package policy and manifest hash | Identical SHA-256 `ab59b96bf6e49100a25c7decf7d0e4cf38196185b97e8cddc3710bc56c00747f` |
| `git diff --check` | Passed; final source/tests/documentation diff inspected |

The full gate preceded the final mandatory-manifest refinement. That packaging
boundary was then rechecked with the focused 45-test suite, repository-wide Ruff
checks, the fresh real build/smoke and final artifact check. Bandit: six reviewed
low findings, zero medium/high. Dependency audit: no known vulnerabilities.
German catalog: 246 validated/compiled messages. The normal-user gate rerun
followed a sandbox denial of uv's interpreter cache, not a product failure.

Quality log: `target/rclone-compatibility-quality.log`.
Build log: `target/rclone-compatibility-package.log`.
Fresh package: `<historical-delivery>`; deploy the
whole directory with `_internal`. No `build.incomplete` remains. This is an
unsigned development build, not accepted 1.0 release output.

`dist/rclone-compatibility-2026-10-13/package-evidence.json` records 1,963 files,
two language starts and three damaged/missing-catalog recovery starts. Its linked
`target/phase3-package-94e629f3-0802-4701-9962-da0115d6d2bf/package-config-evidence.json`
records rclone 1.75.2, four plaintext and four encrypted starts across languages/
restarts, `helper_rejection=true` and `helper_cross_identity=true`. The helper's
private-pipe and missing/deleted credential checks are real package probes.
Policy is byte-identical to source and matched the completed manifest.

## Remaining acceptance

No fresh-login/other-account/clean-machine, physical-keyboard NVDA/JAWS,
high-contrast/scaling or privileged native-symlink acceptance was performed.
No live cloud account or WinFsp driver installation was used. The existing
95% security-module coverage target remains unmet; see
[Phase 3 evidence](PHASE3_VALIDATION.md). These unrelated acceptance obligations
are retained explicitly, not closed by updating compatibility metadata.

Subsequent [security coverage follow-up](SECURITY_COVERAGE_VALIDATION.md): the
95% per-module target is now met and enforced. The historical metrics and package
hash above are preserved; fresh coverage/build evidence belongs to that follow-up.
Only the resolved coverage item is removed from the current policy's pending
list. Runtime prerequisites and every remaining manual obligation stay intact.
