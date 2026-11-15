# 0004: Dynamic remotes and same-mode candidate mutations

Date: 2026-10-13. See [ADR 0005](0005-crypt-oauth-and-dependencies.md) for Crypt,
OAuth and dependency graphs.

## Decision

The global Ctrl+N picker and the subsequent assistant use the main window as
their native dialog owner. Closing either dialog restores its previously focused
control only while that control remains alive, visible and enabled. They do not
focus a hidden Remotes list or change the selected notebook page.

Extend the existing authenticated loopback RC controller. Provider names/options
come from the selected, held/hash-validated executable's `config/providers`.
Parse bounded metadata, including names with spaces, numeric-leading field keys
and provider-specific duplicate keys. Typed forms support defaults, required and
secret values, choices, numeric ranges, durations/sizes, advanced and hidden
options. Unknown custom types retain original English help and backend validation.
Separate sparse gettext catalogs localize provider descriptions, option labels,
help and example choices from public rclone metadata. A lookup includes backend,
option key and any provider variant. A changed help string falls back to the
live English text, which is also available alongside translated help. The
translated choice label maps to the original rclone value. Application guidance,
errors and keyboard actions have complete German translations.

Native controls have persistent labels. The picker filters the dynamic
catalog by rclone abbreviation or displayed provider name. Creation puts the
name and provider fields on the settings page, followed by the value-redacted
review. Change type opens the same picker with the current type selected.
Cancelling or confirming the current type returns focus to the button and
keeps the form. Choosing another type keeps the name and opens fresh provider
fields with focus on the name. Editing and reauthorization start at settings
and proceed to the same review. English application text uses
Remote/Remotes; German uses Verbindung/Verbindungen. Advanced settings start
collapsed. Direct field edits produce only changed parameters; reverting to the
initial value omits the field. Clearing an optional visible nonsecret stored
value removes that option. Compact field details provide explicit removal and
reversal for saved values, including redacted fields. Existing
tokens/private-key bodies never populate editable controls. The clarified
2026-10-16 request puts existing `IsPassword` values directly in their native
protected password fields, using an asterisk mask and ordinary partial editing.
There is no separate saved-password display. The worker decodes rclone's public
obscure format into a repr-excluded password map used only by these controls.
Compare real initial/current values: unchanged and reverted passwords submit
nothing; edits submit the actual replacement, never a placeholder mask.
Clearing a loaded optional password removes it; required defaults are validated.
Unavailable passwords stay blank with explicit guidance and are preserved unless
replaced or intentionally removed through Details. Other blank private fields
retain their existing preservation behavior. On disposal, clear controls,
initial values, password maps and pending parameters. Native masking follows
Windows UTF-16 edit semantics. Config encryption and keyring policy are unchanged.
Passwords stay out of repr, ordinary UI text, diagnostics and persistence outside
the established rclone files.
Fields with nonexclusive examples use a labelled native `wx.Choice` followed by
a labelled text field in layout and keyboard order. This allows direct entry for
endpoints such as the Seafile server URL. Choosing a localized suggestion fills
the text field with its original rclone value. Use default clears the text and
retains the existing default/removal semantics. The text field preserves custom existing
values and defaults. Exclusive choices use `wx.Choice` alone. Boolean fields
use native `wx.CheckBox` controls with their field labels. The checked state
reflects the saved Boolean when it can be parsed and the rclone default otherwise.
Changing the state submits `true` or `false`. An unchanged state preserves the
original spelling or concealed value. Field Details offers explicit removal of
a saved override. Ordinary Boolean continuation questions use the same control
and submit its current state.
Rclone's `Sensitive` flag requests redaction in exported diagnostics, whereas
`IsPassword` identifies password input. Host/user/account identifiers marked only
`Sensitive` populate ordinary native controls, using the selected executable's
metadata without backend or field allowlists. The additional secret-name
protection for tokens/private-key bodies skips options typed as boolean. Explicit
password and private-input flags still select protected fields. Private generated
token/code questions explicitly request private input without changing `IsPassword` or
triggering password obscuring for a nonpassword answer.
WebDAV `headers` can contain credentials in arbitrary HTTP headers. Treat the
entire CSV field as private input in the native editor and provider questions.
An existing value stays in the rclone configuration. An empty editor field
preserves it, and Details offers explicit removal. Replacements are entered in
a protected native field and passed through RC as the original CSV.
Ordinary endpoint URLs populate the editor unchanged. URI userinfo, queries,
fragments, malformed authorities and embedded/ambiguous expressions stay hidden;
no partial/sanitized URL is substituted. Leaving these fields blank preserves
the exact original. This corrects the overly broad Sensitive/URI policy on
2026-10-14.
Unknown fields remain preserved. Selectable diagnostics redact every option value.
When creating a remote with additional provider questions, submit applicable
visible form options including accepted defaults as rclone's native parameter
answer overrides. This also covers advanced controls and explicitly selected
Use default values. Rclone owns question sequencing and matches those overrides.
Hidden options and inactive variants are excluded. Blank private and required
inputs stay unanswered so the backend can request them. New definitions may
therefore explicitly store public defaults and empty optional values. Normal
creation and existing-definition edits retain their changed-values-only contract.
Back discards the candidate and recollects
the controls on Next; publication still requires explicit Save. No new controls
or messages are needed in either language.

