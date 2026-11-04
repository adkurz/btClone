# External rclone compatibility evidence

The current registry includes the measured Phase 10 controlled-fixture scope:
real transfers/schedules, VFS queue/cache/capability reads and both-mode side-by-side
1.75.1 to 1.75.2 maintenance/rollback. See [Phase 10 results](../docs/PHASE10_VALIDATION.md).
This supersedes older pending-implementation statements below. Final packaged
physical accessibility, actual login and clean-machine release acceptance remain
separate. The proven full controlled baseline is still 1.75.2, without imposing
a numeric runtime cutoff or bypassing operation/executable checks.

Current correction and actual local/package results:
[validation report](../docs/COMPATIBILITY_VALIDATION.md).
Phase 5 extends that historical baseline with real Crypt content, dependency
transactions and controlled OAuth peers; see [Phase 5 evidence](../docs/PHASE5_VALIDATION.md).

`rclone.json` is the versioned evidence registry for Windows amd64, not a bundled
executable lock or permission to launch an arbitrary binary. Schema 3 distinguishes
the globally recorded capability scope from each version's actual evidence.

## Phase decisions and build release acceptance

`phase_acceptance` records the project's phase decision independently of rclone
versions: phase number, `pending` or `accepted` status and, for an accepted phase,
the decision date and repository-relative evidence. Phase 10 was accepted by the
user on 2026-11-04. A pending phase has no acceptance date or acceptance evidence.
Per-version records retain their actual integration dates, capabilities and
evidence; they do not declare phase or build acceptance.

`release_checks_pending` records scenarios without established release evidence.
It may be empty after those checks have been recorded. Neither an empty list nor
an accepted phase approves a concrete build. New `build-manifest.json` and
`release-manifest.json` files continue to record release acceptance as `pending`;
the actual artifact needs its own checks and release decision. Historical policy
snapshots and manifests remain unchanged. Schema 2 snapshots describe their dated
scope; the current validator requires schema 3 for new policy checks and builds.

See [project status](../docs/PHASE_STATUS.md) and
[verification of this separation](../docs/archive/2026-11-04-phase-build-acceptance.md).

| Actual version | Recorded integration scope | Evidence |
|---|---|---|
| 1.75.1 | Dependency discovery/PE/version checks and isolated assisted installation | [Phase 1](../docs/PHASE1_VALIDATION.md), [Phase 2](../docs/PHASE2_VALIDATION.md) |
| 1.75.2 | Controlled integration through Phase 10: configurations, remote/OAuth-peer/Crypt workflows, mounts, reviewed transfers, schedules, VFS diagnostics and side-by-side maintenance | [Current Phase 10](../docs/PHASE10_VALIDATION.md), retained Phase 3–9 evidence in the registry |

`minimum_api_version = "1.75.2"` means the lowest **recorded and fully verified
Phase 10 controlled-fixture baseline**. It does not identify the first upstream release implementing
these APIs or impose a numeric runtime cutoff. Versions below, above or absent
from the registry still require the existing executable/operation checks. A
tested version never bypasses those checks. No selected executable is silently
replaced, updated or downgraded. Historical installer artifact reviews retain
their dated evidence. The older-rclone test ZIP has separate pinned metadata
in `tests/rclone_archive.py`; it is not an application resource or installation
offer. See [current fixture prerequisites](../docs/TESTING.md#real-integration-and-packaging).

The version returned by the real executable is authoritative. The Phase 3 host's
installation directory contains `1.75.1` in its name, but the final process and
package evidence report **1.75.2**. Inspecting versioned 1.75.1 API source does not
establish the complete Phase 3 integration matrix for that binary.

Phase 3 evidence covers default, explicit and optional private sources and both
plaintext/encrypted protection. Plaintext needs no unlock credential/helper.
Phase 4 additionally records dynamic provider-driven forms/continuations/CRUD
and real local/WebDAV/FTP/SFTP password/key fixtures across all source/protection
modes. The user accepted Phase 4 NVDA behavior on 2026-10-14. Phase 5 proves real
Crypt local/WebDAV content and OAuth exchanges with controlled test peers, with
separate source/protection, cancellation and recovery evidence. Live provider-account
OAuth refresh and final packaged physical accessibility, login and clean-machine
release acceptance remain separate from controlled-fixture proof; the registry
does not close those release gates. Later mount/transfer/schedule evidence is
included in the current scope above. The separate
[security coverage follow-up](../docs/SECURITY_COVERAGE_VALIDATION.md) meets and
enforces the 95% per-module target without changing the runtime version policy.

## Local validation and delivery

```powershell
uv run --locked python scripts/rclone_policy.py
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir dist/compatibility-next
```

The policy validator checks schema/scope, contradictory capability sets, numeric
baseline ordering, per-version source/protection evidence, phase decisions,
the independent release checklist and
repository-relative evidence files. It checks the consistency of recorded claims;
it does **not** execute the linked tests or infer that a file's existence proves
acceptance. Real execution, actual versions and results must be recorded in the
linked validation reports before adding a version or broadening its scope.

New Onedir builds contain an unchanged `compatibility/rclone.json` snapshot and
its SHA-256 reference in `build-manifest.json`. Package checks reject missing,
malformed or manifest-mismatched policy snapshots while preserving their bytes.
Completed delivery and `--check-only` also require the build manifest itself;
resource checks before manifest creation are limited to build assembly.
The hash detects an inconsistent snapshot; it is not a signed authenticity chain.
Packaged evidence paths refer to the source repository and do not require a source
checkout on the user's machine. Existing packages are retained as historical
artifacts; they are not rewritten to make their evidence current.

When updating the registry, retain the version-specific scope and cite actual
source/integration/package reports. Extend schema validation deliberately if a
later phase changes the capability set. Do not relabel future features or manual
gates as verified merely because current mocks, probes or package checks pass.
