# Phase status

## Current status — 2026-11-04

The user accepted Phase 10 on 2026-11-04. The ten-phase implementation is
complete under the agreed phase scope. Current work is general bug fixes and
preparation for the first beta test; no additional feature phase is authorized.
The project version is **1.0.0rc1**. Phase acceptance does not publish a release
or certify a later source revision or package.

The phases remain historical implementation records. Current checks and builds
use no phase validator or compatibility-registry resource. Record tested rclone
versions in the [compatibility notes](../compatibility/README.md), and associate
beta/release evidence with the actual source revision and artifact. New build and
portable manifests retain their own pending release acceptance.

## Implemented scope and evidence

These links identify the phase records, not fresh results for the current tree.
Each report retains its actual commands, artifact identities, failures, skips
and unrun scenarios. Historical pending-phase statements are superseded by the
recorded user decisions, without inventing individual manual test results.

| Phase | Implemented scope | Recorded evidence |
|---|---|---|
| 1 | Native application, localization and dependency discovery | [Phase 1](PHASE1_VALIDATION.md) |
| 2 | External dependency detection and existing-rclone selection | [Current scope](adr/0002-dependency-installation.md), [historical Phase 1–2 close-out](PHASE1_2_COMPLETION.md) |
| 3 | Existing configurations, optional protection and recovery | [Phase 3](PHASE3_VALIDATION.md) |
| 4 | Dynamic remote management | [Phase 4](PHASE4_VALIDATION.md) |
| 5 | Crypt, OAuth and dependent remotes | [Phase 5](PHASE5_VALIDATION.md) |
| 6 | Real mounting and safe unmounting | [Phase 6](PHASE6_VALIDATION.md) |
| 7 | Mount resilience and runtime reconciliation | [Phase 7](PHASE7_VALIDATION.md) |
| 8 | Desktop integration, login startup and portable packaging | [Phase 8](PHASE8_VALIDATION.md) |
| 9 | Transfers, previews and destructive-operation safety | [Phase 9](PHASE9_VALIDATION.md) |
| 10 | Scheduling, VFS diagnostics and portable upgrade preservation | [Phase 10](PHASE10_VALIDATION.md) |

The subsequently authorized [Bisync extension](BISYNC.md) is implemented in
transfer profiles and schedules. Dependency scope remains detection and explicit
selection; dependencies are installed and maintained outside btClone.

## Bug fixes and beta preparation

Use the [current verification instructions](TESTING.md) for bounded fixes and
for checks against the actual beta artifact. Keep automated results separate
from package, live-account, Windows login, clean-machine and manual
keyboard/screen-reader results. Existing acceptance does not turn an unrun
scenario into a passed check.

Obsolete dependency-journal compatibility has been removed, including its
adapter, models, test-fixture generator and exclusive tests. Normal dependency
discovery, saved-path validation and manual selection remain available. See the
[removal and verification](archive/2026-11-04-remove-installation-compatibility.md).

Unused development tooling, obsolete catalog entries and directory placeholders
are also removed; see the
[housekeeping verification](archive/2026-11-04-repository-housekeeping.md).

The [implementation plan](IMPLEMENTATION_PLAN.md) retains the product scope;
[ADRs](adr/README.md) record design decisions and [known limitations](KNOWN_LIMITATIONS.md)
describe current restrictions. No application behavior, credential policy,
accessibility requirement or runtime translation changes through this register.

## Historical records

The [phase and fix history through 2026-11-04](archive/PHASE_STATUS_THROUGH_2026-11-04.md)
preserves the former detailed register. The [verification archive](archive/README.md)
provides the corresponding command/result history and guidance for recording
new evidence. Keep this page as a current summary; add dated results to separate
reports and link them from the changelog instead of prepending another log here.
