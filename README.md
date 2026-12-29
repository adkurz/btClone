# btClone

btClone is an accessible Windows desktop application for [rclone](https://rclone.org/).
You can open cloud storage and server directories as drives or folders in
File Explorer, transfer files between storage locations, and keep folders
in sync. If you already use rclone, you can open your existing configuration
file in place.

[Download btClone for Windows](https://github.com/adkurz/btClone/releases/latest)

## Features

- Set up and test connections using the providers available in your version
  of rclone, including Crypt for encrypted storage.
- Create, back up, and restore encrypted or unencrypted rclone configurations.
- [Mount remote directories](docs/MOUNTS.md) on demand or automatically at
  Windows sign-in, and monitor pending uploads.
- [Copy, move, or sync files](docs/TRANSFERS.md) between local folders and
  remotes or between two remotes.
- Synchronize changes in both directions with [Bisync](docs/BISYNC.md).
- Preview changes before a transfer and review past runs in the transfer history.
- Queue multiple transfer profiles at once, manage scheduled and temporary jobs, and repeat transfers from history. Pause or resume the queue from the main window or notification area.
- [Schedule transfers](docs/SCHEDULING.md) at regular intervals, once a day,
  at sign-in, or after another transfer succeeds.
- Use btClone in English or German and choose a light or dark theme or
  follow the Windows setting.

## Accessibility

btClone uses native Windows controls with descriptive labels and supports
screen readers and keyboard navigation.

## Remotes, mounts, and transfers

A **remote** is a named connection to a storage location. You can use the
same remote in several profiles. For example, a **mount profile** can show
your cloud storage as drive `P:` in File Explorer. You can also schedule a
**transfer profile** to copy the contents of your local Pictures folder to
that remote every evening, even when the drive is unmounted.

For a one-time copy, move, or one-way sync, press `Ctrl+Shift+T` to create
a temporary transfer. Use `Ctrl+T` to create a profile for recurring tasks
or Bisync.

> [!WARNING]
> Copy can overwrite files. Move removes files from the source. One-way
> sync can delete files at the destination, and Bisync can delete files on
> either side. Choose **Show preview** to inspect a saved transfer before
> you run it directly or add it to the queue.
> Cancelling a transfer does not undo completed changes.

## How it works

btClone uses wxPython for its interface and stores profiles and settings
in SQLite. rclone manages the connections in your configuration file and
performs the file operations. Keep btClone running for mounts and schedules.
You can hide the window in the notification area. Enabled schedules run the
saved transfer directly when due. You can preview changes manually.

For encrypted configurations, btClone saves the unlock password in Windows
Credential Manager for your Windows account on this computer. Unencrypted
configuration files and their backups can contain credentials and access
tokens. Keep them private.

## Requirements

- Windows 11 x64.
- [rclone for Windows x64](https://rclone.org/install/).
- [WinFsp](https://winfsp.dev/rel/) only if you want to mount drives or folders.

Install and update rclone and WinFsp separately.

## Installation and use

Run `btClone-<version>-setup-windows-x64.exe` to install btClone for your
Windows account. The installer includes Python and requires no administrator
rights.

1. Start **btClone**. In **Installations**, select a detected copy of rclone
   or browse to `rclone.exe`.
2. In **Configuration**, choose **Set up configuration** to open an existing
   file or create a new one.
3. Check the **Remotes** tab for your connections. Press `Ctrl+N` to
   [set up a new remote](docs/CONNECTION_ASSISTANT.md) if needed.
4. To open the remote in File Explorer, press `Ctrl+M`, select the remote
   and a free drive letter, and save the profile. On the **Mounts** tab,
   open the profile's context menu and choose **Mount**.

Press `F1` for the offline user manual.

- User manual in [English](docs/manual-en.md) and [German](docs/manual-de.md)
- Changelog in [English](docs/changelog-en.md) and [German](docs/changelog-de.md)

## Run from source

Use CPython 3.15.3 x64 and uv. From the repository root, run the following
commands in PowerShell to install the locked dependencies, compile the
translations, build the offline documentation, and start btClone.

```powershell
uv sync --locked
uv run --locked scripts/translations.py compile
uv run --locked scripts/rclone_translations.py compile
uv run --locked scripts/build_documentation.py
uv run --locked btclone
```

To edit a translation, add a language or translate rclone provider text, see
[Translating btClone](docs/translation-workflow.md).

<details>
<summary>If uv cannot find CPython 3.15.3</summary>

Use the Python install manager to extract the interpreter into a new folder.
Run these commands in place of the first command above, then continue with
the translation steps.

```powershell
py install --target "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.3" 3.15.3-64
uv sync --locked --python "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.3/python.exe"
```

</details>

## Build releases

For a quick development check, run `uv run --locked scripts/check.py --quick`.
To build the Windows installer, follow the [test prerequisites](docs/TESTING.md)
and install [Inno Setup 7](https://jrsoftware.org/isdl.php). Then run the
full checks and build the installer with smoke tests.

```powershell
uv run --locked scripts/check.py
uv run --locked scripts/package.py --smoke
```

The [build scripts](scripts/README.md) use PyInstaller and Inno Setup to
create the unsigned installer in `dist/`.

## Project structure

- [`src/btclone/`](src/btclone/) contains the application entry point and Python package.
  - `domain/` defines the data models and service interfaces.
  - `application/` coordinates configuration, mounts, transfers, and schedules.
  - `infrastructure/` integrates rclone, Windows, and SQLite.
  - `ui/` contains the native wxPython interface.
  - `resources/locale/` contains the translation catalogs.
- [`tests/`](tests/) contains automated tests.
- [`scripts/`](scripts/) contains development and packaging tools.
- [`installer/`](installer/) contains the Inno Setup script.
- [`docs/`](docs/) contains user guides, the [architecture overview](docs/ARCHITECTURE.md),
  and the [product specification](docs/IMPLEMENTATION_PLAN.md).

## Author

Copyright (c) 2026 Adrian Kurz.

## License

btClone is released under the [MIT License](LICENSE).
