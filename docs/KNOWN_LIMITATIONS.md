# Known limitations

## Current project status — 2026-11-04

The user accepted Phase 10. Current work is general bug fixes and preparation
for the first beta test. Historical verification notes below retain their dates
and do not reopen phase acceptance. Their test counts and package results do
not certify later source changes or a new beta artifact. Record build-specific
verification separately; see [phase status](PHASE_STATUS.md).

## Free drive-letter selection — 2026-11-01

- The manual-letter list is a current-session snapshot, refreshed on entry to
  manual mode or with Refresh drive letters. Another application can occupy a
  letter afterward; the existing mount preflight and reservations remain
  authoritative. A list entry does not reserve a drive.
- A saved letter that is currently occupied is omitted; choose another free
  letter or free the original letter and refresh before saving the profile.
- Automated native EN/DE checks do not replace physical NVDA/JAWS,
  scaling/high-contrast or fresh packaged-build acceptance for the new control.

## Bisync extension — 2026-11-01

- Bisync uses rclone's own algorithms and defaults. Read the
  [safety/usage guide](BISYNC.md) before initialization or resync; resync can
  restore deleted files and is never selected automatically by schedules.
- Rclone exposes no directional combined report for Bisync. Review uses a
  selectable sanitized upstream dry-run report; directional action counts/table
  rows remain unavailable. Report display can be shortened without limiting the
  operation. Dry-run skipped copies can lead to apparent proposed deletions.
- Private per-profile comparison state is separate from standalone rclone's
  default work directory. Standalone listings are not imported. State is
  preserved on profile deletion; interrupted jobs can retain rclone locks.
- Preflight observations do not exclude independent writers. Deliberately
  repointing an existing remote requires review of the actual underlying data
  and baseline before ordinary reuse, as in standalone rclone.
- This extension has focused real/native development evidence. The full gate,
  fresh package, physical NVDA/JAWS/scaling/high-contrast and live-account release
  acceptance have not been established for the new feature. Historical Phase 10
  package/coverage results below do not establish its acceptance.

## Scheduling, dependencies and portable deployment

[Phase 10 validation](PHASE10_VALIDATION.md) retains the 2026-10-27 full-gate and
portable-package evidence and the build acceptance procedure. The user accepted
the phase on 2026-11-04. The limitations below describe runtime behavior and
deployment requirements; earlier test counts are historical evidence.

- Schedules run only in the running application/tray, not after Exit or while
  Windows is logged out. No Windows Task Scheduler job or service is installed.
  A login trigger requires the existing startup registration and measured boot/
  logon identity. Missing identity disables that trigger and records an issue;
  normal supervision stays available.
- Time triggers coalesce missed periods. Daily nonexistent local times are
  skipped and repeated times use the first occurrence. Intervals use persisted
  UTC deadlines: a backward system-clock change can delay the next occurrence.
  Events have one coalescing pending slot per schedule and are skipped on restart.
- Automatic execution requires explicit **Run transfers automatically without
  confirmation** consent for the exact saved profile. COPY overwrites, MOVE and
  SYNC deletions then run without manual review, including while mounts run.
  Avoid concurrent edits to the same files; no lock excludes independent writers.
  Background validation, filters, backups and deletion limits remain effective.
  Old additions-only consent does not enable this broader option automatically.
  Changed/missing sources, profiles and credentials pause instead of retargeting
  or downgrading. A saved schedule can still be disabled without its source.
- VFS diagnostic APIs can be unavailable. Unknown is never evidence of an empty
  upload queue. Metadata forgetting is guarded and does not delete disk-cache
  contents or provide offline synchronization. Queue names stay out of logs.
- Dependencies are installed and maintained outside btClone. The application
  detects rclone/WinFsp and validates explicitly selected existing rclone
  executables; it offers no dependency download, installation, update, repair,
  rollback or elevation. Missing WinFsp blocks mounting only. Old binaries and
  installation evidence remain untouched; old installation databases are ignored.
