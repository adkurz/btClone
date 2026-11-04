# 0003: Direct configuration bindings and recoverable protection transactions

Status: Implemented; Phase 3 live/NVDA acceptance confirmed by the user on
2026-10-13. Unrecorded Windows release gates remain explicit in the phase report.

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
profile/home/AppData/XDG inputs use that binding's snapshot. Default resolution,
changed location context, missing files and unexpected protection changes pause
new work until explicit source acceptance. Source switching preserves inactive
UUIDs and required passwords/backups. Existing private `rclone.conf` files are
offered for explicit adoption before a fresh external default; opening does not
copy them or redirect an established binding. This checkout's earlier schema-v1
preferences contain no config/password records to migrate or decrypt.

`configurations.sqlite3` has a separate application ID/schema v1 and call-owned
connections. Transactions serialize through the existing worker plus a native
current-user config-UUID mutex. Metadata commits compare the previous typed
binding inside `BEGIN IMMEDIATE`. New private files receive current-user/SYSTEM
DACLs at exclusive creation; existing external ACLs are inspected, never rewritten.
Private roots require local NTFS without reparse ancestors. External leaf links
are resolved for inspection but the original path remains the rclone argument.
Hardlinks, devices/ADS/aliases, unreadable and oversized files fail closed.

Storage-leaf correction (R4, 2026-10-23): application databases, their `-wal`,
`-shm` and `-journal` sidecars, and current/rotated Activity logs inspect each
existing leaf with `lstat()`. Only actual absence permits creation; access errors,
nonregular files, reparse points and multiple hardlinks fail with `STATE_STORAGE`.
Mount/transfer stores apply this before their initial private-file creation too.
The same observation supplies type, attributes and link count without resolving
the target. This read-only precheck is not an atomic namespace lock; held-handle
adapters retain their separate checks, and explicitly approved external
configuration links retain the direct-use policy above. No ACL rewrite, migration
or credential change is introduced. See [verification](../STORAGE_LEAF_VALIDATION.md).

Metadata capacity correction (2026-10-26): enforce the existing 16-MiB opening
bound through SQLite's `max_page_count` on every repository connection, using
the database's actual page size. A growing transaction fails with `SQLITE_FULL`
and rolls back instead of committing a database that the next read/startup
rejects. The usual safe `STATE_STORAGE` presentation applies; no exception
details or new credential access cross the UI boundary.

Finalization and explicit abandonment move the exact pending JSON into history
inside one transaction: delete the pending row with `RETURNING`, then insert its
unchanged bytes. SQLite can reuse the released payload pages. An insertion or
other transaction failure restores the pending row and prior active/remote
identities; no journal, remote-update snapshot or credential generation is pruned.
Capacity exhaustion can still require evidence-led maintenance, but valid
within-bound state remains readable and retained intent remains discoverable.
Existing oversized, foreign or corrupt databases remain preserved and refused;
this change neither raises their limit nor introduces automatic repair, a schema
migration or history deletion. See [capacity verification](../archive/TESTING_THROUGH_2026-11-04.md#configuration-journal-capacity).

Plaintext never imports/probes keyring, generates an unlock password or invokes
the helper. Encrypted generations use only explicit `WinVaultKeyring` 25.7.0,
`persist=2` (same user, this computer), a fixed username and UUID-derived service.
References are recorded before storage, entries are immutable and read back, and
rclone must actually unlock before binding adoption. Collision checks include
other usernames so the upstream backend cannot relocate an existing entry.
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
across all source/protection pairs; see [verification](../archive/TESTING_THROUGH_2026-11-04.md#password-helper-import-isolation).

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
See [HTTP client verification](../RCLONE_HTTP_CLIENT_VALIDATION.md).
Suspended process creation assigns an unnamed kill-on-close
Windows Job before resuming the initial thread, so helper descendants cannot
outlive cancellation or a timeout. Only the owned tree is terminated. Windows
job termination is asynchronous; auth cleanup retries only sharing violations for
one second while verifying the exact bytes. Other errors preserve evidence.

## Live writes and recovery

Create/import/export/save/restore and protection changes use restricted candidates,
mode-preserving backups and a nonsecret pending journal. Rclone's supported touch,
encryption-set/remove and authenticated config APIs preserve every loaded field;
candidate/target dictionaries must match, including unknown values and crypt keys.
The selected executable's real help/usage and password-command support gate
conversion availability. No speculative minimum version is inferred.
The compatibility registry's 1.75.2 minimum is the lowest recorded complete
Phase 3 integration baseline, not an inferred upstream minimum or version-only
launch gate. See [registry semantics](../../compatibility/README.md). Other
versions retain the same executable and per-operation validation requirements.

For an existing target, hold all resolved ancestors and the target itself with
Windows write/delete sharing denied. Compare its current bytes before writing
through that same handle, then flush and validate. This preserves the live
identity, ACL and leaf link, and refuses an already open competing writer. New
destinations are exclusively created and never overwrite an existing file.

The held-target write is **not atomic to readers or across crashes**. Independent
editors/token writers must stop until completion; manager locks do not control
them. Routine Save uses the selected binding without a repeated path confirmation;
restore and protection changes retain their impact confirmations. Backup, commit
intent, candidate and old/new credential generations survive failure.
Reconciliation never repeats a write:
only exact original or verified candidate bytes resolve automatically after an
explicit request. Unknown/partial/newer bytes stay blocked. Explicit backup restore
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

Backups are bounded to 100, inactive identities to 100, credential references and
transaction history to 1,000 each. Exhausted bounds fail safely, without deleting
recovery material. Backup retention and unused-generation retirement are explicit
native actions. Preserved failed candidates/journals remain for review; historical
transaction exhaustion requires evidence-led maintenance, not automatic deletion.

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
Phase 1–2 bindings. Its size above 400 logical lines is a deliberate exception:
moving resource owners during this phase would add unrelated concurrency risk;
new configuration controllers/services are split into focused modules below 400.

See [Phase 3 verification](../PHASE3_VALIDATION.md) for actual commands and manual
gates. Fresh-login, packaged NVDA/JAWS, clean-machine and native link acceptance
remain distinct from successful automatic tests. No Phase 4 remote-editing UI,
mount, transfer or scheduling workflow is introduced.

The local security coverage gate measures all production Python files, including
unimported namespace adapters, and requires 95% per domain/service/adapter/helper
module and 85% overall. Native ABI fault fixtures assert ownership, redaction and
durable recovery rather than weakening failure checks. The installer-helper
JSON boundary rejects non-object replies and wrongly typed fields as unknown
outcomes, preserving the existing no-repeat journal policy. See
[coverage verification](../SECURITY_COVERAGE_VALIDATION.md); coverage does not
replace the manual/native acceptance above.

Primary references: [rclone config file](https://rclone.org/commands/rclone_config_file/),
[versioned config RC source](https://github.com/rclone/rclone/blob/v1.75.1/fs/config/rc.go),
[rclone rotation](https://rclone.org/commands/rclone_config_encryption_set/),
[Windows keyring source](https://github.com/jaraco/keyring/blob/v25.7.0/keyring/backends/Windows.py),
[Job termination](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects),
[ResumeThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-resumethread).
