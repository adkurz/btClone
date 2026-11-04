# Remove installation compatibility — 2026-11-04

Baseline: `90ac8f4`. The user explicitly rejected retaining legacy installation
compatibility, including test-generated historical databases. This supersedes
the intermediate read-only journal cleanup and former journal-hint requirements.
Phase 10 remains accepted; current work is bug fixes and beta preparation.

## Change and current behavior

Delete the installation journal reader, installation domain models, test-fixture
builder and exclusive journal tests. Startup no longer looks for or opens old
installation databases. Dependency discovery uses bounded safe PATH/Windows
registration; the saved executable is revalidated directly and native browsing
remains available. Remove the application-assisted ownership inference and its
UI display branch. Existing preference schema, files and executables are preserved.

Retain shared held-file safety tests in `tests/test_owned_files.py` and storage
link/sidecar checks for current repositories. The startup regression supplies
unrelated non-database canaries, including retired filenames, and verifies they
are ignored and unchanged. It creates no historical database schema or journal
fixture. Current production executable validation remains exercised by real
rclone and native dependency-selector tests.

Update current scope, ADR, architecture, README, phase status and AGENTS.md to
remove the former journal discovery requirement. Historical evidence retains its
original outcomes. English/German catalog resources remove the assisted-installation
message; no new UI control or accessibility behavior is introduced. Credentials,
configurations, workload safety and current database migrations are unchanged.

## Verification

The locked focused command ran outside the filesystem sandbox, which does not
permit the suite's Windows hardlink/junction operations:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_dependencies.py tests/test_entrypoint.py tests/test_dependency_rescan_native.py tests/test_storage_leaf.py
```

It passed (exit 0):

- **2,494 quick tests**, no failures/skips, in 42.91 seconds. Shared held-file
  safety tests remain covered; removed counts belong to the deleted journal and
  its exclusive storage matrix, not reduced current-workflow assertions.
- **76 selected cases passed, eight skipped**, in 22.99 seconds. These include
  real rclone/WinFsp detection, native English startup/second-instance handling,
  unchanged ignored-file canaries, native rediscovery from all four main pages
  without implicit executable switching, and current-store junction/sidecar
  rejection. Fast cases overlap the quick layer. Eight file-symlink success
  cases require unavailable Windows privilege and remain unverified.
- Ruff lint/format, strict mypy (**98 source files**), compatibility-policy
  validation, validation/compilation of **877 German messages**, and Bandit
  passed (zero medium/high findings, 15 low, no new exclusions).
- Evidence: `target/checks/674e2a9f23ef4885a83443f1c5db1609/`.
- Local documentation file links, removed-module import checks and final
  `git diff --check` passed. Babel's trailing blank lines were normalized after
  the gate; catalog validation/compilation passed again. Production and test
  code were unchanged after the gate.

The full release/coverage/dependency-audit gate, new package and physical
NVDA/JAWS checks were not run for this bounded removal. No beta artifact is
certified by these focused source results.
