# Small repository leftovers — 2026-11-04

Scope: item 6 from the repository review, on top of source revision `12a586e`.
Phase 10 is accepted. This is maintenance for the first beta test, with no new
feature phase or artifact release acceptance.

## Changes

- Remove the unused `pytest-mock` development dependency from `pyproject.toml`
  and `uv.lock`. No test, fixture or pytest configuration uses its plugin.
  Synchronize the local environment so validation runs without the plugin.
  All other locked package versions remain unchanged.
- Remove 132 obsolete messages from the German PO catalog. Babel parsing confirms
  that all 877 active messages retain their IDs, translations, contexts, flags,
  source locations and comments. Compiling the before/after catalogs with Babel
  produces identical MO bytes. The POT and active English/German messages are
  unchanged; catalog validation and compilation remain required.
- Remove five `.gitkeep` files from the populated application, domain,
  infrastructure, locale and UI directories.
- Replace outdated phase descriptions in the preferences/dependency service,
  probe environment documentation and source-boundaries README. The current
  build default (`dist/beta-next`) and ADR index titles were already corrected
  before this change. Historical reports, test identifiers and disposable
  fixture payloads keep their recorded names.

There is no runtime behavior, schema, credential policy, security or native
accessibility change. No wording-only tests are added. Existing localization,
package and behavioral checks remain intact.

## Verification

`uv lock --offline` with the workspace cache could not resolve uncached package
metadata. Repeating with the existing local uv cache succeeded: 109 packages
resolved and only `pytest-mock==3.17.0` removed. `uv sync --locked --offline`
with that cache succeeded and removed the installed plugin.

`uv lock --check --offline` with the workspace cache passed (109 packages).
A direct comparison against `HEAD:uv.lock` confirms that only pytest-mock was
removed and no other version changed. Python import discovery confirms the
plugin is absent from the synchronized environment. All five directories remain
populated without their placeholders. The compiled MO file also matches the
catalog compiled from `HEAD` byte for byte.

The first `uv run --locked python scripts/check.py --quick --tests
tests/test_typechecking_integration.py` run stopped after 167 passing tests at
`test_hardlinked_source_is_rejected_without_touching_retained_state`: the sandbox
denied `os.link` with WinError 5. Ruff lint/format, mypy and catalog check/compile
had passed. Evidence: `target/checks/7e3271b4f97b4cb7b565de0ac6101baa/`.
The same command passed outside the sandbox with unchanged tests:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_typechecking_integration.py
```

- Ruff lint and format passed (533 files already formatted).
- Strict mypy passed for 98 source files.
- Babel check and compile passed for all 877 active German messages.
- All 2,478 quick tests and both real mypy integration tests passed.
- Bandit reported zero medium/high issues (15 low, no skipped files).
- Evidence: `target/checks/dea3470fb53b4cc29d432c4a300375a4/`.

All local Markdown file links resolve. `git diff --check` passed and the final
diff was inspected. No commits, tags or releases are created.

Full release/coverage, dependency audit, a fresh package build,
native workflows and physical NVDA/JAWS acceptance are not rerun for this
bounded cleanup. Existing phase acceptance is unchanged.
