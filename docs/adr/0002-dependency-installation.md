# 0002: Verified external dependency installation

Status: Accepted implementation decision. Date: 2026-10-13. Phase: 2.

## Decision

Keep dependency installation explicit and independent of configuration/settings.
An immutable consent offer contains the reviewed version, HTTPS URL, hash and
destination. Runtime never fetches a latest version or new trust policy.
`resources/dependency_sources.json` records the reviewed artifacts and provenance.
Rclone hashes originate from upstream signed checksums; GPG is a maintenance
tool, not a runtime prerequisite. WinFsp additionally requires native Windows
trust, the exact reviewed publisher and SHA-256 of the leaf certificate.

Use a single bounded worker, streamed 64 KiB chunks, exact approved byte limits,
5-second socket/connect timeouts, a 180-second download deadline and constrained
redirects. TLS is required. Disable environment proxies/TLS overrides; do not
fall back to an unsigned hash, other host, different version or weaker verifier.
Verify every ZIP entry before extraction: fixed reviewed members, bounds,
Windows aliases/ADS, traversal, encryption, case duplicates and links. Files are
created exclusively, flushed and fsynced. CRC/read failures are real failures.

Install rclone under the user's separate local Programs hierarchy. Probe the
private candidate's real PE/version/hash, persist commit intent, then rename the
directory without overwriting an existing destination. Re-probe before reporting
success. Record app-assisted external ownership; explicit user selection remains
a separate existing PreferencesService operation. Existing/manual/package-manager
installations block assisted installation and remain their owner's responsibility.

WinFsp uses the official MSI with full UI and normal UAC. Validate hash, MSI
format and WinVerifyTrust first. Trust uses chain revocation excluding the root;
the normal Windows Authenticode timestamp policy applies. Do not disable
revocation, accept expired untimestamped signatures or claim offline trust.
Bound native trust to 30 seconds in a no-GUI child; failure blocks execution.
Keep the MSI and its ancestors held against replacement through launch/wait.

An unelevated no-GUI launch helper initializes COM and calls ShellExecuteExW
`runas` for the absolute **system** msiexec with `/i <held-MSI> /norestart`.
It writes exact PID/creation time to the independent journal after launch and
waits at most 20 minutes. The parent bounds the entire UAC/helper operation to
1,210 seconds. Parent cancellation kills only its helper; it never terminates
Windows Installer. A detached/timed-out launch becomes unknown, not cancelled.
Once installation begins, the original installer owns Cancel and license review.
Only exit 0/3010 plus exact runtime re-detection establish success; 3010 retains
restart-required evidence. 1602 is actual installer cancellation. Unexpected
restart code 1641 and missing/changed runtime retain uncertainty.

Store nonsecret ownership and runs in a separate SQLite database with application
ID/schema version, synchronous transactions and one nonterminal operation. Keep
unknown operations and bound terminal history to 100 entries. Never migrate or
restore preferences/configurations as part of installation. After a crash,
reconcile exact rclone destination/hash or original MSI PID/creation/boot state;
do not repeat installation. A proven reboot and exact WinFsp runtime resolve an
unknown launch; confirmed absence after reboot resolves it as failure. Missing
authority preserves evidence and keeps new installation blocked.

Use native held ancestor/target handles throughout installation and cleanup.
Attribute-only directory handles do not block Windows renames; include
FILE_LIST_DIRECTORY. Cleanup accepts only this run's fixed UUID directories and
known leaves, deletes opened identities and refuses links/hardlinks/unknown files.
No recursive cleanup, committed-program deletion, shared WinFsp uninstall or PATH
modification is implemented.

## Consequences and evidence

Native literal English messages/German translations cover consent, progress,
errors, repair and restart. Native labels precede inputs; ordinary status is
wrapping native static text with selectable evidence available through Details,
and background updates never steal focus. Startup opens the selector only for an
absent choice or failed saved-executable revalidation; valid choices are checked
in the background. Missing WinFsp alone does not open it. The dialog remains
available through Tools; see [UI refinement](../UI_LAYOUT.md).
Byte counts are actual measurements, and an
unknown total stays unknown. MSI is an independently accessible external UI;
its acceptance must be checked directly, including UAC and license review.

Real HTTPS downloads, native trust, isolated rclone extraction/commit/probing,
native controls and windowed packaged helper validation ran. Full MSI/driver/
UAC/reboot and screen-reader acceptance require disposable Windows environments
and remain pending; see [validation](../PHASE2_VALIDATION.md).

Subsequent close-out: the user accepted accessibility and explicitly deferred
the disposable installer/UAC/reboot acceptance because no VM is available.
Both implementation phases are complete under that agreed scope; deferred tests
remain unverified. See [current completion](../PHASE1_2_COMPLETION.md).

Primary references: [rclone release signing](https://rclone.org/release_signing/),
[WinFsp reviewed release](https://github.com/winfsp/winfsp/releases/tag/v2.1),
[WinVerifyTrust](https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust),
[ShellExecuteExW](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexw),
[COM initialization](https://learn.microsoft.com/en-us/windows/win32/learnwin32/initializing-the-com-library),
[Windows Installer options](https://learn.microsoft.com/en-us/windows/win32/msi/standard-installer-command-line-options).
