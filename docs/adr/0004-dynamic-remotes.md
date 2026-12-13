# 0004: Dynamic remotes on the selected rclone configuration

Date: 2026-10-13. See [ADR 0005](0005-crypt-oauth-and-dependencies.md) for Crypt,
OAuth and dependency graphs.

## Decision

The global Ctrl+N name prompt, provider picker and subsequent assistant use the
main window as their native dialog owner. Closing each dialog restores its
previously focused control only while that control remains alive, visible and
enabled. They do not focus a hidden Remotes list or change the selected notebook
page.

Extend the existing authenticated loopback RC controller. Provider names/options
come from the selected, held/hash-validated executable's `config/providers`.
Parse bounded metadata, including names with spaces, numeric-leading field keys
and provider-specific duplicate keys. Typed forms support defaults, required and
secret values, choices, numeric ranges, durations/sizes, advanced and hidden
options. Leave internal option keys beginning with an underscore to rclone when
its catalog hides them from the configurator. This includes `_auth_session` in
rclone 1.76.1. These keys stay out of forms and the translation catalog.
Unknown custom types retain original English help and backend validation.
Separate sparse gettext catalogs localize provider descriptions, option labels,
help and example choices from public rclone metadata. A lookup includes backend,
option key and any provider variant. A changed help string falls back to the
live English text, which is also available alongside translated help. The
translated choice label maps to the original rclone value. Application guidance,
errors and keyboard actions have complete German translations.

Native controls have persistent labels. Creation asks for the name first.
Invalid or already-used names produce a selectable validation error and return
focus to the name field for correction. The worker checks for a name collision
again against the selected live configuration before calling `config/create`.
The picker filters the dynamic catalog by rclone abbreviation or displayed
provider name. The settings page shows the chosen name and provider fields.
Change type opens the same picker with the current type selected.
Cancelling or confirming the current type returns focus to the button and
keeps the form. Choosing another type keeps the name and opens fresh provider
fields with focus on the first available setting. Editing and reauthorization
start at settings and proceed to the same review. English application text uses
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
the text field with its original rclone value. Use default shows the value from
live option metadata, including an empty default, and clears the text when
selected. The text field preserves custom existing
values and defaults. Exclusive choices use `wx.Choice` alone. Boolean fields
use native `wx.CheckBox` controls with their field labels. The checked state
reflects the saved Boolean when it can be parsed and the rclone default otherwise.
Changing the state submits `true` or `false`. An unchanged state preserves the
original spelling or concealed value. Field Details offers explicit removal of
a saved override. Ordinary Boolean continuation questions use the same control
and submit its current state.
Size and duration fields with an `off` default, saved value or suggestion show
`-1` for that value and pass `off` to rclone. In duration fields using this
notation, a signed duration of minus one second is shown as `-1s`.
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
Unknown fields remain preserved. Selectable connection details show stored
values from the editor's visible-value filter for options with editor fields.
The rclone option catalog supplies field labels for the selected provider variant.
The details show valid Boolean values as localized Yes or No.
Details omit protected and unknown options and never decode saved passwords.
When creating a remote with additional provider questions, submit applicable
visible form options including accepted defaults as rclone's native parameter
answer overrides. This also covers advanced controls and explicitly selected
Use default values. Rclone owns question sequencing and matches those overrides.
Hidden options and inactive variants are excluded. Blank private and required
inputs stay unanswered so the backend can request them. New definitions may
therefore explicitly store public defaults and empty optional values. Normal
creation and existing-definition edits retain their changed-values-only contract.
Next submits the current values to rclone. Provider questions continue against
the selected configuration.

For additional questions, supply rclone's native ephemeral
`config_fs_advanced=false` answer only when every visible, applicable `Advanced`
option is covered by a submitted form parameter or a successfully accepted
continuation answer. Explicit empty optional form values count; metadata defaults
alone do not. An empty provider selector retains all potentially applicable
fields. The current answer counts for its request, so rclone can finish the last
field without another round question. Rejected answers are not retained as
accepted. Keep only answered option names and the nonsecret provider selector in
memory, never a second map of private answers. Rclone retains values in the selected file
and owns field ordering, validation, backend setup and OAuth questions. Existing
form overrides remain intact; do not reopen already accepted fields. An open
advanced field leaves the ordinary Yes/No question available. No provider or
advanced-field allowlist or generated continuation state is introduced, and the
ephemeral answer is never stored in the configuration. Secret defaults are still
cleared before constructing UI question models. Cancel reloads the live file. This
2026-10-17 simplification supersedes the earlier behavior that reopened advanced
fields after Yes and still required a final No.

