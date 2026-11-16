# 0003: Direct configuration bindings and recoverable protection transactions

### Current configuration reads and routine saves

Startup, Reload and each new operation use the selected live file through
rclone with the protection mode observed on disk. If the file at the approved
source was decrypted externally, btClone uses it in plaintext mode without
separate confirmation. An encrypted file requires a usable unlock credential.
The observed revision is metadata. The explicit Rewrite operation calls
`rclone config touch` on that file. On Windows, rclone creates a replacement
file in the configuration's directory. During remote edits, token refreshes,
Rewrite and protection changes, the replacement can inherit directory
permissions and grant broader access to an external configuration.
[rclone configuration file handling](https://rclone.org/docs/#config-string)

Changing the active file's encryption invokes `rclone config encryption set`
or `remove` on that file after a verified backup and writer coordination. A
successful readback of plaintext clears the active credential reference.
Enabling encryption or changing its password records the new registered
reference in the journal before invoking rclone. Recovery validates the active
file with the registered reference and completes the metadata update without
repeating the write.

The candidate rules below apply to intentional create, import, export and
restore. Legacy work files remain visible in Configuration > Work files.

Date: 2026-10-13.

## Decision

The active binding is independent of preferences and installer ownership. Its
UUID identifies one logical configuration; source, actual protection, observed
identity/hash, access and readiness are separate. External files stay in place.
The selected rclone decides default locations through `config file` without a
manager config flag. Explicit paths remain pinned. Discovery parses the tested
1.75.1/1.75.2 output, including missing files and `Configuration is in memory only`.
It never invokes a shell, imports a config, initializes keyring or unlocks a file.
Rclone may itself create a missing default parent directory; discovery does not
promise zero directory side effects. It never creates a configuration file.

Persist approved location inputs, distinguishing absence from empty, and the
working directory. Runtime arguments freeze the confirmed absolute file, while
profile/home/AppData/XDG inputs use that binding's snapshot. A changed default
path or location context requires source confirmation. A missing file pauses new
work until the source is available or explicitly changed. Source switching
preserves inactive UUIDs and required passwords/backups. Existing private
`rclone.conf` files are offered for explicit adoption before a fresh external
default; opening does not copy them or redirect an established binding. This
checkout's earlier schema-v1 preferences contain no config/password records to
migrate or decrypt.

`configurations.sqlite3` has a separate application ID/schema v1 and call-owned
connections. Transactions serialize through the existing worker plus a native
current-user config-UUID mutex. Metadata commits compare the previous typed
binding inside `BEGIN IMMEDIATE`. New private files receive current-user/SYSTEM
DACLs at exclusive creation. Opening an existing external file leaves its ACL
as configured.
Sensitive private roots require local ACL-capable storage without reparse ancestors. External leaf links
are resolved for inspection but the original path remains the rclone argument.
Hardlinks, devices/ADS/aliases, unreadable and oversized files fail closed.

Storage policy revision (2026-11-07): ordinary settings, binding metadata,
mount/transfer profiles, schedules, logs and their SQLite migration copies use
existing/default filesystem permissions. They require a usable local absolute
directory, without checking its owner, ACL, filesystem name or ancestor links.
Chosen directory junctions are allowed for this nonsecret state when Windows
permits traversal. Before activation/services, resolve the chosen root once so
path aliases cannot start separate supervisors over the same state. Actual I/O and
SQLite failures still preserve data and block the affected operation.
Configuration copies, RC authentication artifacts, preview/listing data and VFS
caches opt into the separate private policy. Sensitive storage checks persistent
ACL support rather than the NTFS name, retains targeted link/identity checks and
refuses unsupported writes before creating secret bytes. Existing permissions
are not changed. This does not implement a portable mode or a migration wizard;
credential storage remains local to the Windows user/computer.

Storage-leaf correction (R4, 2026-10-23): application databases, their `-wal`,
`-shm` and `-journal` sidecars, and current/rotated Activity logs inspect each
existing leaf with `lstat()`. Only actual absence permits creation; access errors,
nonregular files, reparse points and multiple hardlinks fail with `STATE_STORAGE`.
Mount/transfer stores apply this before their initial private-file creation too.
The same observation supplies type, attributes and link count without resolving
the target. This read-only precheck is not an atomic namespace lock; held-handle
adapters retain their separate checks, and explicitly approved external
configuration links retain the direct-use policy above. No ACL rewrite, migration
or credential change is introduced.

Configuration capacity revision (2026-11-08): raise configuration-file and
configuration-metadata capacity to 256 MiB (268,435,456 bytes), including
hash-verified work-file/backup deletion and the shared RC payload bound. Keep
backup/history retention counts and the 8-MiB closed-journal budget unchanged;
no schema migration or credential changes are required. Files are still read
whole, so large operations can require several copies of their bytes in memory.

Metadata capacity correction (2026-10-26, originally 16 MiB): enforce the opening
bound through SQLite's `max_page_count` on every repository connection, using
the database's actual page size. A growing transaction fails with `SQLITE_FULL`
and rolls back instead of committing a database that the next read/startup
rejects. The usual safe `STATE_STORAGE` presentation applies; no exception
details or new credential access cross the UI boundary.

Finalization and explicit abandonment move the exact pending JSON into history
inside one transaction: delete the pending row with `RETURNING`, then insert its
unchanged bytes. SQLite can reuse the released payload pages. An insertion or
other transaction failure restores the pending row and prior active/remote
identities. Retention may remove older closed journals, never pending intent or
credential generations. Closed-journal payloads rotate at 8 MiB as well as the
count limit, leaving database room for live metadata and incoming intent.
Existing oversized, foreign or corrupt databases remain preserved and refused;
retention neither raises their limit nor introduces automatic repair or a schema
migration. Unrelated storage failures remain explicit.

Plaintext never imports/probes keyring, generates an unlock password or invokes
the helper. Encrypted generations use only explicit `WinVaultKeyring` 25.7.0,
`persist=2` (same user, this computer), a fixed username and UUID-derived service.
References are recorded before storage, entries are immutable and read back, and
rclone must actually unlock before binding adoption. Collision checks include
other usernames so the upstream backend cannot relocate an existing entry.
Vault reads, writes and deletion confirmations hold a private same-user global
mutex shared by source, packaged app and password helpers, with a five-second
acquisition limit. Separate credential namespaces do not isolate simultaneous
Windows vault mutations. A missing new-write readback is retried for at most one
second without repeating the write; a different value still fails immediately.
Plaintext paths never acquire the mutex or initialize keyring. Independent
applications do not honor this exclusion, so native errors still fail closed.
Deletion checks live/inactive bindings, backups and pending journals and verifies
the exact entry's disappearance; unrelated entries are never enumerated/deleted.
Retirement holds the reference's configuration lease through check/delete/metadata
commit; source adoption uses the same lease. Backup re-registration retains that
lease until the validated generation has a durable backup owner.

The no-GUI helper accepts validated UUIDs and a private metadata directory, reads
an existing database read-only and requires a registered reference. It shares the
same backend factory. Only a private stdout pipe receives the password. Source
and windowed package invocation use the tested Go shell-quote convention. Rotation
routes separate old/new UUIDs and generations using rclone's
`RCLONE_PASSWORD_CHANGE=1` signal, including imports with a new identity; it
never removes encryption as an intermediate step. Python cannot guarantee that
every in-memory secret copy is zeroized.

Source-helper import isolation (2026-10-26): invoke the installed interpreter as
`python -I -m btclone.password_helper`. Rclone retains the approved configuration
working directory for backend path semantics, so it must not become a Python
module search root. Isolated mode excludes that directory, the user site and
`PYTHON*` import/runtime overrides while retaining the installed environment's
btClone and dependency packages. Do not add a cwd/PYTHONPATH fallback when an
installation is incomplete; the helper must fail closed. The packaged executable
keeps its existing `--config-password` dispatch. Rclone's non-Python
`RCLONE_PASSWORD_CHANGE` signal still selects the authorized generation. Tests
exercise harmless shadow packages/modules and real RC/CLI reads and rotations
across all source/protection pairs.

Each RC controller uses OS-assigned loopback binding, a random 256-bit credential,
restricted temporary htpasswd and authenticated JSON. No secret config dump is
logged or sent to widgets; only remote names/backend types cross the GUI boundary.
Reads and explicit saves use fresh rclone views. Controllers have scoped lifetimes,
bounded JSON/output/waits and no unauthenticated fallback. CLI version/help probes
also remain bounded. Each controller owns one HTTPX client from its readiness
request until that controller exits. Its pool is limited to one connection;
authentication, endpoint and client are never reused by another controller.
The client closes on success, cancellation and failure before owned-process
cleanup; response cookies are discarded between calls. Environment proxy/trust
inputs remain disabled, TLS verification defaults remain enabled, redirects stay
disabled and existing deadlines/response limits/error classification are retained.

Suspended process creation assigns an unnamed kill-on-close
Windows Job before resuming the initial thread, so helper descendants cannot
outlive cancellation or a timeout. Only the owned tree is terminated. Windows
job termination is asynchronous; auth cleanup retries only sharing violations for
one second while verifying the exact bytes. Other errors preserve evidence.

## Live writes and recovery

### Explicit work-file maintenance — 2026-11-08

Configuration > Work files reviews runtime authentication/creation files,
remote-editor drafts, connection-test copies and transaction candidates on the
existing worker. New artifacts receive private, nonsecret receipts in
`config-work`: an exact relative generated path, purpose, bounded content hash
and Windows file observation. A live owner holds a receipt handle denying
deletion, including across remote-editor questions. A root-scoped named lease
serializes receipt registration/release and maintenance across processes. Native
handles release on process exit; startup does not replay or delete artifacts.

Normal cleanup removes receipts along with their files. Failed cleanup retains
the receipt; releasing a completed owner records its final observation, including
rclone token changes. A crash before that observation is recorded leaves changed
copies unverified and preserved. Receipt updates are recoverable evidence rather
than an atomicity claim; damaged receipts never authorize deletion.

Explicit removal rechecks the receipt lock, exact generated layout, full file
identity/observation and hash immediately before held-handle deletion.
Active/inactive binding paths and resolved targets, backup paths/source bindings
and every pending candidate/binding remain protected. Closed history is displayed
as context, not removed. Unknown children and links remain untouched. No recursive
deletion, credential lookup, source mutation or database migration is introduced.
Recognized older files without receipts and files whose bytes or identity have
changed since their valid receipt may be removed after a distinct confirmation.
Review the current private file identity
and hash. A generated operation folder may contain only the expected payload
or be empty. Recheck the directory identity before removing it. Unknown layouts,
invalid receipts, unexpected children, links and recovery references remain protected.

The native work-file review supports multiple selection with a shared
confirmation. The worker repeats all deletion checks independently and reports
each outcome, including partial failures, before refreshing the list.

### Paged work-file review — 2026-11-11

Remove the draft, test snapshot and receipt admission counts. A new operation
still needs to create its files in restricted storage and handle real storage
errors. Retain the former issue code for existing Activity records.

The worker reviews one batch of directory entries per page. It holds the work
lease while reading that batch and only keeps a directory enumeration between
pages. A canonical receipt is listed once, even if its payload is found later in
an operation directory. The removable filter applies to the current batch, so an
empty page can have a next page. Refresh and successful or partial cleanup start
a fresh scan. Confirmation and revalidation use the selected page's snapshots.

Create/import/export/restore use restricted candidates,
mode-preserving backups and a nonsecret pending journal. Rclone's supported touch,
encryption-set/remove and authenticated config APIs preserve every loaded field;
candidate/target dictionaries must match, including unknown values and crypt keys.
The selected executable's real help/usage and password-command support gate
conversion availability. No speculative minimum version is inferred.

For an existing target, hold all resolved ancestors and the target itself with
Windows write/delete sharing denied. Compare its current bytes before writing
through that same handle, then flush and validate. This preserves the live
identity, ACL and leaf link, and refuses an already open competing writer. New
destinations are exclusively created and never overwrite an existing file.

The held-target write is **not atomic to readers or across crashes**. Independent
editors/token writers must stop until completion; manager locks do not control
them. Restores require impact confirmation. Backup, commit
intent, candidate and old/new credential generations survive failure.
Reconciliation never repeats a write. An explicit request can resolve exact
original or verified candidate bytes after write intent. At startup, btClone
also archives older same-binding replacement records from before write intent
when the confirmed source and its complete observation still match. This
preserves the record and candidate. Unknown, partial or newer bytes stay blocked
while recovery is pending. Explicit backup restore
first preserves current bytes as a restricted `.incomplete` artifact and compares
their fresh hash at commit. Missing leaves may be explicitly restored from a
validated backup, never replaced by an empty setup file. New restored leaves receive
restricted creation permissions because the missing file's old DACL is unavailable.

Private copies preserve literal fields and the source working/profile context.
Imports with `RCLONE_CONFIG_DIR` references are deferred because relocating that
file would change their semantics; direct use remains available. Restores preserve
the active binding's context and default to backup protection; deliberate conversion
uses the same candidate service. Backup password re-registration retains encryption.
Same-mode encrypted exports retain their generation; different-mode exports require
the explicit plaintext warning or a new registered encryption password.

Retention revision (2026-11-08): backups rotate automatically at 100 and closed
transaction history at 1,000 entries (or 8 MiB of journal payloads), oldest first
by insertion order across bindings. Register a verified new backup before
pruning; delete exact hash-verified owned copies before forgetting their metadata.
A crash/SQL rollback may leave old metadata for an already removed file; retry
accepts actual absence. Retention never deletes live/inactive binding paths,
pending candidates, selected restore sources, external files or unknown children.
Remove empty owned transaction directories too. Failed/changed-file cleanup
remains explicit; do not proceed with unverified deletion or lose pending intent.
Inactive identities remain bounded to 100 and credential references to 1,000;
their retirement policy is unchanged. Backup deletion and unused-generation
retirement also remain available as explicit native actions.
Explicit deletion can be retried if the backup file was removed before SQLite
committed. It verifies the selected metadata and protected paths in the write
transaction, then checks the owned directory for the exact file without following
links. An absent file allows the metadata deletion to finish. An existing file
still requires the recorded hash, private permissions and matching protection.

Post-commit cleanup revision (2026-11-08): after target readback and the durable
binding/identity/journal commit, failures deleting the owned candidate, empty
operation directory or provenance receipt are a separate `ConfigView` warning.
The saved operation keeps its successful result and requires no recovery.
Before removing a private staging directory, cleanup also checks for empty
rclone backup placeholders left by a failed rename. It verifies each file's
permissions and contents before removing it by handle.
Creation seed cleanup follows the same rule once creation succeeds. The seed's
empty rclone backup placeholders are removed by exact name and byte count on
both success and failure. Exports return their verified view without adopting
it as the active configuration.
The native status and selectable details explain the saved outcome and direct
the user to Work files without stealing focus. Export details include the same
warning. All hash/link/ownership checks remain; expected cleanup errors retain
evidence, while write/readback/metadata failures still raise and preserve intent.

## Consequences and validation

The 2026-11-04 location UI distinguishes inspected candidates
from adopted sources using the nonpersistent `ConfigView.is_preview` flag.
Only adopted bindings populate the main title and the dedicated copyable path;
missing/locked/changed readiness retains the confirmed identity. Legacy adoption
offers and failed/cancelled selection cannot silently become the displayed active
source. Location actions neither read file contents nor change bindings or
credentials. Parent-folder checks and Explorer requests use the application
worker; native clipboard ownership stays on the GUI thread.

All source/protection/recovery dialogs use native labeled controls, selectable
paths, keyboard menus, masked ordinary password fields and English/German catalogs.
Explicit password generation shows the new value once in a labeled, selectable
native dialog with secure-storage guidance. Its field is cleared before
destruction; focus returns to the masked form, and validation/submission do not
reopen the display. Existing-secret reveal remains a separate warned action.
Background work never changes focus.
The existing `ui/controller.py` retains the single queue/worker and established
runtime bindings. It exceeds 400 logical lines to keep resource ownership and
concurrency boundaries together. Configuration controllers and services are split
into focused modules.

Follow [Testing](../TESTING.md) for current commands and report skipped native link cases.

The local security coverage gate measures all production Python files, including
unimported namespace adapters, and requires 95% per domain/service/adapter/helper
module and 85% overall. Native ABI fault fixtures assert ownership, redaction and
durable recovery rather than weakening failure checks. Coverage does not
replace native testing.

Primary references: [rclone config file](https://rclone.org/commands/rclone_config_file/),
[versioned config RC source](https://github.com/rclone/rclone/blob/v1.75.1/fs/config/rc.go),
[rclone rotation](https://rclone.org/commands/rclone_config_encryption_set/),
[Windows keyring source](https://github.com/jaraco/keyring/blob/v25.7.0/keyring/backends/Windows.py),
[Job termination](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects),
[ResumeThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-resumethread).
