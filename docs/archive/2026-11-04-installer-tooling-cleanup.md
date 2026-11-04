# Installer tooling cleanup — 2026-11-04

Baseline: `353b84f`. This report covers repository-review issue 3, removing
obsolete dependency download and installer-verification tooling. Phase 10 remains
accepted; current work is bounded bug fixing and beta preparation.

## Change and retained behavior

Remove `infrastructure/{download,archives,manifest,installer_trust,windows_trust}.py`,
`trust_helper.py`, `resources/dependency_sources.json` and
`scripts/verify_dependency_sources.py`. Remove the unused artifact/progress types
from the production installation model and redundant PyInstaller exclusions.
Delete tests exclusive to the removed downloader/manifest/MSI trust chain.

Only the older-rclone archive helper is needed by real retained-write upgrade
tests. Move its pinned 1.75.1 metadata and complete-layout ZIP validation to
`tests/rclone_archive.py`. The helper now verifies the pinned size and SHA-256
itself, using the same open input stream for verification and ZIP reading, before
writing exclusive files. Preserve cancellation, bounded sizes, path/ADS/link
rejection, case-insensitive duplicate checks and stream-fault tests. Retain shared
production helper-output and no-GUI dispatch tests in `test_helper_boundaries.py`.

The older ZIP remains an external test prerequisite. Existing caches, binaries,
legacy journals, read-only discovery, persistence schemas and credential policy
are unchanged. The old error codes/installation stages remain available for
existing records. UI, accessibility and English/German runtime messages are
unchanged; all 878 German messages still validate and compile.

## Verification

The locked development command used a workspace-local uv cache:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_archive_boundaries.py tests/test_helper_boundaries.py tests/test_package.py tests/test_entrypoint.py::test_real_entrypoint_without_rclone_and_without_keyring tests/test_mount_recovery_identity.py::test_real_in_place_rclone_update_resumes_retained_writes
```

Outside the filesystem sandbox it passed:

- **2,512 quick tests**, no failures/skips, in 43.38 seconds.
- **64 selected cases**, no failures/skips: four real retained-write/rclone-change
  cases across plaintext/encrypted and schema-v1/v2, plus 60 serial cases including
  native English startup without rclone/keyring, package policies, archive faults
  and helper boundaries. The selected fast cases overlap the quick run.
- Ruff lint/format, strict mypy (**100 production files**), compatibility-policy
  validation, validation/compilation of **878 German messages**, and Bandit
  (zero medium/high findings, 15 low; no exclusions added).
- Evidence: `target/checks/abf59593b1c7412abc11de8e62ef1458/`.

Initial sandbox-only direct pytest attempts could not create the default temporary
root, then could not create the Windows Junction in `test_package.py`. The same
unchanged tests passed through the gate outside the sandbox. No skip, assertion
or Windows safety requirement was weakened to obtain the passing result.

```powershell
uv build --no-sources --out-dir dist/installer-cleanup-source-2026-11-04
uv run --locked python scripts/package.py --output-dir dist/installer-cleanup-2026-11-04
uv run --locked python scripts/package.py --check-only dist/installer-cleanup-2026-11-04/btClone
```

- The first source-build attempt in the restricted network could not resolve
  pinned `hatchling==1.32.4`. The same build succeeded outside the sandbox using
  the normal uv cache; no dependency or lockfile was changed.
- Source archive and wheel built successfully. Direct inventory checks found
  no removed tooling in either archive. The **165-file wheel** includes the
  compiled German catalog and excludes tests; the **547-entry source archive**
  retains the test-only archive helper for development. The runtime imported
  directly from the actual wheel in an isolated interpreter without initializing
  keyring or resolving any of the removed modules.
- Fresh **1,990-file Onedir** and verified portable ZIP built successfully.
  The independent `--check-only` passed. Embedded-PYZ inventory (**1,410 modules**)
  contains the application and no removed installer modules or test helpers.
- An ordinary native English packaged start passed using fresh isolated state
  at `target/installer-cleanup-packaged-start`, recorded actual dependency
  discovery without error/catalog events, and created no installation journal
  or staging directory. No production configuration or cloud data was used.
- Additional local evidence: `target/installer-cleanup-distributions.json`,
  `target/installer-cleanup-package.log`,
  `target/installer-cleanup-packaged-smoke.json` and
  `dist/installer-cleanup-2026-11-04/package-evidence.json`.
- Local Markdown file links, Python import-boundary checks and `git diff --check`
  passed. Changes after the builds document results only; runtime, test and
  packaging code remain the versions exercised above.

Full coverage/dependency-audit gate, the complete `package.py --smoke` workflow
matrix, physical NVDA/JAWS, scaling/high contrast, Windows logon, live accounts
and clean-machine acceptance were not rerun. The source quick gate, selected
real integration/native cases, package inventory and isolated startup are bounded
evidence for this removal, not a new beta/release acceptance decision.
