# Development scripts

- `check.py`: full fail-fast locked Ruff/Pyright/tests/catalog/security/dependency
  gate by default. `--quick` runs static/catalog/Bandit checks and tests excluding
  integration/native, without coverage or dependency audit. Add `--tests <file-or-node-id> ...`
  with `--quick` to run affected integration/native tests without marker exclusions.
- `check_coverage.py`: require the complete measured production inventory,
  95% per non-UI security/domain module and 85% overall after the fresh full
  pytest run; reject missing or invalid evidence without coverage exclusions.
- `rclone_policy.py`: validate recorded per-version Phase 10 compatibility scope,
  numeric proven baseline, pending acceptance and repository evidence references;
  no dependency launch, installation or version-only authorization.
- `translations.py`: extract/update/check/compile Babel resources; check rejects
  drift, missing/fuzzy strings, mismatched placeholders and invalid plural forms.
- `package.py --smoke`: PyInstaller onedir, manifest, license notices, labeled
  build-environment SBOM, forbidden-payload scan and real English/German starts.
  Includes a validated compatibility-policy snapshot and its build-manifest hash.
  Phase 8 also seals all payload files, verifies a portable candidate ZIP and
  runs `verify_desktop_package.py` for hidden login, second-instance restoration,
  real both-mode mount read/write and native safe Exit on disposable data.
- `portable.py`: exclusive release manifest/ZIP creation and complete SHA-256
  member validation; not a signature or a replacement for release acceptance.
- `verify_scheduling_package.py --package <application-directory>`: ordinary
  packaged scheduler in six source/protection cases, actual additions, restart
  deduplication and native EN/DE schedule history; included by `package.py --smoke`.
- `verify_dependency_sources.py --download-dir <new-directory>`: real bounded
  HTTPS downloads/hash/native trust checks into a fresh private test cache;
  never executes an installer or modifies existing dependencies.

Run with `uv run --locked python scripts/<script>.py`. See
[TESTING.md](../docs/TESTING.md) for exact arguments and prerequisites.
