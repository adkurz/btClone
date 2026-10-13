# Development scripts

- `check.py`: fail-fast locked Ruff/Pyright/tests/catalog/security/dependency gate.
- `translations.py`: extract/update/check/compile Babel resources; check rejects
  drift, missing/fuzzy strings, mismatched placeholders and invalid plural forms.
- `package.py --smoke`: PyInstaller onedir, manifest, license notices, labeled
  build-environment SBOM, forbidden-payload scan and real English/German starts.
- `verify_dependency_sources.py --download-dir <new-directory>`: real bounded
  HTTPS downloads/hash/native trust checks into a fresh private test cache;
  never executes an installer or modifies existing dependencies.

Run with `uv run --locked python scripts/<script>.py`. See
[TESTING.md](../docs/TESTING.md) for exact arguments and prerequisites.
