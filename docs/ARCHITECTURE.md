# Architecture

Phases 1–2 implementation, 2026-10-13. The authoritative scope remains
[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

- `domain/models.py`: immutable nonsecret settings, dependency assessments,
  neutral error codes and adapter protocols. No wx, subprocess or OS imports.
- `application/services.py`: validates selections before saving and revalidates
  the exact saved executable. A missing choice never selects another executable.
- `infrastructure/dependencies.py`, `install_records.py`, `process.py`: bounded
  local PATH/Windows registration hints, held executable handle, PE x64/version
  checks, identity/hash change detection, cancellation and bounded output.
  WinFsp registry plus runtime/version checks do not load DLLs or start drivers.
- `infrastructure/frozen_runtime.py`: before workers start, replaces the frozen
  bootloader's inherited DLL directory with process-local `AddDllDirectory`
  ownership. External rclone probes use system DLL lookup; later Python native
  imports retain bundled lookup without mutating loader state around launches.
- `infrastructure/paths.py`, `settings.py`: real Windows known-folder discovery,
  current-user/SYSTEM directory ACL, local NTFS/reparse/hardlink checks, SQLite
  schema v1, application ID, integrity checking, transactional CAS revision and
  thread-owned connections. Corrupt/foreign/future databases are preserved.
- `infrastructure/instance.py`: current-user/session/state-scoped named mutex and
  ACL-protected, remote-rejecting pipe. Only a fixed bounded activation message is
  accepted. Overlapped operations are cancelled by their issuing server thread.
- `infrastructure/activity.py`, `localization.py`: rotated code-only diagnostics,
  bounded validated history, gettext from package resources, Babel formatting and
  explicit English fallback, including truncated MO tables and invalid declared
  character sets. Catalog failure is recorded as a safe reviewable Activity event.
  Never log arbitrary exceptions or process output.
- `ui`: native controls, translated literal English messages, selectable errors,
  menus and focus restoration. One worker, a bounded queue and a GUI timer deliver
  results; only the GUI thread touches widgets. Closing cancels probes and waits
  for delivery before destroying the frame.
- `main.py`: real production composition. Storage/locale preparation precedes
  widget creation; subsequent disk/subprocess work stays in the worker. keyring
  is locked and packaged for later scope but is not initialized or imported by
  Phase 1 startup/discovery.

The version-probe environment excludes all rclone overrides. **Do not reuse it
for Phase 3 default-config discovery**, which must preserve exact `RCLONE_CONFIG`
and approved location context and let rclone resolve the path. No configuration
binding, credential helper, remote CRUD, mount or transfer service is introduced.

Phase 2 adds immutable installation offers/results in `domain/installation.py`
and the application installation boundary in `application/installations.py`.
`infrastructure/dependency_installer.py` coordinates real reviewed downloads,
archive/trust validation, installation, re-probing and journal reconciliation.
Filesystem/network/native implementations remain separate focused modules.
`installation_store.py` uses its own nonsecret SQLite schema and transactions;
the preferences database is untouched by dependency installation.

`owned_files.py` holds every local ancestor, prevents directory renames using
FILE_LIST_DIRECTORY plus deny-delete sharing, holds artifacts against writing/
replacement through verification/launch, and deletes only opened fixed leaves.
It never recursively deletes or removes a committed/external installation.
WinTrust and MSI run in separate owned no-GUI children to bound revocation/UAC/
installer waits. Only the system MSI requests elevation. A detached child does
not authorize terminating MSI; durable intent/PID/creation/boot evidence stays.

`ui/installation_controller.py` uses the existing single worker and a one-item
latest-progress mailbox. Native consent and all widget updates stay on the GUI
thread. Installations never change the selected rclone automatically. See
[ADR 0002](adr/0002-dependency-installation.md) and
[Phase 2 evidence](PHASE2_VALIDATION.md).

See [ADR 0001](adr/0001-phase1-runtime.md) and [TESTING.md](TESTING.md).