Verified API basis: selected-version rclone
[question overrides](https://github.com/rclone/rclone/blob/v1.75.2/fs/backend_config.go)
and [parameter handling](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/config.go).
Credentials/answers travel only in authenticated RC JSON. New passwords use
`obscure=true`; copied stored fields use `noObscure=true`, avoiding double-obscuring
and ambiguous base64-password detection. Obscuring is not encryption.

## Writes, identity and readback

RC create, update, unset and delete run on the selected live file. Setup may
write before a question is answered. Cancel stops the active step and reloads
the file. Definitions already written remain available in Remotes. The
creation form carries the catalog's configuration UUID to prevent submission
against a different selected configuration. Check the requested name against
the live definitions again at submission.

Successful creation names the new remote in a native dialog after live
readback. A terminal failure opens a native dialog owned by the assistant
and keeps the reason available in its selectable status field. Translate
recognized causes from rclone's RC response, continuation or OAuth job.
Keep raw responses, echoed options and credentials out of the dialog and
Activity. Reload the live file even after a failed step so any definitions
already written stay visible.

Synchronous RC requests that can save the configuration allow extra time for
rclone's own save retries. This includes connection tests that can refresh
credentials or backend settings. Rclone reports an exhausted save attempt on
stderr, where btClone recognizes it as a configuration write failure.

Rclone 1.76.0 offers Copy and Rename through `config edit`. Invoke those
commands with bounded stdin/stdout and verify the selected legacy menu prompts
before supplying a name. Check the destination name against the live definitions
and report an occupied name through the shared operation error dialog.
Rclone copies stored values and writes in its usual
format and protection mode. A verified rename keeps the application's remote
UUID for profiles. Rclone leaves other remote definitions alone.

Old drafts, test files and backup artifacts remain available in Work files
and Backups. New routine remote actions create no configuration work files.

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
controller lifetimes, source checks, credential lookups and
transaction validation remain in place. See [performance verification](../TESTING.md)
for the measured scope and commands.

Rclone owns routine saves to the selected file. Manager locks coordinate btClone
work and cannot coordinate independent clients. Explicit file replacements use
the recovery rules in [ADR 0003](0003-configurations-and-recovery.md).

## Connection tests and dependency guards

### Shared fresh configuration view — 2026-10-16

Ready active `ConfigView` results include immutable `remote_rows` with configuration
UUID, remote UUID and file revision. The configuration service derives these rows
from the same public metadata produced by its fresh rclone read, on the worker,
after recording the observed binding. Source, location-context and executable
checks apply to the fresh read. Inspection and non-ready views carry `None` and
disable remote actions. A verified empty configuration supplies an empty tuple.
Full definitions and credentials stay on the worker.

Reload, accept and configuration recovery supply both native views in one
delivery. Successful remote changes include the live readback in `RemoteResult`.
The GUI renders it directly and retains selection and focus. Export-only views
omit active remote rows. Each later operation reads the selected configuration
through rclone again.

### Connection testing

Use `operations/list` over an authenticated controller on the selected file.
Report the outcome and measured time, including success for a valid empty
result. Rclone can refresh tokens using its usual live save behavior. For SFTP,
rclone also honors the remote's `ssh` setting during the listing, including
through supported wrappers. The configured SSH client handles authentication and
host-key verification for that connection. The rclone operation environment
preserves the manager process's `PATH` for command names such as `ssh` and
`PROGRAMDATA` for Windows OpenSSH initialization. Implicit executable search
in the configuration's working directory is disabled. Dependency probes and
default-configuration discovery use their separate environments.

Tests retain the failed step and a typed cause, distinguishing local rclone
control failures from provider responses. Recognize supported protocol status
forms only in the rclone error field, including the trailing WebDAV listing
status with a custom reason phrase. The result leads with the localized cause
or indicates that the cause could not be determined. The native result dialog
and the remote's details have selectable, copyable fields for the cause, backend,
selected rclone version, useful status codes and the step. The local control
interface's generic HTTP 500 is omitted. A provider's HTTP 500 is shown as an
internal server error in the application explanation. Show the text from the
RC error field separately, including unclassified errors and line breaks.
Keep it available with the current revision-bound result in the running app.
Copy details includes only the existing fixed fields. The RC request echo is
excluded from the dialog.

The setup assistant uses the same cause recognition. Failed creation, updates,
provider answers and browser authorization offer localized guidance and safe
copyable evidence. A configuration save failure identifies the write step.
The assistant reads back the active file after a failed step so that definitions
already written by rclone remain visible.

### Explicit SSH host trust (2026-11-08)

The Remotes menu and an SSH trust failure's result dialog expose native host-key
review. The context menu shows this action only for the SFTP backend. Resolve
only verified single-target wrapper lineages to their SFTP definition. A separate,
bounded btClone helper uses AsyncSSH for SSH key exchange without login, local
OpenSSH settings, agent access, private-key loading or backend credentials.
Isolated source imports and the windowed package share this helper. Its process
tree, DNS, protocol work and public output have fixed limits. The manager reads
the public key from stdout and discards the helper's stderr, including library
diagnostics. Raw protocol errors never enter the UI/log.

Show endpoint, full public key, SHA256 fingerprint and available previous pin
fingerprints in selectable native text. Require an unchecked consent checkbox;
Cancel is the default. An unknown or changed key is never saved automatically.
The user verifies the fingerprint independently. Approval expires after ten
minutes and is bound to the config UUID, remote UUID and reviewed endpoint.

Send the reviewed key through the live configuration update operation. Replace `host_keys` and remove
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
custom algorithm restrictions. See [AsyncSSH host-key retrieval](https://asyncssh.readthedocs.io/en/stable/api.html#asyncssh.get_server_host_key)
and [rclone host-key validation](https://rclone.org/sftp/#host-key-validation).

Known wrappers, unknown providers/virtual status and relationship fields block
rename/delete conservatively. See ADR 0005 for dependency semantics, Crypt setup and browser authorization.

References: [RC routes](https://rclone.org/rc/),
[noninteractive continuation](https://rclone.org/commands/rclone_config_create/),
[selected-version API](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/rc.go).