- Portable upgrades use a new directory and preserve existing state/config/cache
  locations. Login registration needs explicit updating after a move. Windows
  credentials stay local to the same user/computer; retain existing passwords and
  generations for encrypted backups/recovery. The candidate is unsigned and is
  not an accepted/published first 1.0 release.
- Record packaged keyboard/NVDA, JAWS where available, German expansion,
  scaling/high contrast, actual login and clean-machine portable/dependency
  detection results against the tested artifact. Automated native checks do not
  establish those manual outcomes. Installer/UAC/driver-maintenance acceptance
  is outside product scope. See [the build acceptance procedure](PHASE10_VALIDATION.md#remaining-release-acceptance).

## Historical verification notes

Preview/transfer failures now open a selectable native dialog and their sanitized
history records are exempt from automatic pruning. History pages remain bounded
to 200 rows, but retained failures can grow the database over time. Existing
secret redaction and diagnostic limits still apply; raw unsafe/oversized output
is not archived. A failed/unavailable storage device cannot guarantee durable
retention. Previously discarded messages cannot be reconstructed. Fresh physical
NVDA/JAWS, scaling/high-contrast and package acceptance of the new dialogs and
paging buttons remain pending; see [Phase 9 evidence](PHASE9_VALIDATION.md).
The final focused run also returned one native successful-transfer focus failure
(no focused control); the earlier broader run passed the same case. Its trigger
is unresolved and the combined final quick gate is not green. Keep the strict
focus assertion and do not add production retries to mask it.

The user accepted Phase 8 desktop/login/tray integration on 2026-10-21.
The first release is version 1.0 only after completion and release acceptance
of Phase 10, including all ten phases. Earlier portable packages are development
artifacts. Retain the [recorded verification and manual release gates](PHASE8_VALIDATION.md)
for that final close-out; user phase acceptance does not invent unreported results.
The full run has one unresolved native SFTP temporary-directory cleanup failure;
isolated counterchecks pass but do not establish a green full gate. The corrected
portable candidate includes certifi 2026.10.19; earlier Phase 8 builds predate the
TLS trust-store fix and are superseded.
Windows may delay or disable startup independently. Moving the deployment requires
explicit re-registration. Login environment changes pause mounts; retained caches
require review. Hiding keeps this supervisor running; full Exit does not leave
mounts running. Portable deployment does not transfer Windows credentials.
Historical phase notes below retain their original dates and scope.

Phase 6 acceptance was confirmed by the user on 2026-10-18, superseding the
historical pending statements below. The user reported green Phase 7 NVDA and
acceptance tests on 2026-10-20; unreported scenario details are not inferred.
Phase 7 evidence and the subsequent focused readiness correction are recorded
in [its validation report](PHASE7_VALIDATION.md) and
[readiness evidence](MOUNT_READINESS_VALIDATION.md). Fresh manual/package
verification of that correction remains separate from the earlier acceptance.
Automatic recovery is an explicit saved per-profile choice, editable while
unmounted. It applies to regular mounts/confirmed resumes, with five attempts per
run, and never adopts an unknown process. Saving it does not mount a profile.
A manager restart preserves the choice but requires reviewed resume for interrupted
writes. The [preference revision](MOUNT_RECOVERY_PREFERENCE_VALIDATION.md) records
its current automated evidence separately from unrun package/manual checks.
Its full run returned one existing SFTP temporary-test-directory cleanup failure
(`Issue.CLEANUP`), despite both isolated counterchecks passing. The exact native
trigger remains unproven; the full gate is not green and no unconditional
next-phase acceptance is claimed. Protected deletion checks remain intact.
Backend write failures conservatively need user action because
safe RC counters do not distinguish every authentication/network failure. VFS
cache limits remain soft; free-space checks cannot prevent a concurrent external
writer from exhausting a volume. No cache is deleted or offline conflict-free
synchronization promised. Phase 8 desktop startup/tray remains outside this work.

## Historical Phase 6 evidence

The following dated evidence retains its original scope and pending statements;
the user-confirmed Phase 6 acceptance above supersedes those status statements.

The [recovery-identity correction](MOUNT_RECOVERY_IDENTITY_VALIDATION.md) addresses
the audit's orphaned-write/false-clean blocker (A3). Affected renames are blocked;
actual cache-path mismatches preserve their caches and recovery records. The
[user-directed policy revision](MOUNT_RCLONE_UPDATE_VALIDATION.md) removes
historical definition/token/executable gates and the missing-history gate for old
records. Supported revalidated rclone updates keep the regular recovery flow.
Previously orphaned files without markers still need investigation.
The [Activity correction](MOUNT_ACTIVITY_VALIDATION.md) resolves missing durable
background-failure events (A1). The
[start-failure correction](MOUNT_START_FAILURE_VALIDATION.md) resolves stale
operation/row state (A2), including inactive retained recovery and still-owned
processes. Log-write failures have a bounded 200-event in-memory retry buffer;
an unavailable disk cannot provide durability, and exiting loses unpersisted
events. Saturation reports a storage error and retains the latest unrecorded
state for retry; it cannot retain unlimited intermediate transitions.
The user confirmed green NVDA tests before this correction. Fresh packaged-mount/Explorer, JAWS, scaling/high
contrast and clean-machine evidence remains separate. Phase 6 acceptance is
pending until the remaining backend/package/manual evidence is complete. The
three reproduced audit defects are corrected. The current full quality gate
passes: 1,564 passed, one privileged-link skip, 94.67% overall coverage and every
required non-UI module at least 95%; all static, catalog and security gates passed.

The audit's historical gate returned two failures and one native-link skip.
The [full-gate follow-up](FULL_GATE_VALIDATION_2026-10-18.md) corrects F2 test
targeting and native fixture synchronization while preserving exact focus and
safety assertions. The SFTP connection snapshot-cleanup cases pass their focused
repeat and the full run; the original native cleanup cause remains unproven.
No production cleanup or ownership safeguard is weakened. Native symlink creation remains skipped with
Windows error 1314 in this unelevated environment.

Phase 6 mounts require unelevated Windows, external usable WinFsp and compatible
rclone. Normal unmount requires applications/files to be closed and measured
write-back/native-cache-handle checks; no atomic external-writer freeze is claimed.
Unknown, busy or oversized cache scans block stop. Every cache is preserved.
Forced/crashed/uncertain launches block profile reuse for recovery review. Automatic recovery/
retry/reboot reconciliation is Phase 7; login startup/tray is Phase 8. Manual
packaged Explorer/JAWS/scaling/high-contrast/clean-machine acceptance remains
separate. See [usage](MOUNTS.md) and [Phase 6 evidence](PHASE6_VALIDATION.md).

Remote-operation performance optimizations retain short-lived controllers and
fresh configuration readback. They do not provide a persistent controller pool or
coordination with independent configuration writers. Executable leases end when
the synchronous worker call returns; manual/package acceptance remains separate
from development performance measurements. See [the decision](adr/0004-dynamic-remotes.md).

Configuration and remote-list views now share one fresh worker result, including
the view returned after remote Save. This avoids duplicate reads; it is not a
cache or a promise that independent writers cannot change a delivered revision.
Later actions still revalidate source, credentials and file state. See
[shared-view verification](CONFIG_OVERVIEW_VALIDATION.md).

Each short-lived controller now reuses its own bounded HTTP client. This reduces
transport setup, not the required process starts, configuration reads or unlock
checks. A paired local workflow measurement improved by about 3.8%; the much
larger HTTP-only batch gain is not an end-to-end latency guarantee. See
[HTTP client verification](RCLONE_HTTP_CLIENT_VALIDATION.md).

Remote create/edit preparation reuses one source readback only inside its current
worker operation. It does not cache definitions between dialog steps or skip
candidate/Save readback. File identity/bytes, credentials and launch context remain
checked; independent writers still require coordination during publication.
See [source-read verification](REMOTE_SOURCE_SNAPSHOT_VALIDATION.md).

The [2026-10-15 phase audit](PHASE_AUDIT_2026-10-15.md) identified a trust defect
and inconsistent enforcement of the former Crypt policy. The wrapper-test trust
bypass (A1) is resolved with passing focused,
full-gate and fresh package evidence. Phase 4 retains its agreed acceptance scope. Unknown
wrapper tests are now refused before backend contact. See the
[correction evidence](WRAPPER_TRUST_VALIDATION.md). A2 described inconsistent
enforcement of an additional btClone policy, not incorrect rclone behavior. The
user clarified that rclone owns backend option semantics; Crypt content-risk
settings now require warning/consent rather than a blanket ban. See
[current verification](RCLONE_OPTION_AUTHORITY_VALIDATION.md). A successful RC
config update does not prove that all stored backend options will work; rclone
may reject malformed values only when the backend is opened.
Phase 5 subsequently reached agreed development-phase acceptance, including
user-confirmed live-account and NVDA results on 2026-10-16; see
[current phase status](PHASE_STATUS.md). Unrecorded release checks remain separate.
The audit's Phase 3 backend-name display defect (A3) is corrected: valid names
containing spaces, such as `google cloud storage`, are retained in Configuration
details. Invalid values remain hidden. See [verification](BACKEND_METADATA_VALIDATION.md).

Phases 1–2 are complete under the [agreed acceptance scope](PHASE1_2_COMPLETION.md).
The catalog-recovery defect is fixed. Accessibility was accepted by the user;
deeper testing and disposable Windows integration were explicitly deferred.

The compact installation layout and Phase 3 live tests/NVDA were accepted by
the user on 2026-10-13. Phase 4 NVDA was confirmed on 2026-10-14; Phase 5
live-account/NVDA acceptance followed on 2026-10-16. Earlier pending statements in
[Phase 5 evidence](PHASE5_VALIDATION.md) retain their historical context.

- User accessibility acceptance is recorded separately from agent verification.
  Detailed screen-reader/scaling/high-contrast results were not supplied; deeper
  regressions remain available in [the procedure](PHASE1_ACCESSIBILITY.md).
- Standalone smoke ran on this development Windows machine. A disposable clean
  machine with neither dependency and other Windows accounts has not been
  manually tested. The artifact is unsigned.
- The current package is PyInstaller Onedir; deploy the executable and complete
  `_internal` directory together. Builds require a fresh output root and refuse
  previous/incomplete destinations. Retained `build.incomplete` means the build
  must not be delivered. Phase 3's actual packaged credential/helper and
  configuration starts passed; fresh-login and manual release checks remain open.
- Verification and builds are run locally by hand. No hosted workflow is required;
  nothing was pushed or published.
- Discovery/version checks establish only Phase 1 capabilities. SHA-256 is a
  change detector, not verified release provenance. Configuration/RC behavior was
  tested in the final run with external rclone 1.75.2; protection commands are capability-checked.
  The [compatibility registry](../compatibility/README.md) records 1.75.1 for
  dependency checks and 1.75.2 for the complete Phase 4 integration baseline.
  Its minimum is an evidence baseline, not a runtime cutoff. Other versions and
  mount APIs have not received equivalent acceptance; runtime checks still apply.
  Phase 2 assisted artifacts additionally have reviewed
  release provenance; arbitrary discovered hashes remain change detectors.
  WinFsp presence is not a successful filesystem mount.
- State requires local NTFS, no reparse ancestors, and restricted current-user/
  SYSTEM permissions. Unsafe/corrupt state blocks startup with selectable recovery
  guidance; it is never reset silently. Preserve bytes and backups before manual
  recovery. Phase 3 automated/native recovery evidence is recorded separately
  from fresh-login, other-account and clean-machine acceptance.
- The labeled build-environment SBOM includes development tools; it does not
  imply that all listed tools ship in the standalone application.
- Bandit reports eight reviewed low-severity hints, with no
  medium/high finding. See the phase report for rationale.
- Phase 2 real WinFsp installation/UAC/license/cancel/rollback/reboot acceptance
  requires disposable Windows environments and was explicitly deferred by the
  user because no VM is available. Native trust and packaged helper verification
  do not prove actual driver installation. Revisit before release.
- Unknown MSI launches remain blocked until the original installer finishes and
  an observed Windows restart allows safe reconciliation. Missing boot/process
  evidence or changed/unreadable runtime keeps evidence and blocks repeat installs.
  An uncertain rclone commit resolves only when its exact destination/version/hash
  is established; conflicting external files are preserved for manual investigation.
- Network verification is intentionally strict: no environment proxies, alternate
  hosts, insecure TLS, trust-offline fallback or automatic source/version updates.
  Enterprise proxy-only environments may require manual dependency installation.
- Phase 3 and Phase 4 NVDA acceptance is recorded from the user. New Phase 5
  physical-keyboard NVDA/JAWS, scaling/high contrast, fresh login and clean-machine
  checks remain pending. Native link creation is unavailable on this host and
  skips explicitly. See [Phase 4 evidence](PHASE4_VALIDATION.md).
- The [security coverage follow-up](SECURITY_COVERAGE_VALIDATION.md) closes the
  earlier coverage debt: 92.51% overall, domain 100%, every non-UI module at
  least 95%, including the previously unmeasured native trust adapter. Exact
  thresholds and inventory are enforced by the local gate. Line coverage does
  not establish full branch, machine-crash or manual acceptance.
- Shared configuration mutations require a quiet window with other writers and
  readers stopped. Application locks cannot coordinate independent clients.
  Existing-file writes preserve permissions/link semantics but are not crash-
  atomic; backups and durable intent support explicit recovery after partial writes.
- Private import of values containing `RCLONE_CONFIG_DIR` is safely deferred
  because relocation changes its meaning. Direct use remains supported.
- Metadata/artifact operations are bounded (16 MiB config/SQLite, 100 identities/
  backups, 1000 generation/history records). Backup retention is explicit.
  History-cap exhaustion blocks writes for manual review; no automatic pruning.
- Credentials use the same user's local Windows vault. A referenced password must
  remain available for encrypted backups and external copies. No password transfer
  or automatic cross-account recovery is provided. Password recovery display is
  explicit; secure erasure of Python memory or old plaintext copies is not promised.
- Phase 5 implements Crypt and exact single-target crypt/alias/chunker graphs.
  Unknown wrappers/relationships, inline backends, cycles and missing targets
  conservatively block destructive changes and connection tests on affected
  dependency paths. Independent verified connections remain testable. OAuth is implemented through rclone;
  controlled peers prove integration, while live provider-account/refresh and
  browser-page accessibility acceptance remain unrun. Unknown upstream option help
  remains explicitly English. Read-only sources allow details/reload/testing.
- Connection tests use a same-mode isolated snapshot, preserve the original and
  discard snapshot token updates. Config-directory macro references are deferred
  because staging changes their meaning. Results apply only to their recorded
  revision/time. A successful directory listing is not mount or write authority.
  Completed tests clean their owned snapshots. A bound of 100 retained crash
  snapshot directories blocks further tests for explicit cleanup review.
- Schema-1 migration requires a verified private recovery copy. At most five
  retained migration copies are allowed; exhaustion requires explicit review.
  Config-scoped remote identities are bounded to 4,096 per configuration.
- Phases 6–10 remain not started. Mounting, tray, transfers and schedules are not
  offered. Phase 4 tests use disposable local protocol servers, not cloud accounts.

Missing/damaged catalogs fall back to English with a diagnostic and constitute
a release failure. Arbitrary upstream metadata translation is future scope.
