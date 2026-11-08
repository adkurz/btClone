# Known limitations

See [Testing](TESTING.md) for local verification procedures.

## Verification still required

- The 2026-11-08 remote-setup delivery selection found a native reauthorization
  assertion mismatch in both protection modes for an independent edit before
  Save: `test_reauthorization_preserves_original_before_save[external_write-*]`
  expects a retained `commit_intent`, but publication rejects the changed source
  before creating that journal. The live edit is preserved and the dialog
  reports `CONFIG_CONFLICT`. Both cases failed with the unchanged `RemoteSetup`
  from HEAD; no assertion was weakened for this fix. Evidence:
  `target/checks/remote-setup-delivery-focused/` and
  `target/checks/remote-setup-delivery-baseline/`, with the encrypted follow-up in
  `target/checks/remote-setup-delivery-encrypted/` and its baseline comparison in
  `target/checks/remote-setup-delivery-baseline-encrypted/`.

- The 2026-11-05 complete package smoke and independent 1,989-file inventory
  check passed for `dist/beta-smoke-2026-11-05/`; evidence is recorded in the
  changelog and the build's `package-evidence.json`. The transfer-menu
  readiness race was reproduced and fixed. The full quality gate for the same
  recorded source passed 3,774 tests with nine native symlink skips, 96.04%
  coverage and all static/security checks. See
  `target/checks/06115887874040a08f95600d14c02004/verification-summary.json`.
  These results do not certify later source changes or another artifact.
- Earlier native runs reported intermittent successful-transfer/main-window
  focus failures. All 46 selected native workflows and the subsequent full gate
  passed with strict focus assertions. Their original cause remains unproven;
  keep investigating any recurrence rather than weakening the assertions.
  The SFTP snapshot cleanup path now handles a reproduced Windows delete-pending
  directory race with bounded handle-preserving deletion retries.
- The 2026-11-07 SFTP verification intermittently hit Windows error 145 while
  removing remote-draft directories after the existing one-second retry, with
  both six and three test workers. The cause is unresolved. The serial follow-up
  passed all 33 remaining integration cases on 2026-11-08; this does not prove the
  parallel cleanup issue is fixed. No cleanup checks or tests were weakened.
  See `target/checks/86622f1fc12648ebadbaa69af124c1a8/sftp-verification-summary.json`.
- Privileged native symlink fixtures may skip in an unelevated session; report
  those cases as unrun. Nine such cases skipped in the 2026-11-05 full gate
  because native symlink creation returned Windows error 1314.
  Installer/UAC/driver-maintenance checks are outside
  product scope. Builds are unsigned; inventory hashes are not signatures.

- The 2026-11-07 junction/mount failures were traced to enforced Windows
  RedirectionGuard in the process, including outside AppContainer isolation.
  The revised safety test and all nine token-refresh mount cases passed.
  Current quick/focused checks are recorded in
  `target/checks/fc8c06d80ab04df396b6a9dbd6c13ccb/`; this does not establish
  full-suite coverage, dependency-audit or package results.

## Activity persistence

- A stalled Activity write does not delay operation results or mount observations.
  Mount transitions and other operations share one daemon writer and a queue of
  at most 200 safe events. Overflow preserves queued evidence and a session-long
  warning; unqueued mount transitions retry their latest measured state. Exit
  waits at most 200 ms for ordinary writes and may lose unwritten events. The OS
  call itself cannot be forcibly timed out safely. This correction does not
  establish the cause of the beta tester's reported freeze or rule out an
  independent GUI-thread stall.

## Configuration, credentials and state

- After a verified, durably committed configuration change or export, failed
  disposable-file cleanup is reported separately from the saved result. Review
  retained files through Configuration > Work files; existing ownership/hash/link
  checks still apply. The result warning is transient and reload shows current
  readiness; retained artifacts remain discoverable in Work files. No automatic
  rewrite or rollback is triggered by this warning.

