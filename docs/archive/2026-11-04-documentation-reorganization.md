# Documentation reorganization — 2026-11-04

Baseline: `9e6a168` (Phase 10 acceptance and current documentation). This report
covers the subsequent documentation-only changes left for user review.

## Change and preservation

Replace the accumulated status and verification logs with current entry pages.
Keep both complete former document bodies in the through-2026-11-04 snapshots,
with relative link targets adjusted for relocation. Redirect incoming historical
section references and keep current policy/procedure references on the current
guide. Existing phase-specific reports and evidence paths remain in place.

The new guide describes the actual locked mypy/runner/catalog/package commands,
source/protection matrices, English native workflows, all-catalog checks,
disposable fixtures, native input ownership and separate manual acceptance.
No production code, tests, dependencies, credential policy, accessibility
requirements or runtime localization resources change. No prose tests are added.

## Verification

Commands used a workspace-local cache:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick
uv run --locked python target/documentation-reorganization/check_docs.py
git diff --check
```

- The first quick attempt stopped with 155 passed and one failure: Windows
  denied `os.link` while creating a disposable Hardlink test fixture in
  `test_hardlinked_source_is_rejected_without_touching_retained_state`.
  Evidence: `target/checks/dd0f51468cde47b89161311730793712/`.
- The same unchanged quick command outside the filesystem sandbox passed:
  **2,556 tests in 43.22 seconds**, Ruff lint/format, strict mypy (105 files),
  compatibility policy, validation/compilation of 878 German messages and Bandit
  (zero medium/high findings). Evidence:
  `target/checks/57726e7d3ab4403f9a978a5e94e976f7/`.
- The one-off documentation checker validates repository-local Markdown files
  and heading fragments, table test filenames and preservation of both original
  document bodies against the baseline, allowing only relocated Markdown link
  targets. It passed; detailed inventory/results and the local checker are in
  `target/documentation-reorganization/`.
- `git diff --check` passed. The remaining diff is documentation only.

Full coverage/dependency audit, integration/native suites, packaging, physical
NVDA/JAWS, scaling/high contrast and live-account/Windows acceptance were not
rerun. Phase 10 remains accepted; these checks establish no new beta artifact.
