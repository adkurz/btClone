# Architecture

Phase 10 was accepted by the user on 2026-11-04. Current work is bug fixing
and preparation for the first beta test. The authoritative product scope remains
[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md); dated verification and the
current acceptance decision are recorded in [PHASE_STATUS.md](PHASE_STATUS.md).

`main.py` composes configuration, mount, transfer and scheduling services with
Windows adapters and the native UI. Domain models, application services,
persistence/process adapters and UI stay separate. A serial application worker
owns queued operations and supervision; bounded process/pipe workers never
touch widgets. Native updates are delivered on the GUI thread.

Mount profiles and launch intent use an independent private database and stable
configuration/remote UUID references. Recovery preserves retained VFS writes.
See [ADR 0006](adr/0006-real-mounts.md) and
[ADR 0007](adr/0007-mount-resilience.md) for readiness, ownership and recovery.
[ADR 0008](adr/0008-desktop-integration.md) covers tray/login lifetime;
[ADR 0009](adr/0009-transfers.md), [ADR 0010](adr/0010-scheduling-maintenance.md)
and [ADR 0011](adr/0011-bisync.md) cover transfers, schedules/VFS diagnostics and
Bisync. The sections below describe the shared runtime and configuration/remote
boundaries; phase numbers identify the decisions that introduced them.

The production package is `btclone`; user-facing identity and Windows executable
metadata use btClone. Application storage, credential references and internal
mutex/activation identities use btClone. Storage still requires native owner,
ACL and link validation. See [identity verification](RENAME_VALIDATION.md).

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
  settings schema v6 with protected migrations, application ID, integrity
  checking, transactional CAS revision and thread-owned connections. Corrupt/foreign/future databases are preserved.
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
  remains lazy and is imported only for explicit encrypted credential operations.
  Hidden no-GUI verification and password-helper modes dispatch before wx setup.

The version-probe environment excludes all rclone overrides. **Do not reuse it
for default-config discovery**, which preserves exact `RCLONE_CONFIG` and approved
location context and lets the selected rclone resolve the path.

## External dependency boundaries

`application/services.py` and `infrastructure/dependencies.py` detect and validate
existing dependencies. `ui/dependencies_dialog.py`, `dependency_text.py` and the
main controller provide selection, browsing, rechecking and selectable details.
Missing WinFsp blocks mounts; it does not block configuration or non-mount
transfers. The application stays unelevated and does not download, install,
update, repair or roll back dependencies.

`domain/installation.py` retains legacy metadata for existing-path discovery.
`installation_store.py` opens an existing journal read-only for discovery hints.
It has no writable mode, run-management API or production installer-run model.
Only test helpers create historical journal fixtures directly through SQLite.
Fresh startup creates no journal, resumes no installer work and preserves old
binaries, staging and evidence. The application package contains no dependency
downloader, source manifest, ZIP extractor or MSI trust helper. The reviewed
rclone ZIP validator in `tests/rclone_archive.py` serves only disposable
retained-write upgrade tests and is absent from the wheel and portable runtime.
See
[ADR 0002](adr/0002-dependency-installation.md); the dated
[Phase 2 evidence](PHASE2_VALIDATION.md) describes the earlier scope.

`owned_files.py` holds local ancestors and fixed leaves, prevents directory
renames through held Windows handles and rejects unsafe link/identity changes.
Its shared file-safety operations remain in use; they are not an installer path.

See [ADR 0001](adr/0001-phase1-runtime.md) and [TESTING.md](TESTING.md).

## Phase 3 configuration boundaries

- `domain/configuration.py` holds typed nonsecret identities, source/protection/
  readiness, observations, generation references and immutable launch contexts.
- `application/configurations.py` discovers, inspects, accepts and reloads the
  exact source. `config_transactions.py` coordinates public mutations, backup,
  export, restore and recovery; `config_commit.py` owns prepare/validate/commit.
  `config_serialization.py` holds the identity lease for complete operations.
- `config_repository.py` owns call-local SQLite connections and schema v2 (an additive v1 migration) for
  active/inactive identities, generation references, backups and recovery intent.
  Preferences and dependency journals keep their independent schemas. No backend
  options or password values are persisted in manager metadata.
- `config_locator.py` invokes the selected real binary. `config_environment.py`
  freezes approved location inputs and excludes inherited secret/RC/backend
  overrides. `config_runtime.py` revalidates the executable at every launch.
- `config_files.py` separates external permission inspection from restrictive
  new-artifact creation, held target/ancestor ownership and compare-before-write.
  `config_lock.py` provides a same-user UUID mutex. Existing writes are recoverable
  held-handle writes, not a claim of atomicity against independent readers.
- `credentials.py` implements the explicit Windows backend; `password_helper.py`
  checks registered references using read-only SQLite and outputs only to a pipe.
  `config_rc.py` uses authenticated loopback HTTP and scoped nonsecret helper args.
  `process_tree.py` assigns only owned suspended children to a kill-on-close Job
  before resuming, so descendants cannot escape a finished controller.
- `ui/config_controller.py`, `config_operations.py` and `config_backup_actions.py`
  orchestrate native consent and enqueue work on the established single worker.
  `config_dialog.py` contains native labelled controls and masked password input.
  Closing/reopening the configuration view does not create another worker.

See [ADR 0003](adr/0003-configurations-and-recovery.md) for ownership, bounds,
external writer limitations and recovery invariants. Remote forms extend these
owners below; mounts, transfers and schedules use the same binding and workload
coordination boundaries described in their ADRs.

## Phase 4 remote boundaries

`domain/remotes.py` models typed provider/options and immutable config-scoped,
revision-bound remote identities. `provider_metadata.py` validates actual RC
metadata. `application/remotes.py` and `remote_basics.py` implement continuation
and verified candidate CRUD. `remote_safety.py` validates backend trust,
command-execution boundaries and provider questions; dependency decisions use
the Phase 5 graph below.
`remote_testing.py` performs bounded real snapshot listings with sanitized outcomes.
`remote_repository.py` shares the config database's connection owner and commits
identities together with the config binding/journal. No option values enter it.
Native Remotes, forms and thin workflows use the existing single worker/result
queue; they never run filesystem, network, vault or process work on the GUI thread.
See [ADR 0004](adr/0004-dynamic-remotes.md).

## Phase 5 advanced remote boundaries

`domain/remote_graph.py` owns exact single-target dependencies, bounded traversal,
cycle/uncertainty rejection and reference rewriting. `remote_crypt.py` validates
targets, supported encryption choices and confirmation. `remote_editing.py`
builds redacted models, including inline-backend credential rejection, and
`remote_setup_state.py` holds only the in-memory continuation. The existing
service, journal, database connection owner and Windows lease are retained.
`remote_continuation.py` executes one bounded provider step using that same
owner. Passwords from rclone's all-options continuation use its authenticated
`core/obscure` API before direct result storage; obfuscation is not encryption.

`remote_oauth.py` adapts rclone continuations to `oauth_jobs.py`, which observes
one owned async controller/job and discards child diagnostics. Rclone implements
callback state checking and token exchange. A bounded URL mailbox and scoped
cancellation event cross the worker boundary. `ui/remote_advanced.py`,
`crypt_target.py` and the shared `remote_setup.py` assistant implement native
review, selection and authorization progress on the GUI thread. The assistant
owns browser reopening, cancellation and the transition to explicit Save. The
browser is launched outside the owned child Job.
No new worker pool, secret database, token log or provider OAuth framework exists.
See [ADR 0005](adr/0005-crypt-oauth-and-dependencies.md).