- SSH host-key review retrieves one negotiated plain public key over a direct
  connection using Paramiko 5.1.0. RSA, Ed25519 and ECDSA keys are supported;
  external SSH, configured SOCKS/HTTP proxies and host-certificate/CA enrollment
  are not. Configured proxies are rejected before contacting any host.
  Independent fingerprint verification remains necessary. Saving explicitly
  switches the underlying SFTP remote to that pin and leaves shared known-host
  files untouched. Custom rclone algorithm restrictions may still reject the
  negotiated key; use the connection test after saving. Read-only configurations
  cannot save trust changes; active workloads must finish before publication.

- Ordinary state accepts usable local absolute directories with existing/default
  permissions, including chosen directory junctions, without requiring NTFS or
  a particular owner/ACL. SQLite validation and database/log leaf-link checks
  remain. Unsafe/corrupt state is never silently reset.
- Sensitive configuration copies, RC authentication files, preview/listing data
  and VFS caches still require ACL-capable storage and targeted private
  permissions/link checks. A data folder on exFAT/FAT can hold ordinary state,
  but operations needing these sensitive artifacts remain unavailable there.
  This capability is tested with injected volume metadata, not a physical
  exFAT/FAT device. The chosen application root is resolved before startup;
  additional reparse points inside sensitive paths remain unsupported. Windows
  can independently reject junction traversal (error 448). Five positive junction
  cases skipped under enforced RedirectionGuard in this environment.
  Existing permissions are never silently changed. Preserve bytes and backups
  before explicit recovery.
- Enforced Windows RedirectionGuard prevents access to folder mountpoints
  created by the unelevated application. Folder launches are refused before
  process creation with an explanation; new mounts can explicitly use Automatic
  or a free drive letter. Recovery retains the original folder/cache and needs
  a session that permits access. btClone never disables the protection or
  silently changes the mount target. Audit-only protection does not block it.
- Independent clients do not honor application locks. Stop other config writers
  during mutation. Existing-file writes preserve permissions/link semantics but
  are not crash-atomic; backups and durable intent support explicit recovery.
  Shared fresh UI readback is revision-bound, not a persistent cache or an
  exclusion of external edits.
- Private import and staged connection tests defer `RCLONE_CONFIG_DIR` references
  when relocation would change their meaning. Direct use remains supported.
- Credentials remain in the same user's local Windows vault. Retain password
  generations needed by backups and external copies. No password transfer,
  automatic cross-account recovery or secure erasure of Python memory/old
  plaintext copies is promised. Plaintext operation needs no unlock store.
- Config/SQLite artifacts are bounded to 16 MiB. Manager backups rotate at 100
  and closed configuration journals at 1,000 entries or 8 MiB of payloads,
  deleting the oldest eligible owned files and metadata automatically. Live and
  pending recovery paths and the selected restore source remain protected.
  Changed/locked files or unrelated storage errors still require attention;
  deletion cannot guarantee secure erasure. Identity and credential-generation
  caps still require explicit review on exhaustion. No generic recursive cleanup
  or automatic vault retirement is provided. Config-scoped remote identities are
  bounded to 4,096. Schema-1 migration needs a verified recovery copy,
  with at most five retained migration copies.
- An interrupted remote editor can leave a restricted draft under
  config-transactions/remote-drafts. It does not block reading the active
  configuration. After 100 retained entries, new drafts require cleanup review.
  Preserve any candidate still referenced by the write journal.
- Connection tests use same-mode isolated snapshots and discard their token
  updates. A successful listing proves neither mount readiness nor write
  authority. At most 100 retained crash-snapshot directories are allowed before
  explicit cleanup review is required.
- Configuration > Work files offers explicit removal of unused runtime files,
  editor drafts, test copies and transaction candidates with verified private
  receipts. Inventory/receipt storage is bounded to 1,000 entries. Legacy files
  without receipts, damaged receipts, links, unexpected children and changed
  files are preserved. A crash after rclone replaces a copy but before its final
  observation is recorded can therefore leave an unverified copy requiring
  investigation. Active owners and configuration/backup/pending references
  always block removal. No automatic cleanup or secure erasure is promised.
