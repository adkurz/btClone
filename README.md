# Rclone Manager

A native Windows x64 application for selecting external rclone installations,
checking dependencies, reviewing Activity, and saving preferences in English
or German. Phases 1 and 2 are complete under the
[agreed acceptance scope](docs/PHASE1_2_COMPLETION.md). Accessibility was accepted
by the user; deeper disposable Windows integration testing is deferred.
Remote/configuration management and mounting arrive in later phases.

## Run from source

Requirements: Windows x64, CPython 3.14.7, and uv. Neither rclone nor WinFsp is
bundled or automatically installed. The application remains usable without them.

```powershell
uv sync --locked
uv run --locked python scripts/translations.py compile
uv run --locked python -m rclone_manager
```

The installation selector opens once per application start. Close it to use the
compact Overview, and reopen it through **Tools > Installations** when needed.
Browse for an existing rclone executable or explicitly use a verified candidate.
Check again revalidates the saved path without reopening the selector. An invalid/missing
selection is never silently replaced. WinFsp's installed runtime is checked
separately; this does not prove mounting works. When a dependency is missing,
review its installation offer (version, official source and destination) and
choose Download and install or Not now. Existing installations are never updated
or overwritten by this flow. Instructions are available through Help; browsing
and Check again remain available in the selector. Installation buttons appear
for missing dependencies, and download cancellation appears during installation.

Assisted rclone installations live separately under
`%LOCALAPPDATA%/Programs/RcloneManagerDependencies/rclone/<version>`. Explicitly
select the verified executable after installation. WinFsp uses its signed MSI,
full Windows Installer interface and normal UAC; the manager remains unelevated.
Cancel downloads in the manager and an already started MSI in its own interface.
Restart-required and uncertain outcomes remain reviewable. After finishing the
installer/restarting Windows, use Check again; no installation is repeated
automatically. Preserve the installation journal and retained staging when an
outcome cannot be established. See [dependency recovery](docs/PHASE2_VALIDATION.md).

Preferences saves System default / English / Deutsch; close and reopen to apply
the language. The application does not restart automatically. F5 or Ctrl+R checks
dependencies, Ctrl+L opens Activity, Ctrl+, opens Preferences, F1 opens Help, and
Shift+F10 / Menu exposes the same row commands as right-click. Enter reviews
details. Overview uses native status text; full installation evidence is selectable
through Installation details. Error and Activity text can be selected and copied.

Nonsecret settings and bounded Activity files live in the Windows known
LocalAppData folder under `RcloneManager`. The application refuses unsafe storage
and damaged/incompatible databases; it preserves their contents and reports
recovery guidance. The manager never opens or changes production rclone configs
or accesses keyring in Phases 1–2. A separate `dependency-installations.sqlite3`
stores nonsecret ownership, installer identity and restart evidence without
migrating settings. A second launch activates the existing window for
the same user, state directory, and interactive Windows session.

## Verify and build

```powershell
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir dist/phase2-next
# Optional source/wheel build, after compiling catalogs:
uv build --no-sources
```

The PyInstaller build uses the locked prebuilt Windows x64 bootloader and explicit
Onedir mode (no Onefile or MSVC requirement). It creates
`<output-dir>/RcloneManager/RcloneManager.exe`. The current verified build is
`dist/ui-layout-2026-10-13/RcloneManager/RcloneManager.exe`. The earlier phase
completion build is retained separately. Keep the entire directory,
including `_internal`, together. Builds refuse existing output destinations;
use a new `--output-dir` for another build. A failed build
retains `build.incomplete` and its files for inspection; it is not deliverable.
It includes the German catalog, dependency license notices, build manifest,
and a labeled build-environment SBOM; it contains neither rclone nor WinFsp.
It is an unsigned development artifact, not the accepted 1.0 release.

See [verification](docs/TESTING.md), [phase status](docs/PHASE_STATUS.md),
[limitations](docs/KNOWN_LIMITATIONS.md), [architecture](docs/ARCHITECTURE.md), and
[the implementation plan](docs/IMPLEMENTATION_PLAN.md). Git changes are left for
the user to review and commit.
