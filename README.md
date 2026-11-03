# btClone

The [2026-10-15 phase audit](docs/PHASE_AUDIT_2026-10-15.md) identified a trust
defect, inconsistent enforcement of the former Crypt policy and a defect in
configuration metadata display. The wrapper-test trust bypass
(A1) is corrected; [focused, full-gate and package verification](docs/WRAPPER_TRUST_VALIDATION.md)
passed. Phase 4 retains its agreed acceptance scope. Following the user's
clarification, rclone owns backend option semantics; Crypt risk settings require
warning/consent rather than a blanket ban. See [current verification](docs/RCLONE_OPTION_AUTHORITY_VALIDATION.md).
Phase 5 is complete under the agreed development acceptance scope recorded in
[the current phase status](docs/PHASE_STATUS.md). Unrecorded release checks remain separate.
Provider-name display (A3) is corrected; see
[focused verification](docs/BACKEND_METADATA_VALIDATION.md).

A native Windows x64 application for using existing rclone configurations,
optional configuration protection, verified backup/recovery, external dependency
management, dynamic remote configuration, real connection tests, Activity and
preferences in English or German. Phase 3 live/NVDA acceptance was confirmed by
the user on 2026-10-13. Phase 4 validation is recorded in
[its evidence](docs/PHASE4_VALIDATION.md).
Phases 1 and 2 are complete under the
[agreed acceptance scope](docs/PHASE1_2_COMPLETION.md). Accessibility was accepted
by the user; deeper disposable Windows integration testing is deferred.
Phase 4 NVDA was accepted by the user on 2026-10-14. Phase 5 implements Crypt,
browser authorization and guarded dependency changes; later user acceptance is
recorded in the current phase status. See [Phase 5 results](docs/PHASE5_VALIDATION.md).
Phase 6 adds real mount profiles and independent fixed/network drive and fixed-folder
mounts with WinFsp, VFS settings and guarded stop/Exit. See [mount usage](docs/MOUNTS.md)
and [Phase 6 verification](docs/PHASE6_VALIDATION.md). The user confirmed Phase 6
acceptance on 2026-10-18. Phase 7 adds bounded mount recovery, durable retry
budgets, explicit recovery controls and coordinated protection/password changes;
see [current verification and pending manual checks](docs/PHASE7_VALIDATION.md).
Phase 8 adds explicit login startup, selected-profile automount, native tray
restoration, safe Exit, rotated Activity and portable candidate packaging. See
[usage and recovery](docs/PORTABLE_README.txt),
[verification and open release gates](docs/PHASE8_VALIDATION.md).
The user accepted Phase 8 on 2026-10-21. The first release is version 1.0 only
after completion and release acceptance of Phase 10, including all ten phases;
earlier packages are development artifacts. Recorded release checks remain
open separately. Phase 9 adds real reviewed directory copy/move/one-way sync,
measured progress, cancellation and durable history. See [transfer usage](docs/TRANSFERS.md)
and [Phase 9 verification](docs/PHASE9_VALIDATION.md). The user confirmed preceding
acceptance on 2026-10-27. Phase 10 adds persistent in-process schedules, optional
automatic copy/move/sync execution with explicit saved consent, VFS diagnostics and portable upgrade preservation. Dependency setup is limited to
detection and selection of existing rclone executables. See [scheduling and portable upgrades](docs/SCHEDULING.md)
and [current candidate verification](docs/PHASE10_VALIDATION.md). **1.0.0rc1** is a
candidate; final packaged release acceptance remains a separate requirement.