- Unknown wrappers/relationships, inline backends, cycles and missing targets
  conservatively block affected destructive actions and connection tests.
  Rclone owns backend option semantics and may reject stored values only when
  the backend opens. Upstream translations cover selected options. New or
  changed upstream text falls back to live English until translated.
- A missing or damaged German application catalog falls back to English with a
  diagnostic. Upstream catalogs fall back independently. The package gate
  requires the shipped catalogs.

## Mounts, Activity and transfers

- Mounting requires unelevated Windows, usable external WinFsp and compatible
  rclone. Dependency presence does not prove filesystem readiness.
- Free drive letters are a refreshed session snapshot, not reservations.
  Another process can occupy a listed letter before mount preflight.
- Close writers before safe unmount. Unknown, busy or oversized cache scans
  block stopping; there is no atomic freeze of external writers. Caches are
  preserved. VFS caching is not a complete offline synchronization engine.
- Automatic recovery is a saved per-profile choice with five attempts per run.
  It never adopts unknown processes. Manager restart preserves the preference
  but interrupted writes require reviewed resume. Previously orphaned payloads
  without recovery markers need investigation. Backend write failures can need
  user action because safe RC counters cannot classify every network/auth fault.
- Cache limits are soft; concurrent writers can exhaust free space. Unknown VFS
  queue state never establishes an empty queue or authorizes metadata forgetting.
  Metadata forgetting does not delete cached contents or remote data.
- Activity write failures have a bounded 200-event retry buffer. Unavailable
  storage cannot guarantee durability; Exit loses unpersisted events. Saturation
  reports an error and retains the latest state, not unlimited transitions.
- Failed preview/transfer history is retained beyond ordinary pruning. Pages
  are bounded to 200 rows but retained failures can grow the database. Unsafe or
  oversized raw output is not archived; discarded old messages cannot be restored.
- Transfers and independent writers can conflict with mounts. Explicit
  concurrent-operation consent cannot guarantee upload ordering or prevent
  external data changes; follow [Transfers](TRANSFERS.md).

## Scheduling and Bisync

- Schedules run only while the application/tray runs, not after Exit or while
  logged out. No Windows Task Scheduler job or service is installed. Login
  triggers require startup registration and measured boot/logon identity.
- Time triggers coalesce missed periods. Nonexistent daily times are skipped;
  repeated times use the first occurrence. Backward clock changes can delay UTC
  interval deadlines. Events have one coalescing slot and are skipped on restart.
- Exact saved-profile consent authorizes unattended COPY overwrites, MOVE source
  removal and SYNC deletions, including alongside mounts. Changed/missing
  authority pauses instead of retargeting or downgrading. Old additions-only
  consent does not authorize these effects. See [Scheduling](SCHEDULING.md).
- Bisync uses upstream algorithms/defaults and separate private per-profile
  comparison state. Resync can restore deletions and is never selected by a
  schedule. Interrupted jobs can retain locks; profile deletion preserves state.
  Standalone rclone listings are not imported. Repointing a remote requires
  underlying-data/baseline review. See [Bisync](BISYNC.md).
- Bisync has no upstream directional combined report. Sanitized dry-run output
  can be shortened without limiting execution, and skipped dry-run copies can
  appear as proposed deletions. Preview details do not remove independent-writer
  races or cover every live cloud-account workflow.

## Dependencies and portable deployment

- Dependencies are installed and maintained externally. btClone detects,
  validates, selects and rechecks them; it performs no download, installation,
  update, repair, rollback or elevation. Missing WinFsp blocks mounting only.
  Old binaries/evidence remain untouched; installation journals are ignored.
- Keep the complete PyInstaller Onedir directory and `_internal` together.
  Build into a new destination. `build.incomplete` blocks delivery. The local
  build-environment SBOM can include development-only tools.
- Upgrade into a new directory while preserving state/config/cache and retained
  credential generations. Moving a deployment requires explicit login
  re-registration. Windows can delay/disable startup. Hiding keeps supervision
  running; full Exit does not leave owned mounts running. Portable deployment
  does not transfer Windows credentials.
