# btClone

btClone is an accessible Windows desktop application for managing rclone remotes
and mounting them as drives or folders. It also supports file transfers,
bidirectional synchronization and schedules through a native interface in
English and German.

Rclone performs the storage operations; btClone manages configurations, profiles
and running jobs. Existing unencrypted or encrypted rclone configurations can be
used directly in their original location.

## Features

- Native controls with screen-reader support and keyboard navigation.
- Create, edit, test, duplicate, rename and remove rclone remote definitions.
- Choose from the providers and settings offered by the selected rclone.
- Set up Crypt remotes and browser-based authorization for OAuth providers.
- Use existing configuration files, or optionally create or import a private copy.
- Back up, export, restore and change configuration-file protection.
- Save mount profiles with drive-letter or folder targets, VFS cache settings,
  optional login automount and automatic recovery.
- Copy, move and synchronize directories with dry-run previews and run history.
- Synchronize changes in both directions with Bisync profiles and explicit
  initialization or resync.
- Schedule transfers by interval, daily time, Windows login or successful
  completion of another transfer.
- Review mount status, VFS queues, transfer progress and Activity details.
- Enable Windows login startup in Setup. Configure notification-area behavior
  and the global shortcut to show or hide the application in Preferences.
- Use the Windows light or dark app mode, or select a fixed appearance.

## Accessibility

btClone uses standard native Windows controls, labelled inputs, menus and dialogs.
Its workflows support keyboard navigation and screen readers. Errors and status
details can be selected and copied, and row actions are available through
right-click, `Shift+F10` or the Menu key.

`Ctrl+,` opens Preferences, `Ctrl+L` opens Activity and `F1` opens the user manual.
The default global shortcut, `Ctrl+Alt+Shift+C`, shows or hides btClone and can be
changed in Preferences. Interface language and appearance changes take effect
after exiting and reopening the application.

## How it works

A remote is a named connection defined in an rclone configuration. btClone asks
the selected rclone for its default configuration location, or lets you choose an
existing file. Opening a configuration preserves its contents and protection.
Private creation and import are separate optional actions.

Mount and transfer profiles are stored separately from rclone's configuration
and remain linked to their configuration and remote identities. Mounts use an
external rclone process supervised by btClone. Transfers run through rclone with
progress and results shown in the application.

For encrypted configurations, btClone stores the registered unlock password in
Windows Credential Manager for the same Windows user and computer. Unencrypted
configurations require no unlock password or credential-store access. Backend
credentials remain in rclone's configuration; unencrypted configurations and
their backups contain sensitive data.

## Installation and use

The user manual covers setup, everyday use and troubleshooting in
[English](docs/manual-en.md) and [German](docs/manual-de.md).
**Help > View user manual** and **Help > View changelog** open the offline
documents in your default browser, in the interface language with English as
the fallback.

Run `btClone-<version>-setup-windows-x64.exe` to install btClone for the
current Windows user. The default folder is `%LOCALAPPDATA%\Programs\btClone`.
The English and German setup includes a Start menu shortcut and offers an
optional desktop shortcut. The package includes the Python runtime.

1. Start **btClone** from the Start menu.
2. Open **Tools > Installations** and select a detected rclone installation or
   browse for an existing `rclone.exe`. Install and maintain rclone and WinFsp
   outside btClone; neither is included in the application. Official dependency
   instructions are available through Help.
3. Open **Tools > Configuration** to use rclone's configuration or choose an
   existing file. This dialog also opens during initial setup once rclone is ready.
4. Manage connections on **Remotes**, create profiles on **Mounts**, or open
   **Transfers** to configure a transfer and choose **Review and start**.

Copy can overwrite files, Move removes source files, one-way sync can delete
extra destination files, and Bisync can change or delete files on both sides.
A preview is not a snapshot, and cancellation does not undo completed changes.
Read the relevant guide before starting a transfer or initializing Bisync.

Mounts and schedules require btClone to remain running, including in the
notification area. Automatic scheduled execution requires explicit opt-in and
can perform the saved profile's overwrites, moves and deletions. Exiting stops
scheduling and requests safe shutdown of mounts; pending writes can block
ordinary shutdown.

Before updating or uninstalling, use **File > Exit application** and wait for
btClone to close. Install updates into the existing installation folder.
Use **Start btClone automatically when I sign in** in Setup to enable or
disable the startup shortcut. To remove btClone and its shortcuts, use
**Settings > Apps > Installed apps**. Interactive uninstall offers to permanently
delete your local btClone data. The default and silent uninstall keep the data. Confirming
removes settings, profiles, managed configurations, backups, saved unlock
credentials and owned VFS caches, including any pending writes in those caches.
External rclone configurations and cloud files are preserved.

