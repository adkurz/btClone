# Development scripts

- `check.py`: full fail-fast locked Ruff/mypy/tests/catalog/security/dependency
  gate by default. `--quick` runs static/catalog/Bandit checks and tests excluding
  integration/native, without coverage or dependency audit. Add `--tests <file-or-node-id> ...`
  with `--quick` to run affected integration/native tests without marker exclusions.
  Test execution stops after the first failure; `--keep-going` gathers additional
  failures for diagnosis. `--workers 1` forces serial execution; the default is
  six workers for explicitly reviewed isolated functions, capped to selection size.
- `test_runner.py`: complete fresh collection/completion evidence and optional
  combined subprocess coverage. Native/shared-resource tests stay serial;
  reviewed directory mounts and independent integration matrices run in small
  batches, ordered using bounded historical timing hints. See
  [test performance](../docs/TEST_PERFORMANCE.md).
- `check_coverage.py`: require the complete measured production inventory,
  95% per non-UI security/domain module and 85% overall after the fresh full
  pytest run; reject missing or invalid evidence without coverage exclusions.
- `translations.py`: extract/update/check/compile Babel resources. Automatically
  discover every `resources/locale/*/LC_MESSAGES/btclone.po`; check rejects drift,
  missing/fuzzy strings, mismatched placeholders and invalid locale-specific
  plural forms. Update and compile process every discovered catalog.
- `rclone_translations.py` checks and compiles the sparse `rclone_options.po`
  catalogs. Refresh the translation template from a selected external rclone.

  ```powershell
  uv run --locked python scripts/rclone_translations.py extract --rclone (Get-Command rclone).Source --output target/rclone-options.pot
  ```

  Create the output directory first if needed. Copy the entries you want to
  translate to the locale's `rclone_options.po`. Preserve `msgctxt` and `msgid`
  and edit `msgstr`. For changed help, review the new text and use its newly
  extracted entry. Specific labels take priority over the existing shared
  `option/label` entries. Missing entries use the English fallback. The quality
  gate checks and compiles both catalog types without invoking rclone. Add a
  locale under `resources/locale/<locale>/LC_MESSAGES/`, using Babel locale
  names such as `fr_CA`. The Windows package and Python distributions include
  compiled catalogs by path. On restart, Preferences discovers the compiled
  locale and marks it as rclone-only if the application uses its English
  fallback for that locale.
- `package.py --smoke`: PyInstaller onedir, license notices,
  forbidden-payload scan and real English starts.
  Renders `docs/manual-en.md` and `docs/manual-de.md` into offline HTML manuals
  included in both the installer and the portable ZIP. Python-Markdown replaces
  `[TOC]` with links to the main sections of each manual.
  German catalog damage/recovery probes remain as resource tests with English fallback.
  Runs `verify_desktop_package.py` for hidden login, second-instance restoration,
  real both-mode mount read/write and native safe Exit on disposable data.
  Uses Inno Setup 7 to build the per-user setup executable and places it in
  `dist` by default. Select an existing `ISCC.exe` with `--inno-compiler <absolute-path>`
  or let the build look in the standard program folders and `PATH`.
  `--portable-only` builds and checks the portable ZIP without ISCC. The build
  manifest, build-environment SBOM and artifact checksum stay in the isolated
  work directory under `target`.
- `portable.py`: in-memory payload inventory, exclusive ZIP creation and
  SHA-256 validation of every archive member.
- `verify_scheduling_package.py --package <application-directory>`: ordinary
  packaged scheduler in six source/protection cases, actual additions, restart
  deduplication and native English schedule history; included by `package.py --smoke`.

The former dependency-download/MSI-verification script has been removed.
Retained-write upgrade tests use an externally obtained reviewed rclone ZIP
and `tests/rclone_archive.py`; see the [fixture prerequisites](../docs/TESTING.md#real-integration-and-packaging).

Run with `uv run --locked python scripts/<script>.py`. See
[TESTING.md](../docs/TESTING.md) for exact arguments and prerequisites.
