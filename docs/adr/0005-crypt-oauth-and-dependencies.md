# 0005: Crypt, OAuth and transactional dependency graphs

Date: 2026-10-14.

## Crypt and references

Provider metadata still comes from the selected external binary. Native Crypt
setup selects an existing named remote and a directory; imported absolute local
targets can be retained. Password and salt never populate editor fields. Creating
Crypt or changing its keys/path/filename settings requires an explicit warning
and confirmation. A dedicated empty target is recommended; existing unencrypted
files are not converted. Configuration encryption and cloud-content encryption
are separate. Plaintext configurations never require the unlock credential store.
Rclone owns backend option semantics through authenticated HTTP RC; the manager
does not forbid `no_data_encryption`/`pass_bad_blocks`, interpret their imported
Boolean spellings, impose independent filename/encoding allowlists or duplicate
FTP TLS combination validation. This supersedes the earlier blanket restriction
after the user's architecture clarification on 2026-10-15. Metadata-driven native
form validation remains. RC may accept stored values before a backend operation
reports an error; a saved definition is not a successful connection test.

Crypt creation and changes to keys/path/filename options or either content-risk
flag require explicit acknowledgement. The native warning explains plaintext
content, handling of damaged data and loss of access; accepting prepares a draft
and explicit Save publishes it. Candidate risk-field changes are rechecked against
the in-memory acknowledgement before publication. Existing options are preserved
on unrelated edits and read-only tests do not enforce the former option ban.
Imported Boolean spellings remain visible without normalization. Table/help text
describes protection as depending on the chosen rclone settings. Existing trust,
command-execution, secret, dependency and file-transaction boundaries are retained.

The graph understands the tested single-target `remote` semantics of crypt,
alias and chunker. It preserves case-sensitive names, paths and all other fields.
Unrecognized providers, virtual wrappers, inline backend expressions, additional
relationship fields, missing targets and cycles retain uncertainty and block
destructive changes. Nested relationships are traversed without Python recursion.
Connection tests apply the supported safety policy to every underlying backend
before contact; SFTP host-key decisions belong to rclone (ADR 0004).
Every selected backend, including an unknown wrapper, must first pass dependency
resolution. Unknown semantics, cycles and missing targets on the selected path
block testing before a listing controller or snapshot is created. An unrelated
uncertain definition allows independent connection tests, duplication and
assistant setup with a verified dependency chain. Deletion and rename still
check incoming references across the configuration.
Reference scanning uses literal colon positions and at most 256 preceding
characters, with a shared limit of 1,048,576 marker/suffix checks per graph.
This permits ordinary token-bearing configurations without repeated-prefix
regex backtracking; excessive complexity blocks mutation. Test coverage includes
100 ordinary token-bearing definitions and hostile long-prefix/budget inputs.

Renames show dependent names for confirmation and update every direct reference
on the same-mode candidate. Deleting a referenced definition is prohibited.
Deleting a Crypt wrapper can proceed with its underlying remote mounted when
the mount's launch chain and saved profiles are independent of that wrapper.
Check owned mount launch chains as well as the current graph, since an external
edit can change the graph while a process is still using its original chain.
Clones preserve keys and references but receive a new manager UUID; the UI warns
that a Crypt clone is the same encrypted store. A rename retains its UUID.
Profile references use these immutable config-scoped UUIDs. Never create a parallel name-based identity store.

All operations reuse the restricted candidate, same-mode backup, held target,
observable-revision comparison, durable commit intent and exact-byte recovery
from ADRs 0003/0004. Definitions and manager identities finish in the same SQLite
transaction. No stale full-file restore is performed on failure. Independent
writers must stop during the confirmed commit window; application locks are
not a universal cross-process transaction protocol.

## OAuth

The shared assistant owns the OAuth UI. Dependency decisions use `RemoteGraph`.

