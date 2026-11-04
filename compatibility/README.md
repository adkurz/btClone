# External rclone compatibility notes

This page records tested external rclone versions and the scope of their evidence.
The development phases are complete. Their former JSON registry and validator
are retired; current checks and builds do not consume a compatibility registry.

## Recorded versions

| Actual version | Date | Recorded test scope | Evidence |
|---|---|---|---|
| 1.75.1 Windows amd64 | 2026-10-13 | Dependency discovery, executable architecture/version checks and historical isolated installer fixtures | [Original dependency evidence](../docs/PHASE2_VALIDATION.md) |
| 1.75.2 Windows amd64 | Through 2026-10-27 | Controlled configuration, recovery, remote/Crypt/OAuth-peer, mount, transfer, scheduling and VFS integration; source/protection matrices and historical package probes | [Configuration](../docs/PHASE3_VALIDATION.md), [remote/Crypt/OAuth](../docs/PHASE5_VALIDATION.md), [mounts](../docs/PHASE6_VALIDATION.md), [transfers](../docs/PHASE9_VALIDATION.md), [scheduling/VFS/package](../docs/PHASE10_VALIDATION.md) |

These are dated results for the tested source and artifacts. They do not certify
later changes or a new beta build. Installer/update/rollback results in older
reports are historical; current dependency scope is detection and selection only.
The executable's actual version is authoritative even if its directory name
contains a different version. Record new test versions with the source revision,
actual date, test scope, failures/skips and artifact identity.

On 2026-11-04, rclone 1.75.2 additionally passed standalone packaged scheduling
in all six source/protection pairs during the validator cleanup. Fresh package
construction and inventory verification passed; the complete package smoke
remains open after a transfer-menu readiness timeout. See the
[scoped results](../docs/archive/2026-11-04-retire-phase-validator.md).

## Runtime and release checks

The recorded 1.75.2 baseline is a tested version, not an inferred upstream minimum
or a numeric runtime cutoff. Selected executables still require real file,
architecture, identity and bounded version checks, followed by the requested
operation's capability and protection prerequisites. Tested versions do not
bypass those checks; older, newer or unlisted versions are not automatically
rejected. No executable is silently replaced, updated or downgraded.

Controlled OAuth peers do not establish live-provider token refresh. Missing
privileged symlink, physical screen-reader, actual Windows login and clean-machine
results remain unrun where their reports say so. Phase 10 acceptance on
2026-11-04 does not supply individual unreported scenario results or release a
specific package. See [current limitations](../docs/KNOWN_LIMITATIONS.md).

Beta/release checks belong to the actual source revision and artifact. Follow
[current verification](../docs/TESTING.md); retain its build manifest, complete
portable file inventory, ZIP checksum and actual smoke/manual results. New builds
start with pending release acceptance, independently of the completed phases.
Packages do not ship the retired registry. The complete portable inventory still
covers every shipped file, including the build manifest, SBOM and notices; this
integrity check is not a publisher signature or proof of acceptance.

## Historical records

The [retired JSON snapshot](../docs/archive/rclone-compatibility-through-2026-11-04.json)
preserves the former version/capability/phase claims without driving any current
code. The [original registry correction](../docs/COMPATIBILITY_VALIDATION.md) and
[phase/build separation](../docs/archive/2026-11-04-phase-build-acceptance.md)
retain their original evidence. See [validator retirement](../docs/archive/2026-11-04-retire-phase-validator.md)
for this cleanup and its verification.
