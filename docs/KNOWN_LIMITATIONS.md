# Known limitations

All ten implementation phases are accepted as of 2026-11-04. Current work is
bug fixes and beta preparation. Acceptance does not certify the current tree
or a new package; use [project status](PHASE_STATUS.md) and [Testing](TESTING.md).

## Verification still required

- The 2026-11-05 complete package smoke and independent 1,989-file inventory
  check passed for `dist/beta-smoke-2026-11-05/`; evidence is recorded in the
  changelog and the candidate's `package-evidence.json`. The transfer-menu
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
- Physical packaged keyboard/NVDA, JAWS where available, German text expansion,
  100/150/200% scaling, high contrast, fresh Windows login, live-provider OAuth
  and clean-machine/recovery checks need artifact-specific results. Automated
  native tests and controlled protocol/browser peers do not establish these.
  User-confirmed phase acceptance supplies no unreported scenario details.
- Privileged native symlink fixtures may skip in an unelevated session; report
  those cases as unrun. Nine such cases skipped in the 2026-11-05 full gate
  because native symlink creation returned Windows error 1314.
  Installer/UAC/driver-maintenance checks are outside
  product scope. Builds are unsigned; inventory hashes are not signatures.

## Configuration, credentials and state

- State requires local NTFS, no reparse ancestors and restricted current-user/
  SYSTEM permissions. Unsafe/corrupt state blocks startup and is never silently
  reset. Preserve bytes and backups before explicit recovery.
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
- Config/SQLite artifacts are bounded to 16 MiB. Identity/backup, credential
  generation and transaction-history caps require explicit review on exhaustion;
  no generic automatic cleanup is provided. Config-scoped remote identities are
  bounded to 4,096. Schema-1 migration needs a verified private recovery copy,
  with at most five retained migration copies.
- Connection tests use same-mode isolated snapshots and discard their token
  updates. A successful listing proves neither mount readiness nor write
  authority. At most 100 retained crash-snapshot directories are allowed before
  explicit cleanup review is required.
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
  races or establish complete cloud-account acceptance.

## Dependencies and portable deployment

- Dependencies are installed and maintained externally. btClone detects,
  validates, selects and rechecks them; it performs no download, installation,
  update, repair, rollback or elevation. Missing WinFsp blocks mounting only.
  Old binaries/evidence remain untouched; installation journals are ignored.
- Keep the complete PyInstaller Onedir directory and `_internal` together.
  Build into a new destination; `build.incomplete` blocks delivery. The SBOM
  describes the build environment and can include development-only tools.
- Upgrade into a new directory while preserving state/config/cache and retained
  credential generations. Moving a deployment requires explicit login
  re-registration. Windows can delay/disable startup. Hiding keeps supervision
  running; full Exit does not leave owned mounts running. Portable deployment
  does not transfer Windows credentials.
