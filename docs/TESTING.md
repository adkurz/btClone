# Verification

These are the current local verification instructions for btClone. Phase 10 was
accepted on 2026-11-04; current work is bug fixes and preparation for the first
beta test. See [project status](PHASE_STATUS.md). Phase acceptance does not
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

This runs Ruff lint/format, strict mypy,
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
| Windows vault coordination, write confirmation and helper peers | `test_credential_lock.py`, `test_credential_readback.py`, `test_credential_concurrency.py`, `test_config_credentials.py`, `test_config_helpers.py` |
| Remote CRUD, Crypt, OAuth and trust | `test_remotes.py`, `test_remote_connections.py`, `test_remote_safety.py`, `test_remote_test_trust.py`, `test_phase5_remotes.py`, `test_phase5_oauth.py`, `test_phase5_native.py` |
| Mount launch, refresh and pending-write recovery | `test_mounts.py`, `test_mount_readiness.py`, `test_mount_configuration_refresh.py`, `test_mount_recovery_identity.py`, `test_mount_exit_safety.py`, `test_mount_native.py`, `test_phase7_mounts.py` |
| Transfers, preview and configuration authority | `test_transfers.py`, `test_transfers_integration.py`, `test_transfer_safety.py`, `test_transfer_configuration_integration.py`, `test_transfers_native.py` |
| Scheduling and Bisync | `test_scheduling.py`, `test_scheduling_integration.py`, `test_schedule_authority_integration.py`, `test_bisync.py`, `test_bisync_integration.py`, `test_phase10_native.py` |
| Native controls, focus and keyboard handling | Affected `*_native.py` files, `test_native_keyboard.py`, `test_ui_layout.py`; select source/protection cases according to the policy above |
| Localization and formatting | `test_translation_catalogs.py`, `test_localization.py`, `test_remote_metadata_text.py` and affected localized formatting tests |
| Packaging, dependencies and startup | `test_package.py`, `test_package_window_native.py`, `test_entrypoint.py`, `test_dependencies.py`, `test_frozen_runtime.py`, plus a fresh package smoke when applicable |

All filenames in the table are under `tests/`. Extend these starting selections
according to the actual behavioral impact and the policies above.

## Full quality gate

Use the unchanged full gate for the beta/release artifact, broad refactors and
changes whose impact cannot be bounded:

```powershell
uv lock --check
uv run --locked python scripts/check.py
```