Portable ZIP builds are temporarily disabled. For an existing portable copy,
keep `btClone.exe` and `_internal` together.

## Requirements

- Windows 11 x64, running as a regular user without administrator elevation.
- A separately installed compatible Windows x64 rclone executable for remote
  management, mounts and transfers.
- A separately installed WinFsp runtime for mounting. Configuration management
  and non-mount transfers do not require WinFsp.
- For source development: CPython 3.15.2 x64 and uv. The locked environment
  includes wxPython 4.3.2 and the dependencies in [pyproject.toml](pyproject.toml).

## Run from source

Run these commands from the repository root on Windows:

```powershell
uv sync --locked
uv run --locked scripts/translations.py compile
uv run --locked scripts/rclone_translations.py compile
uv run --locked scripts/build_documentation.py
uv run --locked btclone
```

Rerun `scripts/build_documentation.py` after editing the Markdown files to
refresh the offline HTML in `target/documentation`.

If CPython 3.15.2 is unavailable through uv, the Python install manager can extract
it into a separate development directory. Run the extraction once into a new
folder, then synchronize the environment with that interpreter:

```powershell
py install --target "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.2" 3.15.2-64
$env:UV_PYTHON = "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.2/python.exe"
uv sync --locked
Remove-Item Env:UV_PYTHON
```

Then use the commands above to compile the catalogs, generate the offline
documentation and launch the application.
The product and Windows executable use **btClone**; the Python package, module
and GUI command use `btclone`.

## Verification and build

For focused development feedback:

```powershell
uv run --locked scripts/check.py --quick
```

This runs Ruff, strict mypy, catalog checks and compilation, fast tests and
Bandit. Add `--tests <file-or-node-id> ...` for affected integration or native
workflows. Quick checks omit coverage, the dependency audit and packaging.
See [Testing](docs/TESTING.md) for prerequisites, test selection and evidence.

Install [Inno Setup 7](https://jrsoftware.org/isdl.php) as a build tool, then run
the full checks and build the installer with smoke verification.

```powershell
uv run --locked scripts/check.py
uv run --locked scripts/package.py --smoke
```

Packaging uses PyInstaller in onedir mode and writes
`dist/btClone-<version>-setup-windows-x64.exe` by default. Use `--inno-compiler`
with an absolute path if `ISCC.exe` is outside the standard folders and `PATH`.
A successful build replaces an existing installer with the same filename.
Use `--output-dir` to keep builds separately.
Build evidence remains under `target/package-<id>/`.
The package is unsigned and excludes rclone and WinFsp.

## Documentation

| Guide | Contents |
| --- | --- |
| [Connection assistant](docs/CONNECTION_ASSISTANT.md) | Provider settings, remote editing and authorization |
| [Mounts](docs/MOUNTS.md) | Mount profiles, VFS settings, safe stopping and recovery |
| [Transfers](docs/TRANSFERS.md) | Previews, filters, backups, deletion limits and history |
| [Bisync](docs/BISYNC.md) | Initialization, two-way synchronization, conflicts and recovery |
| [Scheduling](docs/SCHEDULING.md) | Triggers, automatic execution and portable upgrades |
| [Configuration and recovery](docs/adr/0003-configurations-and-recovery.md) | Configuration sources, protection, backups and recovery design |
| [Known limitations](docs/KNOWN_LIMITATIONS.md) | Current restrictions and verification gaps |
| Changelog ([English](docs/changelog-en.md), [German](docs/changelog-de.md)) | Release notes |

## Project structure

- `src/btclone/`: Application entry point and Python package.
- `src/btclone/domain/`: Models and service protocols.
- `src/btclone/application/`: Application services and operation coordination.
- `src/btclone/infrastructure/`: rclone, Windows, persistence and credential adapters.
- `src/btclone/ui/`: Native wxPython interface.
- `src/btclone/resources/locale/`: Application and provider translation catalogs.
- `tests/`: Automated tests and isolated integration workflows.
- `scripts/`: Local verification, translation and packaging tools.
- `typings/`: Local Windows API type stubs.
- `docs/`: Usage guides, architecture decisions and the product specification.

See [Architecture](docs/ARCHITECTURE.md) and the
[product specification](docs/IMPLEMENTATION_PLAN.md) for the development design.
