# Verification

These are the current local verification instructions for btClone. Phase 10 was
accepted on 2026-11-04; current work is bug fixes and preparation for the first
beta test. See [project status](PHASE_STATUS.md). Historical results and earlier
commands are in the [verification archive](archive/README.md); they do not
certify the current tree or a new beta package.

## Environment and prerequisites

Run commands from the repository root on Windows x64, using CPython **3.15.2**,
wxPython **4.3.2** and the locked environment:

```powershell
uv sync --locked
```

If the default uv cache is unavailable in a restricted session, use a
workspace-local cache for that session:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
```

Real rclone workflows need a separately installed compatible `rclone.exe`
available to the test process through PATH. Mount tests also need a usable
external WinFsp installation and an unelevated interactive session. Dependencies
are installed and maintained outside btClone. Missing prerequisites and skipped
cases must be reported as unrun integration, not passed evidence.

Tests use disposable files, isolated state directories and unique credential
namespaces. Never use production configurations, credentials, cloud data or
caches. Run native GUI tests and package probes sequentially on an unlocked,
otherwise unused Windows desktop. OAuth tests share callback port 53682 and
remain serial. See [runner isolation and evidence](TEST_PERFORMANCE.md).

## Development feedback

For a bounded fix:

```powershell
uv run --locked python scripts/check.py --quick
```

This runs Ruff lint/format, strict mypy, compatibility-policy validation,
catalog validation/compilation, tests excluding `integration` and `native`,
and Bandit. It does not generate or accept coverage and omits the dependency
audit. Existing full-run coverage evidence is preserved.

Add affected integration/native files or pytest node IDs explicitly:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_configurations.py::test_direct_plaintext_rc_and_restart_no_keyring tests/test_config_native.py
```

Selected tests run after the fast layer without marker exclusions and without
coverage. Files run in full, so their fast cases may overlap the first group;
do not add both counts as distinct tests. Paths are relative to the repository
root. Quote node IDs containing spaces or shell metacharacters. `--tests` requires
`--quick`; invalid or empty selections fail rather than silently passing.

The gate stops after the first failure. `--keep-going` gathers diagnostic
failures without accepting the run. The default is six bounded workers for
explicitly reviewed independent integration functions; native and shared-resource
cases remain serial. `--workers 1` forces serial execution. See
[test performance](TEST_PERFORMANCE.md) for standalone runner commands and the
rules for extending parallel selection.

## Test scope

Choose tests by behavioral impact, including negative paths, rather than only
by the edited filename. Applicable configuration safety workflows retain all
three sources (`RCLONE_DEFAULT`, `EXPLICIT_PATH`, `MANAGED_PRIVATE`) and both
plaintext/encrypted modes. Plaintext must work without keyring or a password
helper. Preserve direct-use bytes, external-change detection, missing-credential
recovery and workload coordination checks.

Native UI and packaged workflow tests use **English only**. Baseline native
mount/transfer workflows retain all six source/protection pairs in
`native_mount_helpers.MOUNT_CASES`. Source-independent UI mechanics may use
`UI_CASES` (default plaintext and explicit encrypted); this does not reduce
configuration-, credential- or recovery-dependent matrices. Every discovered
PO catalog retains translation, placeholder, plural, fallback and locale-formatting
coverage in addition to English source/fallback checks.

Do not add tests for pure wording changes or copy prose into expected values.
Retain text assertions with functional, security or accessibility value. Native
label checks do not replace physical keyboard or screen-reader acceptance.

Keep posted keyboard input scoped to owned test windows and restore modifier
state even on failure. Wait for the actual native workflow/callback result
across event-loop turns; worker idleness alone does not prove modal completion.
Preserve strict focus assertions and bounded cleanup instead of masking races
with global input, repeated focus assignment or arbitrary sleeps.

## Workflow selections

The examples below identify useful starting files, not complete safety matrices
for every change. Include related faults, integration and native cases according
to the affected behavior. Use `check.py --quick --tests` with those files/node IDs.

| Affected behavior | Starting selection |
|---|---|
| Configuration discovery, direct use, protection and recovery | `test_config_discovery.py`, `test_configurations.py`, `test_config_safety.py`, `test_config_recovery.py`, `test_config_credentials.py`, `test_config_native.py` |
| Remote CRUD, Crypt, OAuth and trust | `test_remotes.py`, `test_remote_connections.py`, `test_remote_safety.py`, `test_remote_test_trust.py`, `test_phase5_remotes.py`, `test_phase5_oauth.py`, `test_phase5_native.py` |
| Mount launch, refresh and pending-write recovery | `test_mounts.py`, `test_mount_readiness.py`, `test_mount_configuration_refresh.py`, `test_mount_recovery_identity.py`, `test_mount_exit_safety.py`, `test_mount_native.py`, `test_phase7_mounts.py` |
| Transfers, preview and configuration authority | `test_transfers.py`, `test_transfers_integration.py`, `test_transfer_safety.py`, `test_transfer_configuration_integration.py`, `test_transfers_native.py` |
| Scheduling and Bisync | `test_scheduling.py`, `test_scheduling_integration.py`, `test_schedule_authority_integration.py`, `test_bisync.py`, `test_bisync_integration.py`, `test_phase10_native.py` |
| Native controls, focus and keyboard handling | Affected `*_native.py` files, `test_native_keyboard.py`, `test_ui_layout.py`; select source/protection cases according to the policy above |
| Localization and formatting | `test_translation_catalogs.py`, `test_localization.py` and affected localized formatting tests |
| Packaging, dependencies and startup | `test_package.py`, `test_entrypoint.py`, `test_dependencies.py`, `test_frozen_runtime.py`, plus a fresh package smoke when applicable |

