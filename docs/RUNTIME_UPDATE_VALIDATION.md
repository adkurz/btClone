# Python 3.15 and wxPython 4.3.2 runtime update

Current follow-up (2026-10-16): native test-driver synchronization was corrected
without weakening focus assertions or changing application code. The unchanged
full gate now passes; see [current native test verification](NATIVE_TEST_STABILITY_VALIDATION.md).
The exact intermittent Win32 trigger remains unproven. The original update
results, counts and open-at-the-time acceptance statements below are retained as
historical evidence rather than a statement of the current full-gate status.

Requested: 2026-10-15. Verification: 2026-10-15 to 2026-10-16.
Scope: update the existing Windows x64 application runtime,
development targets and standalone artifact checks at the user's request.
Phase scope and product behavior remain unchanged.

## Selected runtime and dependency changes

- The already installed CPython 3.15.0 x64 is selected by `.python-version`.
  `pyproject.toml` requires Python >=3.15,<3.16; Ruff and strict Pyright target 3.15.
- wxPython is pinned to 4.3.2, loading wxWidgets 3.3.4 and
  `wx/_core.cp315-win_amd64.pyd` in the synchronized environment.
  [PyPI's release files](https://pypi.org/project/wxPython/4.3.2/) list the
  CPython 3.15 Windows x64 wheel (checked on 2026-10-15).
- `uv lock` retains all other existing package versions and adds numpy 2.5.4
  as a wxPython dependency. Python-specific wheels and environment markers
  are resolved again for 3.15. PyInstaller remains 6.22.3.
- Package validation requires `python315.dll` and the CPython 3.15 wx extension.
  Positive/missing-runtime tests use the new ABI; two negative regressions
  reject Python 3.14 files substituted for either required component.
- AGENTS.md, the implementation plan, runtime ADR and source instructions
  describe the new baseline. Dated earlier validation reports retain the
  versions actually used for those runs.

## Executed verification

- `uv python find 3.15.0`: selected the existing
  `AppData/Local/Python/pythoncore-3.15-64/python.exe` installation.
- `uv lock`, `uv sync --locked`, `uv lock --check`: passed. The project `.venv`
  was recreated with the installed interpreter and locked dependencies.
- A real import probe confirmed Python 3.15.0, 64-bit AMD64, wxPython 4.3.2,
  wxWidgets 3.3.4, the CPython 3.15 extension and PyInstaller 6.22.3.
- `uv run --locked python scripts/check.py --quick`: passed, **594 tests**,
  406 integration/native cases deselected, in 9.27s for pytest. Ruff lint and
  format (231 files), strict Pyright (zero errors/warnings), rclone policy,
  all **420 German messages** and compilation passed. Bandit reported zero
  medium/high findings and eight existing low findings.
  Log: `target/python315-quick-check.log`.
- `uv build --no-sources`: passed, producing the wheel and source archive.
  Archive inspection confirmed `Requires-Python: <3.16,>=3.15`,
  `Requires-Dist: wxpython==4.3.2` and the compiled German MO in both artifacts.
  Log: `target/python315-distribution-build.log`.
- `uv run --locked pytest -q --no-cov -rs tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change`:
  one skip, **Windows error 1314** prevents native symlink creation on this host.
  This does not establish linked-configuration acceptance and does not change
  the full gate's coverage. Log: `target/python315-link-check.log`.
- `uv run --locked pip-audit --skip-editable`: passed, no known vulnerabilities
  in the installed locked dependencies. The editable btclone project is skipped
  by the documented policy. Log: `target/python315-dependency-audit.log`.

### Full quality gate and native focus follow-up

`uv run --locked python scripts/check.py` completed the entire pytest selection
on Python 3.15.0 with **998 passed, one failed and one skipped in 3,092.59s**.
The skip is the separately confirmed Windows error 1314 above. Real external
rclone fixtures used the installed executable selected from PATH.
All static/catalog checks passed first.
Log: `target/python315-full-check.log`.

The sole failure was
`tests/test_native.py::test_real_views_preferences_background_discovery[en]`:
its final `wx.Window.FindFocus()` returned `None` instead of the language choice.
The preceding persistence, selection/discovery, native labels, activity and
status assertions passed. The test and production focus behavior are unchanged.
The cause of this single failure is **not established**; it remains an open
native focus/acceptance finding, not a corrected or waived assertion.

Follow-up verification, without changing assertions or increasing timeouts:

- `uv run --locked pytest -q --no-cov tests/test_native.py::test_real_views_preferences_background_discovery`:
  **two passed in 2.88s**, English and German.
  Log: `target/python315-native-reproduction.log`.
- With `COVERAGE_FILE=target/python315-native.coverage`,
  `uv run --locked pytest -q --cov --cov-report=xml:target/python315-native-coverage.xml tests/test_native_choices.py tests/test_native.py`:
  **17 passed in 7.29s**, including the preceding real dropdown tests and both
  language variants of the failed workflow. Full-suite coverage files were
  preserved. Log: `target/python315-native-coverage.log`.

**The full quality gate is not green.** Its fail-fast orchestration stopped after
pytest, so it did not run coverage acceptance or its later Bandit/audit steps.
Bandit passed separately as part of the quick gate and the dependency audit
passed separately as recorded above. The generated full-suite coverage is
measured evidence only, not accepted coverage. The full gate has not been rerun.

### Fresh standalone package

- `uv run --locked python scripts/package.py --smoke --output-dir dist/python315-wx432-2026-10-16`:
  passed. The fresh Onedir contains **1,969 files** with Python 3.15.0,
  wxPython 4.3.2 and PyInstaller 6.22.3 confirmed in the build manifest.
  Required `python315.dll` and CPython 3.15 wx extension checks passed.
- Both English/German discovery starts and all three damaged/missing-catalog
  recovery starts passed. The original catalog was restored.
- Configuration verification against actual external **rclone 1.75.2** passed:
  four plaintext and four encrypted GUI starts, private UTF-8 helper delivery,
  rejection after credential removal and cross-identity rejection, four cold
  remote-metadata probes and four stable-identity restart probes.
- `uv run --locked python scripts/package.py --check-only dist/python315-wx432-2026-10-16/btClone`:
  passed again after all smoke checks, **1,969 files**. The package excludes
  external rclone/WinFsp and retains the compatibility policy with its SHA-256
  recorded in the build manifest.
  Optional-import PyInstaller warnings remain in the build log; all required
  artifact and real startup/helper checks passed.

Build: `dist/python315-wx432-2026-10-16/btClone`; deliver its entire directory,
including `_internal`. Logs/evidence: `target/python315-package.log`,
`dist/python315-wx432-2026-10-16/package-evidence.json`, and
`target/phase3-package-1f02bd5f-cda8-4a6f-a6c8-323ea546155c/package-config-evidence.json`.

`git diff --check` passed. The changed documentation's 99 local links were
checked with no missing targets. No commit, publication or external dependency
installation was performed.

## Security, accessibility, localization and acceptance

The update changes interpreter and native GUI dependencies; it adds no UI strings,
configuration migrations, credential backend changes or external installers.
Existing configuration/source/protection and credential safety rules still apply.
The English/German catalogs are validated and recompiled for the selected runtime.

Fresh manual NVDA/JAWS, physical keyboard, scaling/high contrast, fresh-login,
live-account and clean-machine/UAC/driver acceptance are unrun. Earlier manual
acceptance applies to its original versions and does not establish those checks
for the new wxPython build. Runtime implementation is complete; acceptance
remains pending, including the open full-suite focus finding above. Phase 5
also retains its previous acceptance-pending status; no later phase is
implemented by this update.