Remote creation/editing keeps the same native assistant open through provider
questions and authorization. Next from remote settings starts preparation before
the final review, including when advanced settings are expanded. A labelled native
checkbox defaults to starting browser sign-in automatically when rclone offers it;
Next's purpose is explained before it is used. Only a real boolean `config_is_local`
question may start authorization. Clearing that preference retains explicit
browser/manual-token selection. Optional `client_id`, `client_secret` and `token` overrides are
available under advanced settings; required options still remain required. This
presentation rule does not infer OAuth capability from an option or backend name.
Only an actual boolean `config_is_local` continuation enables Sign in with
browser, alongside the private manual-token alternative. There is no provider
allowlist or application-owned OAuth client/endpoint configuration. Further
provider choices, validation failures and retry questions remain in the assistant.
Authorization completion returns a validated draft, not a committed remote. Its
hash and continuation remain transient alongside the private candidate. Review
and Save appear afterward. Explicit Save authorizes publication
to the selected configuration without another path confirmation. It rechecks
candidate bytes, protection and credentials. If the live file changed, the
approved definition is applied to a copy of the latest compatible revision as
described in ADR 0004. Rclone receives the stored token with refresh declined
during this step. A later change at the held write still blocks publication.
Draft lifetime
is bounded to ten minutes. Back/Cancel abandons the candidate; Back retains user
input and reruns setup on the next attempt. No authorization result is replayed
after restart. While the draft is open, Reload can still read the active
configuration. Save journals the live-write intent after rechecking the source
and the workload guard for that action. A new remote can be prepared, authorized
and saved while mounts are active. Reauthorization can proceed when the selected
remote is outside the dependency chains of owned mounts.
Creation/editor callbacks schedule opening with `wx.CallAfter` so the owner's
result timer can return before the modal loop needs its next worker result.
The reauthorization menu also opens this shared assistant, through `wx.CallAfter`,
without a repeated configuration-file confirmation. Its explicit authorization
intent answers only an initial non-retry boolean `config_refresh_token` question
from rclone. It does not answer arbitrary provider questions or retries. The
browser preference and actual boolean `config_is_local` continuation still govern
browser sign-in on Next. Existing settings can be reviewed or changed; the renewed
token is published only by explicit Save. Back/Cancel discards the draft through
the same worker/resource lifetime as creation and editing. There is no separate
reauthorization continuation-dialog or browser-confirmation route.
All setup publication uses the cancellation gate, including non-OAuth answers
and questions following authorization. Initial candidate preparation disables
close/cancel until its bounded request completes, avoiding a race with the
service's cancellation reset. Subsequent cancellation waits for the owned worker;
the form never destroys its controls while that worker can deliver a result.

Use rclone's provider-driven noninteractive continuation rather than implementing
provider OAuth or injecting an authorization success. Browser consent starts an
authenticated async `config/update` on the restricted candidate. The controller
remains alive until its job finishes. Poll `job/status` and `config/oauthstatus`
against that exact owned controller/job/executeId. Missing APIs fail honestly.

Rclone receives `config_auth_no_browser` only on the candidate. The GUI launches
only the validated `http://127.0.0.1:53682/auth?state=...` URL from the controller's
OAuth status. The selected rclone treats `config_` inputs as ephemeral; the
no-browser setting stays in its in-memory mapper and is not stored. Existing
unknown fields therefore remain untouched. Rclone handles
callback state verification, token exchange and the provider's browser flow.
The native dialog shows measured running/waiting state, offers reopening and
cancellation, and stays open until the worker actually stops. The user-visible
setup lifetime is bounded to ten minutes, with separately bounded RC requests.
Closing/cancelling terminates only the owned Windows Job and private helper tree.
The user's browser is launched by wx outside that process tree.
Cancellation remains available through token exchange and candidate validation.
A short pure-state lock linearizes cancellation against the start of publication;
no I/O is performed under that lock. Before publication, even a late cancellation
discards the candidate. Once saving starts, the dialog disables cancellation and
awaits the verified save/recovery outcome. It never attempts to undo a live commit.

No authorization code, token, client secret, upstream error, encoded authorize
command or generated token help/default goes into diagnostics. Private token/code
input uses native password controls. CLI values and environment never carry
backend secrets. Child diagnostic output is discarded with a strict byte bound.
Password answers in rclone's all-options continuation require an obscured value:
the worker sends the clear answer through authenticated `core/obscure` JSON,
validates its bounded response, and passes only the encoded answer to the next
step. Encoding failure abandons the candidate. Obscuring is rclone's storage
format, not configuration encryption. Real FTP authentication verifies this
continuation in both configuration protection modes.
Reauthorization uses the same candidate/continuation workflow. Successful OAuth
may replace the selected token; omitted unrelated fields and other remotes must
match the original snapshot. External changes abort publication instead of
restoring old tokens. Lost unlock credentials abort without protection downgrade.
HTTP auth/token endpoints are permitted only for loopback fixtures; real endpoints
require HTTPS. Plaintext token persistence is the authorized rclone-config exception.

## Evidence and limitations

Actual rclone 1.75.2 Crypt local/WebDAV content round trips and controlled OAuth
peers are integration evidence. Controlled peers do not establish a live provider
account's login, refresh, expiry or page accessibility.

API references checked against the selected version:
[OAuth continuation and status](https://github.com/rclone/rclone/blob/v1.75.2/lib/oauthutil/oauthutil.go),
[configuration RC](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/rc.go),
[async jobs](https://rclone.org/rc/#running-asynchronous-jobs-with-_async--true),
[Crypt](https://rclone.org/crypt/).