The gate runs Ruff lint/format, strict mypy for domain/application/infrastructure,
catalog check/compile, the complete freshly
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
uv run --locked python scripts/rclone_translations.py check
uv run --locked python scripts/rclone_translations.py compile
```

Babel validation discovers all `resources/locale/*/LC_MESSAGES/btclone.po`
catalogs and rejects extraction drift, missing/fuzzy entries, invalid
placeholders/plurals and nonliteral translation calls. MO resources are generated
and included in builds. The rclone domain discovers and checks its own PO
files and permits untranslated upstream messages. Tests load every compiled
catalog, including added locales.
Documentation-only changes do not require new runtime translations or prose tests.

## Real integration and packaging

After the full gate and the relevant source workflows, build the portable ZIP:

```powershell
uv run --locked python scripts/package.py --smoke
# Optional source/wheel delivery, after compiling catalogs:
uv build --no-sources

git diff --check
```

The only deliverable is `dist/btClone-<version>-windows-x64.zip`.
To recheck it, extract it into a fresh directory and pass the extracted
`btClone` directory to `scripts/package.py --check-only`. Keep the entire
application directory, including `_internal`, together.
The structure check covers required runtime resources, notices and forbidden
payloads. During assembly the package builder verifies the complete ZIP
inventory and every member's SHA-256 against an in-memory payload inventory.
Smoke additionally
runs ordinary English startup, German-resource fallback, configuration/helper,
desktop/mount, transfer and all-six-pair scheduling probes on disposable state.
No rclone or WinFsp payload is bundled. See [package scripts](../scripts/README.md)
and [portable usage](PORTABLE_README.txt).

The verified ZIP atomically replaces any existing ZIP with the same versioned
filename. Use `--output-dir` to keep builds of the same version separately.
Assembly and smoke state stay under
`target/package-<id>`, along with the build manifest and build-environment SBOM.
The script removes the assembled application directory
after publishing the verified ZIP. Failed builds retain their work and
`build.incomplete` marker for diagnosis. The script prints the location of
`package-evidence.json`, which records the ZIP path and SHA-256. Compare the
original archive with that checksum to verify its bytes after delivery.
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
is no longer used. Installer/UAC/driver-maintenance procedures are outside current product scope. Current detection, selection and
real mounts still need evidence.

## Manual checks and recording results

Use the final verified package with disposable files/configurations and isolated
credential references. Record commands, source revision, ZIP hash, Windows/tool
versions, language, source/protection pair, reader/version, scaling/contrast,
expected/observed results, failures/skips and evidence locations. These are
procedures, not passed results. Phase acceptance supplies no unreported outcomes.

Repeat workflows in English and German with physical keyboard/NVDA, JAWS where
available, 100/150/200% scaling and high contrast. Check persistent labels,
names/roles/states/values, visible focus, German expansion, selectable errors and
focus restoration. Passwords must stay masked in ordinary speech, status and logs.
Right-click, Shift+F10, Menu key and main menus must expose equivalent actions;
tray actions need a main-window alternative. Background work must preserve focus
and leave results reviewable without repeated speech.

1. **Startup, dependencies and preferences:** test missing/invalid/saved rclone,
   multiple candidates, Browse cancellation, explicit selection, restart and
   Check again after external setup. Never switch a missing saved executable
   silently. Missing WinFsp blocks mounts only. Check second-instance activation,
   Preferences page/Tab/arrow navigation, shortcut recording, OK/Apply/Cancel,
   failed-save drafts, language/appearance restart and English catalog recovery.
2. **Configuration and recovery:** test all three sources and both protection
   modes; plaintext with unavailable vault, encrypted restart/fresh same-user
   login, missing credentials and consent cancellation. Check active-path copy/
   open-folder without editing, default-context changes, external reload,
   source UUID isolation, backup/export/restore, rotation/conversion, interrupted
   transactions and explicitly revealed recovery passwords. Preserve newer or
   unknown bytes, retained password generations and external files.
3. **Remotes, Crypt and OAuth:** exercise add/edit/review/Save, Back/Cancel,
   advanced-field visibility, native dropdowns/custom values, read-only-name
   focus, saved masks/hidden tokens, explicit removal/reversal and stale draft
   rejection. Test local/WebDAV/SFTP/FTP errors, TLS/SSH trust, selectable
   connection results and no dialog replay on reload. Check dependent rename/
   delete guards, Crypt key-loss warnings and actual test-account browser
   authorization/refresh without recording secrets. Controlled peers do not
   establish provider-page accessibility or live token renewal.
4. **Mounts and desktop lifetime:** verify actual drive/folder read/write,
   readiness, occupied letters, unavailable counters, open-writer stop refusal,
   pending-upload recovery, saved automatic-recovery preference and reviewed
   resume after restart. Preserve caches; never adopt unknown processes. Check
   tray/main-window parity, shortcut activation, quiet notifications and safe
   Exit. Use a fresh Windows login and later login/reboot to verify startup,
   exact saved authority and no same-logon replay; restarting alone is insufficient.
5. **Transfers, Bisync and schedules:** use disposable COPY/MOVE/SYNC/Bisync
   destinations, destructive previews, filters/deletion limits, changing files,
   cancellation and selectable history. Check concurrent-mount consent and
   unknown progress. For exact saved-profile automatic consent, observe COPY
   overwrites, MOVE removals and SYNC deletions without another review; without
   consent require review. Modal dialogs defer dispatch. Missing/changed
   profile/source/credential pauses instead of retargeting; disabling survives
   restart. Interrupted work is not replayed automatically. Exercise interval,
   daily/DST, successful-transfer and login triggers, deduplication, quiet mode
   and history. Bisync initialization/resync needs explicit review and preserves
   baseline/state. With a real pending/failed/unknown VFS queue, block metadata
   forgetting; after fresh clear evidence and closed-writer consent, forget only
   metadata and verify cached/remote contents survive.
6. **Clean machine and portable upgrade:** test missing/externally installed
   dependencies without installer/elevation actions, fresh-user encrypted
   recovery and plaintext without vault access. Extract beside the old deployment
   and preserve bindings, profiles, migration backups, credentials and retained
   caches. Explicitly update login registration after moving. Keep old deployment
   and consistent backups until acceptance; never overwrite newer config/cloud
   state. Check the extracted application and notices and compare the ZIP hash
   with the local package evidence.
   Check the local build manifest and SBOM for the candidate.

Any security/data-loss or critical accessibility defect blocks release acceptance.
Keep actual automated results separate from package, live-account, physical
screen-reader, login and clean-machine outcomes. See [known limitations](KNOWN_LIMITATIONS.md)
for unresolved verification concerns. Record concise new results in `CHANGELOG.md`
and retain detailed machine evidence with the tested artifact under `target/`
or its build output; do not create more phase reports or archival doc snapshots.
