# Known limitations

See [Testing](TESTING.md) for local verification procedures and where to find
artifact-specific evidence.

## Verification limitations

- Native workflow tests still use the interactive Windows desktop. Verify
  actual keyboard focus and foreground activation in the
  [manual focus checks](TESTING.md#manual-focus-verification).
- Verified disposable files are unlinked through their held handle so a slow
  delete-sharing reader cannot keep the parent directory nonempty. Filesystems
  without POSIX disposition use the legacy bounded retry and may still require
  explicit cleanup after a reader remains open. Unknown children, sharing
  violations and identity/hash/link mismatches continue to block removal.
- Privileged native symlink fixtures may skip in an unelevated session; report
  those cases as unrun (for example, Windows error 1314).

## Activity persistence

- A stalled Activity write does not delay operation results or mount observations.
  Mount transitions and other operations share one daemon writer and a queue of
  at most 200 safe events. Overflow preserves queued evidence and a session-long
  warning; unqueued mount transitions retry their latest measured state. Exit
  waits at most 200 ms for ordinary writes and may lose unwritten events. The OS
  call itself cannot be forcibly timed out safely. The cause of the reported
  GUI freeze remains unproven.

## Configuration, credentials and state

- After a verified, durably committed configuration change or export, failed
  disposable-file cleanup is reported separately from the saved result. Review
  retained files through Configuration > Work files; existing ownership/hash/link
  checks still apply. The result warning is transient and reload shows current
  readiness; retained artifacts remain discoverable in Work files. No automatic
  rewrite or rollback is triggered by this warning.

- SSH host-key review retrieves one negotiated plain public key over a direct
  connection using AsyncSSH. RSA, Ed25519 and ECDSA keys are supported;
  external SSH, configured SOCKS/HTTP proxies and host-certificate/CA enrollment
  are not. Configured proxies are rejected before contacting any host.
  Independent fingerprint verification remains necessary. Saving explicitly
  switches the underlying SFTP remote to that pin and leaves shared known-host
  files untouched. Custom rclone algorithm restrictions may still reject the
  negotiated key; use the connection test after saving. Read-only configurations
  cannot save trust changes.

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
  can independently reject junction traversal (error 448); affected positive
  junction tests skip when traversal is denied.
  btClone leaves existing storage-directory permissions as configured. Preserve
  bytes and backups before explicit recovery.
- When rclone saves an external configuration on Windows, it replaces the file
  with one created in the same directory. The replacement can inherit broader
  access permissions from that directory than the original file had. This can
  expose credentials in an unencrypted configuration. The same save mechanism
  applies to remote edits, token refreshes, **Rewrite configuration file...** and
  changes to the active configuration's encryption or password.
  [rclone configuration file handling](https://rclone.org/docs/#config-string)
- Independent clients do not honor application locks. Stop other config writers
  during mutation. Explicit in-place replacements by btClone preserve existing
  ACLs and symbolic links. An interruption can leave a partial write, so
  a verified backup supports explicit recovery. An interrupted password change
  can require re-entering the current password.
  Shared fresh UI readback is revision-bound, not a persistent cache or an
  exclusion of external edits.
- Private import defers `RCLONE_CONFIG_DIR` references when relocation would
  change their meaning. Connection tests use the selected file in place.
- Credentials remain in the same user's local Windows vault. Retain password
  generations needed by backups and external copies. No password transfer,
  automatic cross-account recovery or secure erasure of Python memory/old
  plaintext copies is promised. Plaintext operation needs no unlock store.
- Configuration files and `configurations.sqlite3` are each bounded to 256 MiB;
  this is not a general limit on other application databases. Manager backups
  rotate at 100, deleting the oldest eligible owned files and metadata.
  Bound configuration paths and the selected restore source remain protected.
  Changed/locked files or unrelated storage errors still require attention;
  deletion cannot guarantee secure erasure. Identity and credential-generation
  caps still require explicit review on exhaustion. No generic recursive cleanup
  or automatic vault retirement is provided. Config-scoped remote identities are
  bounded to 4,096. Schema-1 migration needs a verified recovery copy,
  with at most five retained migration copies.
- Interrupted provider setup can leave a remote in the selected file. Reload
  Remotes to inspect it or remove its definition. Legacy drafts remain visible
  in Work files.
- Routine configuration writes use rclone's own file handling. Independent
  writers share that file. The setup and connection-test paths can write settings
  and tokens during an operation. A connection test reports directory-listing
  access. The dialog displays the original error text available from rclone,
  including unknown causes. The text is session-only. **Copy details** uses the
  fixed diagnostic fields. If rclone omits the cause or exceeds its output
  budget, only the available evidence can be displayed.
- Configuration > Work files offers confirmed batch removal of unused runtime
  files, editor drafts, test copies and transaction candidates. Recognized private
  entries with missing or stale receipts require explicit confirmation. Selection
  applies to the current page. A filtered page can be empty while more entries
  remain. Refresh restarts the scan and picks up changes made while browsing.
  Each entry is rechecked and reported separately. Retained artifacts use local
  disk space. Unrecognized layouts, damaged receipts, links and unexpected
  children are preserved. Active owners and configuration and backup references
  always block removal. No automatic sweep of retained work files or secure
  erasure is promised.
- Unknown wrappers/relationships, inline backends, cycles and missing targets
  conservatively block affected destructive actions and connection tests.
  Rclone owns backend option semantics and may reject stored values only when
  the backend opens. The German upstream catalog covers every basic and advanced
  option label and help text exposed by rclone 1.76.0's `config providers`,
  including provider variants. Descriptive choice/example texts also have German
  translations, including authentication, public access, storage classes,
  retention, chunking and cache behavior. Product names, technical identifiers,
  endpoint URLs and region codes keep their original spelling; place names that
  are identical in German also need no separate translation. Providers or text
  added or changed by another rclone version fall back to live English until
  translated. Original English help remains available. Additional questions
  generated during provider setup are not part of this metadata snapshot and
  may still use English.
- A missing or damaged German application catalog falls back to English with a
  diagnostic. Upstream catalogs fall back independently. The package gate
  requires the shipped catalogs.

## Mounts, Activity and transfers

- Remote paths have no fixed character limit in btClone. Provider limits,
  local filesystem constraints and the size of complete requests and saved
  records still apply. The picker sends paths over RC. Mounts and transfers
  pass paths as command arguments. Before launch, btClone checks the
  [Windows command line limit](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw)
  of 32,767 UTF-16 code units including the terminating null. If the combined
  command is too long, shorten the paths or reduce the filter rules.
- The remote directory picker lists one level at a time. It rejects a response
  over 16 MiB, more than 50,000 subdirectories, duplicate names or entries
  that cannot be represented safely as individual path components. Enter a
  known path directly to reach a smaller directory. The list excludes files,
  so an empty list cannot establish that a directory is empty. Creating an
  empty folder requires positive provider capability information and write
  access. If creation cannot be confirmed, refresh before retrying.
  Back and Forward each retain up to 100 visits within a 32 MiB budget
  for paths and selections. Older entries expire first.
- Mounting requires unelevated Windows, usable external WinFsp and compatible
  rclone. Dependency presence does not prove filesystem readiness.
- Enforced Windows RedirectionGuard blocks folder mounts. Recovery of an
  interrupted folder mount requires a Windows session that permits access to
  its original target. See [Mounts](MOUNTS.md).
- Free drive letters are a refreshed session snapshot, not reservations.
  Another process can occupy a listed letter before mount preflight.
- Save and close writers before unmounting. Running uploads block the normal
  stop. A waiting upload may resume from the original cache after remounting.
  An open file may have incomplete changes in the cache. Periodic status checks
  can report unknown handles on large caches.
  VFS caching is not a complete offline synchronization engine.
- Windows can force session end and interrupt a transfer or mount. After a
  transfer veto, start shutdown again once the transfer has ended. If safe
  unmount takes longer than the Windows query permits, cancel shutdown and start it again
  after btClone finishes. During Windows session end, btClone unmounts even
  when open writable files cannot be ruled out. With the cache off or in
  `minimal` mode, unsaved changes can be lost. Detected active uploads still
  block unmounting. After a successful stop of a writable cached mount,
  pending writes or an inconclusive cache check keep the recovery record.
  Records from earlier runs remain available for recovery.
- Locked files, unsafe paths or storage failures can interrupt cache deletion
  and require a retry. Any mount target still occupied in Windows must be
  released separately. See [Mounts](MOUNTS.md).
- Automatic recovery is a saved per-profile choice with five attempts per run.
  It never adopts unknown processes. Manager restart preserves the preference
  and the existing VFS cache. Previously orphaned payloads
  without recovery markers need investigation. Backend write failures can need
  user action because safe RC counters cannot classify every network/auth fault.
- Cache limits are soft; concurrent writers can exhaust free space. Unknown VFS
  queue state never establishes an empty queue or authorizes metadata forgetting.
  Large upload backlogs remain visible in the aggregate counters. The detailed
  per-file queue can be unavailable when the RC response exceeds the diagnostic
  limits.
  Metadata forgetting does not delete cached contents or remote data.
- Queue conflict checks use the resolved directory trees visible to btClone.
  Server-side redirects, links within those trees, equivalent locations exposed
  through different protocols and changes after launch may be undetectable.
  Keep concurrency at one for such jobs or whenever order is essential.
  Rclone bandwidth limits apply to transfer processes. They do not measure
  aggregate network traffic, mount I/O or server-side copies.
- Transfers, mounts and independent writers can modify the same files. Rclone
  owns the resulting file operations. See [Transfers](TRANSFERS.md).

## Scheduling and Bisync

- Schedules run only while the application/tray runs, not after Exit or while
  logged out. No Windows Task Scheduler job or service is installed. Login
  triggers require a `--login` launch and measured boot/logon identity.
- Time triggers coalesce missed periods. Nonexistent daily times are skipped;
  repeated times use the first occurrence. Backward clock changes can delay UTC
  interval deadlines. Events have one coalescing slot and are skipped on restart.
- Enabled schedules run without confirmation and can overwrite, move or delete
  files, including alongside mounts. They use current remote settings. Existing
  preview-only and additions-only schedules require re-enabling after upgrade.
  See [Scheduling](SCHEDULING.md).
- Bisync uses upstream algorithms/defaults and separate private per-profile
  comparison state. Resync can restore deletions and is never selected by a
  schedule. Interrupted jobs can retain locks; profile deletion preserves state.
  Standalone rclone listings are not imported. Older btClone work directories
  keyed by resolved storage locations remain unused. Rclone decides
  whether the supplied work directory has usable listings. See
  [Bisync](BISYNC.md).
- Bisync dry-run events can omit the affected side or miss changes, including
  copies after a conflict rename. Missing copy events can leave apparent
  deletions unflagged. Independent writers can still change the outcome after
  preview. See [Bisync](BISYNC.md#review-and-accessibility).

## Dependencies and Windows deployment

- Dependencies are installed and maintained externally. btClone detects,
  validates, selects and rechecks them; it performs no download, installation,
  update, repair, rollback or elevation. Missing WinFsp blocks mounting only.
  Old binaries/evidence remain untouched; installation journals are ignored.
- Keep the complete PyInstaller Onedir directory and `_internal` together.
  Build into a new destination. `build.incomplete` blocks delivery. Builds are
  unsigned. The artifact checksum verifies file integrity.
- The per-user setup updates the registered installation directory after full
  application Exit. Uninstall removes the installer's startup shortcut and
  keeps user data by default. The optional purge deletes the owned caches
  it can identify. Old custom cache folders whose profile or location had
  already been removed before cache tracking was introduced may remain.
  Linked folders, locked files and unreadable inventories can stop the purge.
- Windows can delay or disable startup. Setup removes matching legacy Run
  entries for its executable and the default state directory. Legacy entries
  from source or custom-state runs may need to be disabled in Windows Startup
  Apps.