For additional questions, supply rclone's native ephemeral
`config_fs_advanced=false` answer only when every visible, applicable `Advanced`
option is covered by a submitted form parameter or a successfully accepted
continuation answer. Explicit empty optional form values count; metadata defaults
alone do not. An empty provider selector retains all potentially applicable
fields. The current answer counts for its request, so rclone can finish the last
field without another round question. Rejected answers are not retained as
accepted. Keep only answered option names and the nonsecret provider selector in
memory, never a second map of private answers. Rclone retains candidate values
and owns field ordering, validation, backend setup and OAuth questions. Existing
form overrides remain intact; do not reopen already accepted fields. An open
advanced field leaves the ordinary Yes/No question available. No provider or
advanced-field allowlist or generated continuation state is introduced, and the
ephemeral answer is never stored in the configuration. Secret defaults are still
cleared before constructing UI question models. Back/Cancel discard the draft;
Save retains identity, consent, revision, protection and readback checks. This
2026-10-17 simplification supersedes the earlier behavior that reopened advanced
fields after Yes and still required a final No.

Verified API basis: selected-version rclone
[question overrides](https://github.com/rclone/rclone/blob/v1.75.2/fs/backend_config.go)
and [parameter handling](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/config.go).
Credentials/answers travel only in authenticated RC JSON. New passwords use
`obscure=true`; copied stored fields use `noObscure=true`, avoiding double-obscuring
and ambiguous base64-password detection. Obscuring is not encryption.

## Writes, identity and recovery

Routine remote actions use the selected configuration without a repeated
configuration-file confirmation. Duplicate and rename are authorized by accepting
the new name; deletion retains its definition-only confirmation. Crypt duplication
and dependent-graph renaming retain their specific impact confirmations.
Cancelling a name or impact dialog performs no write. Dependency review and all
service-level identity, revision, same-mode backup and transaction checks remain
required. Mount actions have no generic configuration-write prompt; profile
removal, safe stop/remount, interrupted-mount recovery, force stop and exit retain
their specific confirmations described in ADR 0006. Configuration restore and
protection changes retain their separate impact confirmations.

Validate config UUID, source location, original path, executable and file revision.
Creation catalogs/forms also carry the config UUID and revision; a stale form
cannot write to a newly selected source. Remote names follow rclone's case-sensitive
identity, including distinct names differing only in case. Edits/CRUD additionally check the selected immutable remote UUID/name/backend/
revision. Rows and display text are not authority. Removed/recreated names get
new UUIDs; external renames cannot be inferred as authorized identity-preserving
renames. Manager-requested renames retain the original UUID.

Use a config lease and a restricted same-mode candidate. Create/update/delete/unset
use supported rclone APIs. Duplicate
and rename create an exact verified candidate definition; rename then deletes
the old definition on that candidate. There is no `config/rename` API. Unrelated
definitions and omitted fields/secrets must remain exactly unchanged. Validate
actual protection and complete readback before the held-target commit. Encrypted
candidates are never decrypted for CRUD.

Schema 2 adds only nonsecret config-scoped identities in a transaction over
schema 1, after a private, verified SQLite recovery backup with a deadline and
explicit retention bound. Failed backups are preserved and prevent migration.
At Save, recheck the binding and revision and retain a same-mode backup. New
remote creation and duplication can proceed with active mounts. Edits,
reauthorization and renames check affected names against owned mounts' launch
dependencies. Removal also checks incoming references and saved profiles. Check
for active transfers before preparation and publication, and recheck the mount
scope before provider continuation steps and publication.
For reviewed assistant drafts, a changed revision triggers a fresh read of the
approved file. Preserve changes outside the selected definition and the settings
of the remotes it depends on. For creation, the selected name must still be
available. Reapply the approved definition to a private same-mode copy through
authenticated RC and verify the whole result against the fresh source and the
approved entry. Keep the newest source bytes in the backup and use that same
revision for the held-target write. A change after the fresh read can still
block publication. The creation catalog can read a newer revision of the same
file. Its preview and the draft keep remote identity changes provisional until
publication.
The first durable journal entry records live-write intent and
the intended identity set together. Final
binding, UUIDs and journal retirement commit in the same SQLite transaction.
Exact-byte reconciliation uses that path too, including crashes after file writes.
Reconciliation of a same-binding remote transaction can complete while mounts
run. It checks the current bytes again before adopting metadata.
Publication requires a bound configuration in the returned commit view. A missing
binding raises the typed recovery error in normal and optimized Python execution;
this invariant must not depend on an `assert` removed by `python -O`.
The private-pipe password helper accepts both registered-reference schemas;
unknown schemas and unregistered credentials remain rejected.

Controllers stop after each noninteractive step. While a dialog waits, only the
bounded in-memory parameters/state and private candidate remain. Reload reads
the confirmed live file through rclone throughout the draft. At most 1,024 steps
and ten minutes are allowed. Only the service-issued current question can be
answered. An rclone error with a follow-up question becomes a safe retry
indicator. An error without a question, such as a rejected OneDrive drive
selection, aborts setup with a localized message that omits raw provider details.
Cancellation or failure before write intent removes the owned draft when cleanup
can verify it. A crash can leave the restricted draft under
`config-transactions/remote-drafts`. Startup
does not replay it, and 100 retained entries block further draft creation for
cleanup review. After write intent, uncertainty retains the journal and its
candidate for explicit reconciliation.
When an operation fails and its draft cleanup also fails, keep the original
issue for Activity and show it first, followed by the cleanup warning. The
assistant shows both in its selectable status. Duplicate, rename and removal
show both in the shared error dialog. Keep retained work files and pending
recovery subject to their existing ownership checks.

The native setup handler binds to the Cancel button created by its own form.
Other dialogs can use the same standard wx ID. Cancellation and its disabled
state during preparation must apply to the visible assistant's button.

### Scoped executable validation and provider metadata reuse — 2026-10-15

Synchronous remote worker operations hold the selected executable and its ancestor
directories through the existing Windows share-denial handles. Hash validation is
performed once inside that held scope. Nested probes/controllers with the same
path and expected SHA-256 reuse the live lease; another path/hash is independently
validated. The lease is thread-owned, marked inactive before release and reset on
every exit, including exceptions. A copied context cannot reuse an expired or
other-thread lease. Cancellation remains checked on every lease entry. Return to
the UI ends the lease, so the next question/Save action revalidates the binary.
An external updater may find the selected executable busy during a worker step;
no handles remain across user think time.

Each RemoteService retains at most one immutable parsed `config/providers` schema
in memory, bound to executable path/hash, working directory and the sanitized
launch environment. Hits still require held executable validation. Changed keys,
failed hit validation and failed/malformed replacement queries cannot use an old
entry. A context change during a query rejects the result. Only upstream public
schema metadata is cached; configuration definitions, tokens, credentials, source
discovery, revisions and protection/readback results remain fresh. All existing
candidate/controller lifetimes, source checks, credential lookups and durable
transaction validation remain in place. See [performance verification](../TESTING.md)
for the measured scope and commands.

Independent editors/token writers must still stop during the authorized write
window. Manager locks do not coordinate arbitrary applications; the existing held
write is not crash-atomic to readers. Observable conflicts/open writers block
commit rather than restore an old full-file snapshot.

## Connection tests and dependency guards

### Shared fresh configuration view — 2026-10-16

Ready active `ConfigView` results include immutable `remote_rows` with configuration
UUID, remote UUID and file revision. The configuration service derives these rows
from the same public metadata produced by its fresh rclone read, on the worker,
after durably adopting the binding. It retains the former listing's active-source,
location-context, pending-journal and executable checks and verifies the complete
file observation before and after identity reconciliation. Inspection/non-ready
views carry `None`, distinct from a verified empty tuple; they cannot enable remote
actions. Full definitions and credentials do not cross this boundary.

Reload/accept and committed configuration/recovery results supply both native views
in one delivery. Remote publication includes the committed view in `RemoteResult`;
the GUI renders it directly and retains selection/focus without another reload.
Export-only views do not claim active remote rows. No configuration/credential
cache or persistent controller is introduced, and later edit/Save operations keep
their independent fresh checks. Draft preparation and HTTP client ownership are
unchanged by that change.

### One source read during remote draft preparation — 2026-10-16

Remote mutations read the source once inside the config lease and use an
operation-scoped `SourceSnapshot` for the same-mode in-place candidate preparation.
The snapshot records the immutable launch context and sanitized environment; its
readback is excluded from repr. It belongs to one service/thread, shares expiry
across copies and is cleared on success, failure or cancellation before returning
to the dialog. Independent dictionaries retain only the existing setup before-state.
No snapshot is retained in `Setup`, used by another action or accepted by Save.

Reuse requires the exact active binding, source/protection/credential generation,
executable/context and current location inputs. Pending-state, held executable and
encrypted credential-store checks remain live. Default discovery retains its
existing operation-entry boundary; the removed source dump did not rediscover the
default either. Compare complete source observations before/after copying and the
copied bytes with the recorded hash before creating the private candidate.
Continue validating the candidate through rclone, including its protection and
definitions. Publication keeps post-mutation readback, same-mode backup,
commit intent, held-target comparison and final target readback. Other
configuration workflows retain their independent source dump.

Tests perform real bounded nonrecursive directory listings against restricted
same-mode snapshots using original working/profile context. Empty listings
succeed. Authentication/access, TLS/SSH identity, unsupported listing, missing
paths, network and unclassified failures are separate outcomes. Raw entries and
errors are discarded. Reviewable results carry UUID, revision and timestamp;
edits make them stale. Activity records failed results as failed checks.

Completed snapshot tests remove the owned file and its empty directory by handle.
When rclone cannot rename the snapshot during a configuration save, it can leave
empty `test.conf.old` placeholders with a decimal suffix. Cleanup verifies their
private permissions and empty contents before deleting them by handle. Nonempty
backups and other children are preserved. There is no recursive cleanup or
automatic pruning.
Configuration > Work files now supplies that explicit review for new artifacts
with private provenance receipts. Live editor/test owners and pending recovery
stay protected. Recognized private legacy files need explicit confirmation. See
[paged work-file review](0003-configurations-and-recovery.md#paged-work-file-review--2026-11-11).
Windows legacy deletion can retain a snapshot's directory entry until its last
reader closes. Since 2026-11-09, dispose verified file leaves with
`FileDispositionInfoEx` (`DELETE | POSIX_SEMANTICS`) on the already held handle.
Closing that delete handle removes the name while existing delete-sharing
readers retain their streams. This avoids making directory cleanup depend on a
scanner releasing the file within one second. Keep hash/identity/link checks,
read-only policy and sharing restrictions. Only unsupported-operation errors
fall back to legacy disposition on the same handle. Empty-directory removal
still retries only `ERROR_DIR_NOT_EMPTY` for at most one second on its verified
handle. Unknown children are preserved; there is no recursive cleanup.

Snapshot token writes never overwrite the shared original, which is checked again
after testing. Config-directory macro references anywhere in the snapshot are
deferred because staging would change their meaning. Absolute key/known-host
files, relative paths under the approved working directory and supported home/
profile expansions remain available. This does not establish OAuth persistence.

Require HTTPS for non-loopback WebDAV; keep TLS verification. Following the
2026-11-07 user clarification, SFTP tests, mounts and transfers delegate host-key
policy to the selected rclone. Known-host files and pinned keys are optional;
allow `known_hosts_file = none` and `pin_host_key` without an extra btClone ban.
Configured trust checks still run in rclone and failures remain failures. Tests
keep any rclone pinning writes in their disposable snapshot, never the live file.
Reject password commands and external SSH/server commands. FTP retains explicitly
selected plain/TLS transport, with a separate UI acknowledgement. btClone does
not manage a global trust store.

### Explicit SSH host trust (2026-11-08)

The Remotes menu and an SSH trust failure's result dialog expose native host-key
review. The context menu shows this action only for the SFTP backend. Resolve
only verified single-target wrapper lineages to their SFTP definition. A separate,
bounded btClone helper uses the already pinned
Paramiko 5.1.0 (now a runtime dependency) for an SSH handshake without login,
agent access, private-key loading or backend credentials. Isolated source imports
and the windowed package share this helper; its process tree, DNS, protocol work
and public output have fixed limits. Raw protocol errors never enter the UI/log.

Show endpoint, full public key, SHA256 fingerprint and available previous pin
fingerprints in selectable native text. Require an unchecked consent checkbox;
Cancel is the default. An unknown or changed key is never saved automatically.
The user verifies the fingerprint independently. Approval expires after ten
minutes and is bound to the config UUID, remote UUID and source revision.

Save exactly the reviewed key through the existing deferred remote transaction,
same-mode backup and guarded publication. Replace `host_keys` and remove
`known_hosts_file` and `pin_host_key` for this SFTP definition. Explicitly disclose
this switch before approval; never modify an externally shared known-hosts file.
This also removes a prior `none` override and disables automatic first-use
acceptance. Wrapper users share their underlying SFTP definition's new pin.
External edits, source changes, missing credentials and active workloads retain
the existing failure/recovery behavior. A subsequent server change still fails
verification until another explicit review/save; the save itself is no login or
listing success. Plaintext operation still never accesses the credential store
or config-password helper.

The direct probe negotiates one plain RSA, Ed25519 or ECDSA host key. It does not
implement SSH proxy commands, external SSH or host-certificate/CA enrollment.
Rclone remains the authority for subsequent authenticated operations and any
custom algorithm restrictions. See [Paramiko Transport](https://docs.paramiko.org/en/stable/api/transport.html)
and [rclone host-key validation](https://rclone.org/sftp/#host-key-validation).

Known wrappers, unknown providers/virtual status and relationship fields block
rename/delete conservatively. See ADR 0005 for dependency semantics, Crypt setup and browser authorization.

References: [RC routes](https://rclone.org/rc/),
[noninteractive continuation](https://rclone.org/commands/rclone_config_create/),
[selected-version API](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/rc.go).