All filenames in the table are under `tests/`. More detailed historical
selections and their original limits remain in the
[archived workflow guide](archive/TESTING_THROUGH_2026-11-04.md#workflow-selections).
Use the current language, runtime and runner policies above when rerunning them.

## Full quality gate

Use the unchanged full gate for the beta/release artifact, broad refactors and
changes whose impact cannot be bounded:

```powershell
uv lock --check
uv run --locked python scripts/check.py
```

The gate runs Ruff lint/format, strict mypy for domain/application/infrastructure,
compatibility-policy validation, catalog check/compile, the complete freshly
collected test inventory, current coverage validation, Bandit and pip-audit.
Bandit medium/high findings block the gate; pip-audit excludes only the editable
application distribution. Local pywin32 stubs do not replace real adapter tests.

Coverage must include every production Python file, including unimported
adapters and standalone helpers: **95% per non-UI module** and **85% overall**,
using exact counts. A failed test run, missing inventory or stale coverage report
cannot establish acceptance. The runner verifies exact completion of the fresh
selection and writes evidence under `target/checks/<id>/`; see
[test-run evidence](TEST_PERFORMANCE.md#complete-selection-and-current-coverage).
Packaging and manual checks remain separate from this gate.

## Catalog workflow

When runtime messages change:

```powershell
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
# Review and translate each affected PO catalog, then:
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
```

Babel validation discovers all `resources/locale/*/LC_MESSAGES/btclone.po`
catalogs and rejects extraction drift, missing/fuzzy entries, invalid
placeholders/plurals and nonliteral translation calls. MO resources are generated
and included in builds; compilation alone does not establish catalog validity.
Documentation-only changes do not require new runtime translations or prose tests.

## Real integration and packaging

After the full gate and the relevant source workflows, build into a **new**
output directory; choose another name if the example already exists:

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/beta-next
uv run --locked python scripts/package.py --check-only dist/beta-next/btClone
# Optional source/wheel delivery, after compiling catalogs:
uv build --no-sources

git diff --check
```

Keep the entire Onedir application directory, including `_internal`, together.
The package gate checks resources, forbidden payloads, the manifest-bound
compatibility policy, notices/SBOM and portable integrity. Smoke additionally
runs ordinary English startup, German-resource fallback, configuration/helper,
desktop/mount, transfer and all-six-pair scheduling probes on disposable state.
No rclone or WinFsp payload is bundled. See [package scripts](../scripts/README.md)
and [portable usage](PORTABLE_README.txt).

Output destinations are never overwritten. Failed builds retain `build.incomplete`
and are not deliverable. Per-build work/state stays under `target/package-<id>`;
successful evidence is written to `<output-dir>/package-evidence.json`.
A structure-only `--check-only` pass does not replace the smoke workflows.
Use an absolute new `--state-dir` for direct source/package probes, never normal
application state. Verification flags are not end-user setup requirements.

Retained-write upgrade regressions need an externally obtained reviewed rclone
**1.75.1 Windows amd64 ZIP**, in addition to the currently installed rclone and
WinFsp. Obtain the archive from the official
[versioned rclone source](https://downloads.rclone.org/v1.75.1/rclone-v1.75.1-windows-amd64.zip)
and select its absolute path with `BTCLONE_PREVIOUS_RCLONE_ZIP`, or keep the
existing `target/phase2-review/rclone.zip` cache. The test-only validator in
`tests/rclone_archive.py` checks the retained review's exact **31,488,864 bytes**,
SHA-256 `200eb602c126d82aa38b51e0f6b9ae837473ff99b51278d3f6f837574c494d6e`
and complete safe ZIP layout before extracting to disposable test directories.
It does not install or replace normal dependencies. An absent archive skips
the affected regressions; wrong bytes fail instead of being accepted.

The obsolete downloader, source manifest, WinFsp MSI fixtures and trust helpers
have been removed. Old caches/evidence remain untouched; `BTCLONE_REVIEW_DIR`
is no longer used. Historical installer/UAC/driver-maintenance procedures remain
dated evidence, outside current product scope. Current detection, selection and
real mounts still need evidence.

## Manual checks and recording results

Record actual commands, source revision, tool versions, evidence locations,
failures/skips and artifact identity separately from unrun scenarios. A source
quick check does not certify full coverage, dependency audit or a package.
Physical NVDA/JAWS, German text expansion, scaling/high contrast, real Windows
login, live-provider OAuth and clean-machine/recovery outcomes require their own
recorded scope. Preserve the user's phase acceptance without inventing individual
scenario results. See the [packaged acceptance procedure](PHASE10_VALIDATION.md#remaining-release-acceptance)
and [current limitations](KNOWN_LIMITATIONS.md).

Add new results as a separate dated report and link it from `CHANGELOG.md` and
any affected design/usage document. Keep this page focused on current commands
and policy. The [archive index](archive/README.md) explains the preserved history.
