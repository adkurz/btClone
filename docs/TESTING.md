# Verification

Use the exact uv lock on Windows x64. Local gates are runnable; hosted CI has not
run because no Git remote exists. The workflow supports manual dispatch only.

## Quality commands

```powershell
uv sync --locked
uv lock --check
uv run --locked python scripts/check.py
```

The project gate fails on the first failing command and runs:

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked pytest -q --cov --cov-report=term-missing --cov-report=xml
uv run --locked bandit -r src -ll
uv run --locked pip-audit --skip-editable
```

Pyright is strict for domain, application and infrastructure. Local declaration
shims cover only the used pywin32 subset; native tests verify the actual API.
Bandit medium/high results block this gate; reviewed low findings are recorded.
pip-audit skips the editable manager itself and audits installed dependencies.

## Catalog workflow

```powershell
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
# Review/edit the German PO, then:
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
```

The scripts use Babel extraction and PO/MO APIs. `babel.cfg` documents the same
UTF-8 Python extraction policy for pybabel. Validation compares semantic message
IDs/contexts, rejects missing/fuzzy entries, validates named placeholders/plurals,
and rejects nonliteral translation calls. Generated timestamps and line movement
do not constitute extraction drift. German MO is generated, not versioned, and
is force-included in wheel/sdist after compilation.

## Real integration and packaging

```powershell
uv run --locked pytest -m integration -q
uv run --locked pytest -m native -q
uv run --locked python scripts/package.py --smoke
uv build --no-sources
git diff --check
```

External rclone tests use the installed compatible executable read-only; locking
tests use an isolated copy. Native GUI tests use a real wx event loop and worker
services. Production-entry-point subprocess tests cover restart, absent PATH
discovery, no keyring imports, startup corruption, and second-instance activation.
Registry mocks are only negative-path fixtures; real WinFsp detection separately
inspects the installed runtime. No production configs, credentials or cloud data
are used. A skipped external-rclone test is not successful integration evidence.

PyInstaller 6.22.3 uses its prebuilt Windows x64 bootloader, requiring no MSVC
installation. The script compiles catalogs and builds explicitly with `--onedir`,
`--windowed`, `--noupx` and the `_internal` runtime layout. It
scans forbidden payloads, generates manifest/notices/build-environment SBOM, and
starts real English/German screens from another working directory. Smoke logs
must show completed discovery and no catalog/error event. Three additional
standalone starts temporarily use an empty, truncated, then missing German
catalog in the fresh build; each must complete discovery with one catalog
diagnostic and no startup error. The original catalog is restored even on failure.
`package-evidence.json` records `smoke_runs=2` and
`catalog_recovery_smoke_runs=3`. Failed gates retain `build.incomplete`.
This automated verification is neither
screen-reader acceptance nor clean-machine release acceptance.

The default executable is
`dist/phase1/RcloneManager/RcloneManager.exe`. Keep its whole directory.
The latest completion build is `dist/phase1-2-complete/RcloneManager`.
Output roots must be new; repeat with `--output-dir dist/phase1-next`.
The build script never deletes/reuses existing or incomplete builds. `build.incomplete`
remains until every requested gate passes. Per-build work, spec and isolated smoke
state are retained under `target/package-<id>`; successful evidence is written
to `<output-dir>/package-evidence.json`. `--check-only <application-directory>`
validates required runtime files, German resources and forbidden payloads.
The Python runtime's `_internal/base_library.zip` is the only allowed inner ZIP.

For disposable source probes, use an **absolute** new `--state-dir` whose parent
exists. `--language en|de` is a temporary verification override; ordinary users
save the preference. `--smoke-seconds N` closes after the real background check.
Do not use production application state for smoke tests.

Actual results: [PHASE1_VALIDATION.md](PHASE1_VALIDATION.md). Pending manual checks:
[PHASE1_ACCESSIBILITY.md](PHASE1_ACCESSIBILITY.md).

## Phase 2 dependency verification

Download only reviewed artifacts into a **new** private cache (its parent must
exist). This command never starts MSI, accepts a license, changes PATH or updates
an installed dependency. It verifies actual TLS downloads, bounded byte counts,
hashes and native WinFsp signature/publisher/revocation policy:

```powershell
uv run --locked python scripts/verify_dependency_sources.py --download-dir target/phase2-review-next
$env:RCLONE_MANAGER_REVIEW_DIR = (Resolve-Path target/phase2-review-next).Path
uv run --locked pytest -m integration -q
uv run --locked python scripts/package.py --smoke --output-dir dist/phase2-next
```

`RCLONE_MANAGER_REVIEW_DIR` is a test-only fixture location. Without it, tests
look under `target/phase2-review`; missing artifacts skip the affected real
integration tests and must be reported as unrun. Both cache/build roots refuse
existing outputs. Never include these caches in application artifacts.

Installer outcome/UAC API fixtures test orchestration only. Real rclone tests
extract the reviewed ZIP, execute its version probe, commit into disposable
program directories, reload the journal and verify exact discovery/selection.
Actual read-only WinTrust tests include the reviewed MSI and an unsigned fixture;
they do not install a driver. See [Phase 2 evidence](PHASE2_VALIDATION.md) and
[disposable Windows/manual acceptance](PHASE2_ACCESSIBILITY.md).
