# 0001: Native runtime and bounded external dependency discovery

Date: 2026-10-13.

## Context

The checkout was structural preparation only. It needed working persisted
preferences, real discovery, localization, activation and standalone proof.
Historical private-config/bundled-rclone designs do not apply.

## Decision

Use wxPython 4.3.2 on CPython 3.15.2 Windows x64 and the exact uv lock, following
the user's runtime update request on 2026-10-15 and stable-dependency refresh
on 2026-10-26. The latter advances the 3.15.0 pin to the 3.15.2 security release;
wxPython 4.3.2 remains current. This supersedes the original
CPython 3.14.7/wxPython 4.3.1 baseline.

Keep domain/application interfaces typed; use one serialized worker and a bounded
GUI delivery queue. No configurable thread pool or framework is needed.
The 2026-11-08 correction in ADR 0008 permits one bounded Activity-only daemon
writer so a stalled log write cannot prevent delivery of a completed operation.

Store only nonsecret preferences and validation metadata in SQLite schema v1.
New state directories receive protected current-user/SYSTEM permissions at
creation. Inspect existing directories without rewriting permissions; reject
unsafe paths, linked database leaves, oversized/corrupt/foreign/future state.
Connections close even when PRAGMA setup fails. Writes use revision CAS. Initial
schema creation is transactional; no existing-version migration is implemented.
Future schema upgrades must back up first and preserve failed migration evidence.
Recovery never overwrites damaged state silently.

Use a mutex scoped to user SID, interactive session and state directory. Activate
through an ACL-protected pipe rejecting remote clients and accepting only ACTIVATE.
Include the session in both object names: Local mutexes and desktop activation
cannot cross interactive sessions. Keep handles owned until shutdown; no stale
lock files/tokens need deletion. Cancel overlapped I/O in its issuing thread.

Probe local external executables through PE headers and `rclone version`, never
a shell. Hold a handle denying writes/deletion through validation and launch.
Version, SHA-256 and file identity are change metadata, not authenticity proof.
PATH and bounded Windows uninstall records only suggest candidates; the user
explicitly selects one. Revalidate the exact choice on restart without fallback.
Exclude inherited password/RC/backend/debug overrides from version probes. Use
PeekNamedPipe to read only available output: inherited handles cannot strand a
blocking reader thread after the direct child exits. Bound output/time/cancellation.

Inspect WinFsp registry views and its actual local x64 runtime PE/version,
supporting the legitimate SxS bin link. Do not load a DLL into the manager.
Installed presence is distinct from mount usability.

Use Babel PO/POT as the translation sources, compiling MO at preparation/build.
Discover compiled application and rclone catalogs relative to the package.
Preferences list both domains' languages by their own names and identify
rclone-only languages. Each domain prefers the selected locale, then its parent
and English. Missing or damaged required application resources produce a
diagnostic. Persist language keys and apply at the user's next launch. Narrow local pywin32 stubs correct factory/handle/bytes declaration gaps;
strict checking stays enabled. Real tests verify those adapter boundaries.

Package with locked PyInstaller 6.22.3 in explicit Onedir mode, with a windowed
Windows x64 bootloader, no UPX and no elevation. Preserve the `_internal` layout
for wx/Babel/pywin32 resources, and include the Windows keyring backend/metadata
without initializing it at application startup. Explicitly exclude the upstream
hook's null/chained/non-Windows alternatives. Use fresh output roots and
isolated smoke state; retain failed builds with `build.incomplete`. The runtime
ZIP is allowed only at `_internal/base_library.zip`; external dependencies,
settings/configs and test payloads remain forbidden. PyInstaller uses its
prebuilt bootloader. Verify the packaged credential helper separately.

Before smoke testing, trim the fresh onedir payload to Babel data for the
shipped catalog languages and their CLDR parents, and wx catalogs for those
languages. Remove wx development files and data for unused sample tools.
Retain the wx native libraries, license files and the full IANA time-zone data.
In-place upgrades may retain resource files shipped by older installers.

Wrap the checked onedir payload in an Inno Setup 7 executable by default. The
installer follows the former btText per-user setup at commit `8b704e9`, with
English and German wizard resources and shortcuts. Setup and Uninstall use
Inno Setup's Modern Dynamic style to follow the Windows app theme at startup
and use native styling in high contrast. Packaged GUI instances
hold a session-local mutex for their process lifetime. Setup and Uninstall
check it so the user can finish the normal Exit workflow before files change.
Same-user global presence markers prevent the data-removal helper from running
alongside the application in another Windows session. The helper executes only
after affirmative uninstall consent. It opens the existing inventories without
migrating them and removes only their validated credential references.
The build uses an existing ISCC with solid LZMA2 ultra compression and stages
the compiled installer on the output volume before replacement. Portable ZIP
builds are temporarily disabled.
See [Inno Setup AppMutex](https://jrsoftware.org/ishelp/topic_setup_appmutex.htm).

PyInstaller's Windows bootloader uses `SetDllDirectoryW`, which children inherit.
Before workers start, register bundled DLL lookup through `AddDllDirectory` for
the manager's process lifetime and reset `SetDllDirectoryW(NULL)`. Source runs
leave loader state unchanged. This keeps external programs on system DLL lookup
without a process-wide reset/restore race during individual launches. Native
registration/reset failures block startup with the existing translated error.
See [upstream external-program guidance](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#launching-external-programs-from-the-frozen-application).

## Type-checker update — 2026-11-03

The user requested replacing Pyright and its Node.js dependency with mypy.
Use locked mypy 2.4.1 with `strict = true`, Python 3.15, Windows and the existing
local pywin32 stubs. Keep the same domain/application/infrastructure scope in
both quick and full local gates. Real mypy subprocess regressions verify target
configuration and valid and invalid local Windows stubs. Following the user's
test review, omit regressions for upstream mypy's standard annotation and return
type diagnostics. Strict checking of production code remains unchanged. Do not
suppress error classes or ignore imports to make the migration pass. Historical
Pyright results remain dated evidence; current verification uses mypy.

## Alternatives and consequences

Bundling, guessed config locations, automatic executable switching, credential
probes on startup and arbitrary exception logging conflict with the plan.
Filesystem checks prevent unintended storage/links; they do not claim defense
against a malicious process already running as the same Windows user. External
updates may briefly find an executable busy during a probe; installations are
never modified. See ADR 0003 for sensitive-artifact storage.

Development, quality checks and Windows builds are performed locally through
manually invoked documented commands. No hosted workflow is required.
Smoke/state-directory flags are documented isolated
verification options; ordinary startup requires no fixtures/hidden-state edits.

## Activation deadline correction — 2026-11-01

CallNamedPipe's timeout bounds pipe availability, not the response transaction.
Use an overlapped client handle and one TransactNamedPipe operation under a
shared three-second monotonic deadline. Cancel pending I/O in its issuing thread
and allow at most one second for observed cancellation before native cleanup.
If cancellation completion is delayed, retain at most one native request and
its buffers; reject new exchanges until its completion is observed. No blocking
client reader or additional worker is introduced. Only the exact
complete OK response authorizes successful activation; existing translated
activation errors and the same-user/session/state-root namespace remain intact.

pywin32 ConnectNamedPipe returns ERROR_PIPE_CONNECTED if the client connected
before the server's call. Treat this and synchronous success as connected;
wait on the OVERLAPPED event only for a pending connection. The already-connected
case does not signal that event. Real deterministic early-connect and stalled
response tests supplement the ordinary startup/activation tests.

## Verification

Follow [Testing](../TESTING.md) for current SQLite, dependency, activation,
native-control and standalone verification.
