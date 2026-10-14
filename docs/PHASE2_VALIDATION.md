# Phase 2 validation

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Date: 2026-10-13. **Phase 2 complete under the agreed acceptance scope.**
The user accepted accessibility and explicitly deferred disposable Windows
installation acceptance; see [completion](PHASE1_2_COMPLETION.md).
The original implementation evidence below is retained as an accurate snapshot.
Windows 11 build 26300, CPython 3.14.7 x64, wxPython 4.3.1,
PyInstaller 6.22.3 and the unchanged locked environment were used.
Existing manual rclone 1.75.1 and WinFsp 2.1.25156.0 were preserved.
No production configuration, credential, mount or cloud account was accessed.
No WinFsp installer was executed on the development host.

## Delivered scope

The production entry point composes actual download, archive, Windows trust,
MSI/elevation, separate-program installation and durable recovery adapters.
Dependencies includes explicit native Install offers, Not now, existing-file
browsing/selection, Check again, official instructions, real byte/stage progress,
download cancellation and selectable recovery/restart text. Every production
enabled action has a real implementation; test-only adapters remain in tests.

Domain installation models, the application service and focused infrastructure
modules keep wx separate from filesystem/network/native operations. All work is
serialized on the existing worker; a bounded mailbox delivers GUI updates.
Only MSI is elevated. No dependency is bundled, automatically updated, silently
selected, removed or installed on startup. The global PATH and existing settings
are unchanged. See [ADR 0002](adr/0002-dependency-installation.md) for policies.

## Reviewed sources and actual network evidence

Rclone 1.75.1 Windows AMD64 ZIP: 31,488,864 bytes,
SHA-256 `200eb602c126d82aa38b51e0f6b9ae837473ff99b51278d3f6f837574c494d6e`.
The isolated GPG review of official `SHA256SUMS` reported GOODSIG/VALIDSIG
with fingerprint `FBF737ECE9F8AB18604BD2AC93935E02FF3B54FA`, checked against
[official signing instructions](https://rclone.org/release_signing/).
The official key source is `https://rclone.org/KEYS`. The reviewed six-member
archive includes the actual x64 executable and upstream documents. GPG's missing
local Web-of-Trust warning was distinguished from signature/fingerprint evidence;
no signature verification flags were weakened.

WinFsp 2.1.25156 MSI: 2,191,360 bytes,
SHA-256 `073a70e00f77423e34bed98b86e600def93393ba5822204fac57a29324db9f7a`.
The hash matches the [official release](https://github.com/winfsp/winfsp/releases/tag/v2.1).
Actual Windows trust returned status 0 / publisher `NAVIMATICS LLC` and leaf
certificate SHA-256 `545e185ed36cbfd7b3a3cc1dd589f52ec14c67c07fe7507c67fc4cca1a1abe4b`.

Executed `uv run --locked python scripts/verify_dependency_sources.py
--download-dir target/phase2-reviewed-final`. The real runtime HTTP adapter
downloaded both artifacts, following only approved HTTPS destinations. Measured
completed/total byte counts matched the above sizes. Hash and native MSI trust
checks passed. Evidence/cache: `target/phase2-reviewed-final/evidence.json`.
This script downloads/verifies; it never executes an installer.

## Automated and real integration

Executed the documented locked quality gate:

```powershell
uv run --locked python scripts/check.py
```

Ruff lint/format, strict Pyright, Babel extraction/coverage/placeholder/plural/
fuzzy validation, MO compilation, pytest, Bandit and dependency audit passed.
Final suite: **163 passed**. German catalog: **114 complete validated messages**.
Bandit: zero medium/high findings; three reviewed low subprocess hints concern
the absolute-executable/no-shell process adapter and subprocess imports used
for argument quoting. pip-audit found no known dependency vulnerabilities.

Coverage includes malformed source manifests, redirects/offline/byte limits,
hash mismatch, unsafe ZIPs/links/duplicates, exclusive destinations, real private
SQLite, serialized runs, settings-byte preservation, cancellation/failure cleanup,
held file/directory identities and hardlink rejection. A native regression proved
that FILE_LIST_DIRECTORY is needed to prevent directory replacement.

Real isolated rclone tests extracted the reviewed ZIP, checked PE/version/hash,
committed a separate program directory, verified discovery after reopening the
journal and recovered a post-commit metadata failure without overwrite/reinstall.
The native German consent → worker installation → verified row → explicit
selection → settings reload path also passed. Only host-absence discovery and
cached delivery are test fixtures in those tests; extraction/process/storage/UI
remain actual code. Real network delivery is independently verified above.

Read-only actual Windows trust accepted the official MSI and rejected an unsigned
fixture. Native CIM boot observations were stable. COM initialize/uninitialize
worked in an isolated process. MSI API fixtures verify full UI, exact system
executable/quoted path, UAC rejection, PID/creation journaling, handle closure,
exit-code/restart handling and refusal to terminate an unrelated/external installer.
These fixtures do **not** establish actual MSI installation acceptance.

## Packaging

Executed:

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/phase2-verified
uv build --no-sources
```

The fresh onedir artifact passed runtime/German/resource/source-manifest checks,
forbidden external-payload scanning and actual English/German starts from another
working directory. Manifest, license notices and labeled environment SBOM are
included. Keep the complete `<historical-delivery>` directory.
`dist/phase2-verified/package-evidence.json` records both successful language runs.

The actual windowed packaged `--verify-installer` helper returned the same valid
native publisher/certificate result over its inherited pipe without GUI. The
packaged launch helper rejected malformed intent before creating state or
starting MSI. Wheel/sdist include compiled German and reviewed source resources;
neither contains an external executable/MSI/archive or runtime database.
The executable is x64/asInvoker, with SHA-256
`b92f9401463149e723f827c7a2a33bba29c5c5c92b8f1e566365821fb86d3f8c`.
The artifact is unsigned development output, not an accepted release.

## Recovery and unrun acceptance

Ordinary users need no fixtures or hidden-state edits. If downloads fail or are
cancelled, retry/choose an existing executable/Not now. If MSI has started, use
its own Cancel and review its message. If the application closes while MSI/UAC
is pending, preserve the journal/staging, finish the original installer and use
Check again. An observed Windows restart can resolve lost exit/restart evidence.
Never erase the journal to force a repeated installation. Changed/unreadable
destinations or missing process/boot evidence stay unresolved and preserved.

Originally not run, subsequently deferred by the user: disposable clean Windows missing-dependency installation of WinFsp,
actual UAC approval/decline, license/installer keyboard and speech acceptance,
real MSI cancellation/rollback/reboot, full packaged rclone installation on a
clean machine, NVDA/JAWS, and 100/150/200% scaling/high contrast.
Accessibility has since been accepted by the user; detailed later regression
and deferred installer checks are in [the procedure](PHASE2_ACCESSIBILITY.md).
No Git remote exists; nothing was committed, pushed, tagged or released.