The user-authorized 2026-11-01 extension adds **Bisync** to transfer profiles and
schedules, preserving rclone behavior defaults with a separate one-time
initialize/resync action. See the [Bisync safety and usage guide](docs/BISYNC.md)
and [focused verification](docs/TESTING.md#bisync).

The product is **btClone**. Its Python distribution, module, source directory,
gettext domain and GUI command use `btclone`; standalone delivery uses `btClone.exe`.
Application directories, credentials and Windows process identities use btClone.
See [product identity verification](docs/RENAME_VALIDATION.md).

## Run from source

Requirements: Windows x64, CPython 3.15.2, wxPython 4.3.2 (installed by uv), and uv.
The default development environment includes mypy for strict type checking of
`domain`, `application` and `infrastructure`, targeting Python 3.15 on Windows
with the local `typings` stubs. Run `uv run --locked mypy`; no JavaScript or
Node.js runtime is needed. See [type-checking verification](docs/TESTING.md#mypy-migration--2026-11-03).
Neither rclone nor WinFsp is bundled or installed by btClone. The application
remains usable without them.

If CPython 3.15.2 is not yet installed, the official Python install manager can
extract an independent development runtime without replacing another Python:

```powershell
py install --target "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.2" 3.15.2-64
$env:UV_PYTHON = "$env:LOCALAPPDATA/btCloneDevelopment/Python-3.15.2/python.exe"
uv sync --locked
Remove-Item Env:UV_PYTHON
```

Run the extraction once into a new directory. This also works while uv's Python
download catalog does not yet list this patch release. After synchronization,
the project environment satisfies `.python-version` without the override.

```powershell
uv sync --locked
uv run --locked python scripts/translations.py compile
uv run --locked python -m btclone
```

The installation selector opens at startup only when no rclone choice is saved
or its revalidation fails. A valid saved choice is checked in the background
without opening a dialog. Reopen selection through **Tools > Installations**.
Browse for an existing rclone executable or explicitly use a verified candidate.
Check again revalidates the saved path without reopening the selector. An invalid/missing
selection is never silently replaced. WinFsp's installed runtime is checked
separately; this does not prove mounting works. If a dependency is missing, install it outside btClone and use **Check again**.
The selector provides **Use selected rclone**, **Browse**, **Check again** and
**Details**. Browse opens a native file picker for an existing rclone executable;
its path, x64 architecture, version and identity are checked before selection.
Official instructions remain in Help. Missing WinFsp blocks mounting only;
configuration management and non-mount transfers remain available with rclone.
No dependency download, installer, update, repair or rollback action is provided.
Previously app-assisted binaries and installation evidence are preserved; existing
records remain discovery hints only, with no resumed installation or cleanup.

Tools > Preferences (Ctrl+,) opens a separate native dialog for interface language,
Windows login startup and closing to the notification area on General. The
Keyboard shortcuts tab contains the global window shortcut. The Design tab offers
System setting (default), Light and Dark, using wxPython's native appearance
support just like btText. Save with OK/Apply, then exit and reopen btClone to apply
the appearance; hiding to the notification area does not restart it. System mode
uses the Windows app appearance at startup. Existing settings are preserved with
a protected database backup during the upgrade.
Ctrl+Alt+Shift+C shows or hides btClone, including while another
application has focus. Type a different combination or choose Record shortcut;
Use default shortcut restores the proposed default. OK/Apply activates a valid,
available combination immediately; Cancel discards the draft. A reserved or
occupied shortcut leaves the previous binding unchanged. If registration fails
at startup, Preferences and Activity report it; Apply retries the saved binding.
Hiding requires the notification icon and keeps mounts running. Open modal
dialogs prevent hiding; minimized windows are restored. The selected page and
last available input regain focus. OK saves and closes;
Apply saves without closing; Cancel discards changes since the last save.
Use Exit application and reopen to apply the language and appearance. The application does not restart automatically. F5 or Ctrl+R checks
dependencies, Ctrl+L opens Activity, Ctrl+, opens Preferences, F1 opens Help, and
Shift+F10 / Menu exposes the same row commands as right-click. Enter reviews
details. Overview uses native status text; full installation evidence is selectable
through Installation details. Error and Activity text can be selected and copied.

Nonsecret settings and bounded Activity files live in the Windows known
LocalAppData folder under `btClone`. The application refuses unsafe storage
and damaged/incompatible databases; it preserves their contents and reports
recovery guidance. An existing legacy `dependency-installations.sqlite3` is opened read-only for
rclone discovery hints. Fresh startup creates no such journal; historical
installer runs and staging remain untouched. A second launch activates the existing window for
the same user, state directory, and interactive Windows session.

## Configuration workflows

Open **Tools > Configuration**. Use rclone configuration asks the selected binary
for its default location; Choose existing file opens a native picker. Review the
full path, approved location inputs, permissions and actual protection before
consenting. Existing files are used in place and remain byte-unchanged on opening.
An encrypted file keeps its existing password; register it only when accepting
encrypted use. Plaintext use requires no keyring or password helper. WinFsp is
not required for configuration management.

Create and Import private copy are separate optional actions. New private files
use the Windows known RoamingAppData folder under `btClone`.
Imports preserve protection by default and leave the source unchanged. Imports
with `RCLONE_CONFIG_DIR` references are deferred to avoid changing their meaning.
Manager metadata and mode-preserving backups use the private LocalAppData state
directory and separate `configurations.sqlite3`; passwords never enter SQLite.

Reload (F5/Ctrl+R inside the dialog) checks the source again. Changed defaults,
location inputs, missing files and changed protection require explicit review;
the app never silently follows another configuration. The list shows only remote
names and backend types. Backend secrets and unknown fields stay in rclone's file.

The Actions menu provides real rclone Save, backup/export, verified restore,
encryption enable/removal, encrypted password rotation, and recovery. Stop all
independent rclone/config editors before a mutation and confirm the shared-writer
warning. Automatic backups preserve source protection and needed password
generations. Plaintext copies contain sensitive backend credentials; encrypting
the live file does not erase them. Export destinations must be new files.

Missing credentials require explicit registration of the existing password.
Missing files are never recreated by opening/reloading. Restore a verified backup
explicitly. Uncertain writes retain the journal/candidates and offer reconciliation;
conflicting or damaged bytes are preserved before an explicitly approved restore.
Review backups before deleting them and retain their passwords for recovery.
Retire only unused manager password generations after reviewing external copies.
Recovery password display has a separate warning and explicit action.

See [configuration/recovery design](docs/adr/0003-configurations-and-recovery.md)
and [keyboard and screen-reader procedure](docs/PHASE3_ACCESSIBILITY.md).

## Remote workflows

Select a ready configuration, then open **Remotes**. Provider types and fields
come from the selected rclone. Ctrl+N creates and Ctrl+E edits the selected remote.
The assistant guides you through Name, Connection settings and Review and save.
Edit fields directly; only changed values are submitted. Advanced settings are
collapsed initially, and compact field Details offer original help and deliberate
saved-value removal. Back retains your input; Cancel never submits the form.
Existing passwords populate their native protected fields masked with asterisks.
Unchanged values are preserved; actual edits replace them. Clearing a loaded
optional password removes it, while required fields remain validated. Tokens,
private-key bodies and unsupported passwords remain blank and protected; leaving
those fields unchanged preserves them. Saved server addresses, usernames and other ordinary
settings populate their native fields. Rclone's `Sensitive` metadata requests
redacted diagnostic output; it does not turn account identifiers into passwords.
Existing URLs with userinfo, queries or fragments remain hidden because they may
contain credentials; leaving them blank preserves them exactly. Ordinary endpoint
URLs are shown without modification. Diagnostics and review redact all values.
Common field labels and application guidance
are translated; original provider help and unknown labels are identified as English.
Step-by-step setup is available for creation and expires after ten minutes.
Cancelling an unfinished setup preserves the live original.
See [assistant verification](docs/CONNECTION_ASSISTANT.md) and the refreshed
[keyboard/screen-reader procedure](docs/PHASE4_ACCESSIBILITY.md).

The Remote menu and native context menu provide real connection tests, duplicate, rename,
definition deletion, reload and selectable redacted Details. Tests perform a
nonrecursive read-only listing; empty remotes succeed. Review authentication,
server trust, path, unsupported-listing and network results separately. Results
are bound to the file revision and become stale after an edit. The original
configuration remains unchanged during a test. Config-directory macro references
are deferred during snapshot tests to avoid silently changing their meaning.

Use HTTPS for nonlocal WebDAV and trusted known-host files/pinned keys for SFTP.
FTP transport is explicitly acknowledged; TLS/SSH checks are never disabled
automatically. Absolute key files and approved working-directory relative paths
remain supported. Do not use external password/SSH/server commands in this phase.

Every mutation uses a same-mode backup and private candidate, preserves unrelated
fields and commits only after validation. Confirm the quiet window for independent
editors/token writers. Observable conflicts block writes; uncertain outcomes retain
the journal for configuration reconciliation. Duplicate gets a new UUID; manager
rename retains its UUID. Wrapper/unknown dependencies conservatively block unsafe
rename/delete. Deletion removes a definition, never cloud files. Use **Dependent
remotes** to review the verified graph. Supported crypt/alias/chunker renames
show affected definitions and propagate references within one transaction.

To add Crypt, select the `crypt` provider and choose an existing underlying remote
and a dedicated empty directory. Enter a new password and optional separate salt,
then review filename/directory options and the key-loss warning. Cloud encryption
does not require configuration-file encryption. Existing plain files are not
converted. Editing preserves blank existing secrets; key/path/filename changes
require confirmation. A duplicate shares the same target and keys.

OAuth providers use the normal setup continuation. Select browser authorization
and confirm opening the provider page. A native status dialog stays available
with Open in browser and Cancel. Cancellation waits for the owned worker to stop;
tokens are committed only after successful validation and conflict checks.
**Authorize remote again** starts the same workflow for an existing OAuth remote.
Unknown APIs/providers fail with recovery guidance. Never put tokens in diagnostics.

Right-click, Shift+F10 and Menu share the actions; empty-space actions do not use
old selections. Enter opens Details; Delete requires confirmation. F5/Ctrl+R
reload the current view. The Connections tab retains Add connection and Details
buttons; reload is available through both menus and the keyboard shortcuts.
See [design](docs/adr/0004-dynamic-remotes.md) and
[Phase 5 design](docs/adr/0005-crypt-oauth-and-dependencies.md), plus
[new manual accessibility checks](docs/PHASE5_ACCESSIBILITY.md).

## Verify and build

For focused development feedback, use `uv run --locked python scripts/check.py --quick`.
Add `--tests <file-or-node-id> ...` for affected integration/native tests.
See [test selection](docs/TESTING.md#development-feedback) for scope and examples;
the full gate below remains the final quality check.

```powershell
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir dist/phase5-next
# Optional source/wheel build, after compiling catalogs:
uv build --no-sources
```

The PyInstaller build uses the locked prebuilt Windows x64 bootloader and explicit
Onedir mode (no Onefile or MSVC requirement). It creates
`<output-dir>/btClone/btClone.exe`. The current verified build is
`dist/backend-metadata-2026-10-15/btClone/btClone.exe`; see
[the backend metadata verification](docs/BACKEND_METADATA_VALIDATION.md). Keep the entire directory,
including `_internal`, together. Builds refuse existing output destinations;
use a new `--output-dir` for another build. A failed build
retains `build.incomplete` and its files for inspection; it is not deliverable.
It includes the German catalog, dependency license notices, build manifest,
and a labeled build-environment SBOM; it contains neither rclone nor WinFsp.
New builds additionally include the validated [rclone compatibility policy](compatibility/README.md)
and its build-manifest hash. The policy distinguishes historical 1.75.1 dependency
checks from the proven 1.75.2 configuration, Crypt, graph and controlled OAuth
baseline; it does not impose a runtime
version cutoff or replace the actual executable/operation checks. Older packages
remain historical snapshots without this new policy resource.
It is an unsigned development artifact, not the accepted 1.0 release.

See [verification](docs/TESTING.md), [phase status](docs/PHASE_STATUS.md),
[limitations](docs/KNOWN_LIMITATIONS.md), [architecture](docs/ARCHITECTURE.md), and
[the implementation plan](docs/IMPLEMENTATION_PLAN.md). Git changes are left for
the user to review and commit.
