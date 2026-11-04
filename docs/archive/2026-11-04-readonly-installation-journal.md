# Read-only installation journal — 2026-11-04

Historical intermediate change, superseded by the user's explicit removal of
installer compatibility. See the
[subsequent removal](2026-11-04-remove-installation-compatibility.md).
The results below retain the scope of the earlier revision.

Baseline: `b99c6f4`. This focused change addresses repository-review issue 4.
Phase 10 remains accepted; current work is bug fixes and beta preparation.

## Change and retained behavior

`InstallationStore` now always opens the existing legacy SQLite database with
`mode=ro` and `query_only=ON`. Remove creation/schema initialization, writable
mode, installer-run reading/writing, completion and terminal-history pruning.
Keep only bounded, validated discovery records and a private connection scope.
Remove the unused production `Stage` and `InstallRun` models and update startup
to use the read-only adapter directly.

`tests/legacy_installation_helpers.py` constructs historical fixtures through
SQLite in disposable test storage, independently of the production reader.
Replace obsolete installer-writer tests with read-only preservation and negative
cases. Keep real executable discovery, native startup with unknown pending intent,
storage-link rejection and shared held-file safety tests. Pending run payloads
remain opaque, including malformed data: they are neither interpreted nor changed.

No persistence migration or removal of existing databases/staging is performed.
Retain application ID/schema, integrity, size, record-count, field and unsafe-leaf
checks. Real executables still require the normal validation and explicit
selection. Credential behavior, native UI, accessibility and English/German
runtime messages are unchanged.

## Verification

The documented locked command used a workspace-local uv cache:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_install_journal.py tests/test_storage_leaf.py tests/test_entrypoint.py
```

The final run outside the filesystem sandbox passed (exit 0):

- **2,520 quick tests** passed in 43.24 seconds, without failures or skips.
- **85 selected cases passed, eight skipped**, in 12.57 seconds. The selected
  fast cases overlap the quick layer. Actual rclone discovery from a historical
  record passed; native English startup/restart/second-instance and unknown-run
  preservation passed. Junction rejection before SQLite opening passed for all
  storage adapters and sidecars. Eight real file-symlink cases require unavailable
  Windows privilege; they do not establish symlink success-path acceptance.
- Ruff lint/format, strict mypy (**100 source files**), compatibility-policy
  validation, validation/compilation of **878 German messages**, and Bandit
  passed (zero medium/high findings, 15 low, no added exclusions).
- Evidence: `target/checks/11cd5e588fc2426389b568287f20b003/`.

The initial sandbox run stopped at an unrelated Bisync hardlink test with Windows
access denied after 167 passes. Static/catalog checks had passed; focused tests
were not reached. Its evidence remains in
`target/checks/389ae003dc344942945a8c7dc4aff5bc/`. The final run used the normal
Windows test environment; no permission-related skips or weakened assertions
were introduced for this change.

Final diff and local documentation-link checks passed. Changes after the gate
only record results in documentation; production and test code are unchanged.

The full release/coverage/dependency-audit gate, new source/portable build and
physical NVDA/JAWS checks were not run for this bounded change. Phase 10 remains
accepted; this report does not certify a beta artifact.
