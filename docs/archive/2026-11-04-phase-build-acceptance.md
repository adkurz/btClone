# Separate phase and build acceptance — 2026-11-04

Baseline: `319ad94`. The user accepted Phase 10 on 2026-11-04 and requested
removing the compatibility validator's fixed pending-acceptance requirement.
Current work remains bug fixes and preparation for the first beta test.

## Change and current behavior

Compatibility policy schema 3 records `phase_acceptance` separately from rclone
version evidence and `release_checks_pending`. A phase may be pending or accepted;
acceptance requires its decision date and repository-relative evidence. Pending
decisions cannot carry acceptance-only fields. Both empty and nonempty release
checklists are valid independently of the phase status. An empty checklist grants
no build release acceptance. Version records cannot carry the former ambiguous
`acceptance` field. Version dates, capabilities, numeric baseline, source/protection
matrix and evidence-path checks retain their existing requirements.

The repository records the confirmed Phase 10 decision and retains unestablished
release scenarios. The command reports the actual phase status and remaining
check count. New build and portable manifests still start with pending release
acceptance. A packaging regression uses the accepted policy to verify that
neither manifest inherits phase approval. No application runtime, configuration,
credential, native UI, accessibility or English/German message behavior changes.

Existing policy snapshots, manifests and packages are not rewritten. The current
validator requires schema 3; historical schema 2 snapshots retain their dated
format and require their corresponding historical tooling for structure checks.
This change does not certify a beta artifact or declare a published release.

## Verification

The documented command passed outside the filesystem sandbox (exit 0):

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_rclone_policy.py tests/test_package.py tests/test_portable.py
```

- **2,516 quick tests passed** in 42.61 seconds, without failures or skips.
- **71 selected cases passed** in 1.30 seconds, without failures or skips. These
  overlap the fast layer and are not additional distinct tests. They cover
  independent phase/checklist combinations, invalid decisions and references,
  package policy hashes, source evidence and pending build/portable manifests.
- Ruff lint/format (**531 files**), strict mypy (**98 source files**), compatibility
  validation (**two versions, 15 capability groups**), validation/compilation of
  **877 German messages**, and Bandit passed (zero medium/high findings, 15 low,
  no skipped files or `nosec` lines).
- Evidence: `target/checks/7bbd867260944c478f332b41ef2f7c5a/`.
- Local Markdown file-link validation and `git diff --check` passed. Subsequent
  edits record these documentation results only.

The initial direct pytest attempt could not create its default sandbox temporary
directories. A workspace-local temporary directory resolved that restriction;
the sandbox then blocked the Windows junction test. The documented gate therefore
runs outside the sandbox, as in the preceding repository validation. Its first
run stopped after 1,120 passes at a test fixture missing the newly required phase
evidence; that fixture was corrected before the final run. The failed gate's
evidence remains in `target/checks/34283a1d68384353a5c297a304c3f5ea/`.

Full release/coverage/dependency-audit, a new PyInstaller build, real application
workflows and physical NVDA/JAWS checks are outside this bounded tooling change
and were not rerun. Existing user phase acceptance remains in force.
