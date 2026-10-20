# Mount readiness recovery correction — 2026-10-20

Scope: the Phase 7 audit's responsive-RC/missing-filesystem defect only. Phase 8
is not started. The user reports green Phase 7 NVDA and acceptance tests before
this correction; no unreported manual scenarios or fresh correction acceptance
are inferred from that report.

## Behavior

`MountService.inspect` previously returned an issue-free Degraded observation
when its RC reads succeeded but the filesystem probe failed. `MountSupervisor`
therefore neither scheduled bounded health checks nor charged attempts, and
could erase an unresolved timeout as if health had been verified.

The observation now carries the existing `MOUNT_START` verification issue. With
explicit current-session automatic authority, this enters the existing five-step
backoff/jitter policy and reaches Needs user action when exhausted. The live owned
process is never restarted or terminated to repair readiness. Without automatic
authority, the measured fault remains reviewable without scheduling recovery.
Persisted health faults/deadlines clear only on verified readiness without a
current health issue. Healthy measurements do not replenish attempts. Explicit
live-health retry/reset remains available, without granting process replay.

Process handles, target/cache reservations, retained launch records, write-back
and native cache-handle safeguards, source/protection choices and credential
generations are preserved. There is no migration or dependency change. Existing
English/German error text, Details, textual states and retry counts are reused;
no new UI strings, controls, focus changes or password announcements are added.

## Regression evidence

Nine new service/store tests failed before the fix, reproducing the original
issue. After the correction, the new unit cases and existing supervision/boundary
selection passed **100 cases in 7.64s**:

```powershell
uv run --locked pytest -q --no-cov tests/test_mount_readiness.py tests/test_mount_supervision.py tests/test_mount_boundaries.py
```

The new regressions cover monotonic versus UTC timing, five-attempt exhaustion,
preserved timeout/RC/verification faults, recovery without budget replenishment,
manual reset, absent current-session authority and retained cache bytes. They
exercise the production service, RC counter parser and SQLite store, with a fake
process and clock confined to tests.

The additional real-mount matrix covers all three configuration sources and both
protection modes, using disposable local backends, real rclone/WinFsp/RC and exact
queued payloads. Only the filesystem-readiness probe is fault-injected. The same
owned process and retained launch survive exhaustion; explicit health reset is
required after restoring the probe, and exact backend bytes plus verified normal
stop establish recovery. The plaintext fixture retains its fail-on-keyring guard.
The real matrix advances only its own monotonic retry deadlines to exercise the
budget promptly; deterministic policy cases prove the actual backoff/timing
boundaries separately. No production timing or retry limit is changed.

The initial broader quick run passed static/catalog checks and **957 fast cases**,
then returned **143 passed, six failed in 197.11s** for the focused selection.
All six failures were in the new real-mount cases: their assumption that the RC
observation flag stayed true was invalid for local backends rejecting optional
`vfs/poll-interval`. The corrected tests require real VFS counters and a successful
authenticated `core/version` response instead; no production code or existing
assertions changed for this correction. Historical diagnostic log:
`target/phase7-readiness-quick-host-2026-10-20.log`.

| Final check | Actual result |
|---|---|
| `uv run --locked pytest -q --no-cov tests/test_mount_readiness.py` | **15 passed in 134.37s**; all nine service/store cases and six real source/protection cases. `target/phase7-readiness-focused-host-2026-10-20.log`. |
| Quick gate plus recovery/workload boundaries | **957 fast cases passed in 35.58s**, followed by **70 selected cases in 1.75s** (overlapping counts). Ruff/format (318 files), strict Pyright (zero errors/warnings), rclone policy, 531-message German catalog validation/compilation and Bandit (zero medium/high; 12 low) passed. `target/phase7-readiness-final-quick-host-2026-10-20.log`. |
| `uv run --locked python scripts/check.py` | **Passed, exit 0: 1,712 passed, one native-link skip in 6,197.69s (1:43:17)**. Whole-source coverage **7,680/8,091 (94.92%)**, every required non-UI module >=95%. Ruff/format (318 files), strict Pyright, rclone policy, 531-message German catalogs/compilation, Bandit (zero medium/high; 12 low) and dependency audit (no known vulnerabilities; editable btclone skipped) passed. `target/phase7-readiness-full-host-2026-10-20.log`, `target/coverage.json` and `coverage.xml`. Production and test sources remained unchanged throughout; only evidence documentation changed while the run was active. |
| `git diff --check` | Passed. |

The exact final quick command is:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_supervision.py tests/test_mount_maintenance.py tests/test_mount_maintenance_consent.py tests/test_mount_live_retry.py tests/test_mount_exit_safety.py
```

The sandbox's uv interpreter-cache permission failure is environmental; the
completed verification above uses host-side execution and isolated test resources.

## Acceptance boundaries

This correction does not rebuild the portable package or independently rerun
physical NVDA/JAWS, scaling/high contrast, Windows reboot/suspend, a real missing
WinFsp volume or a disposable full-cache-volume scenario. Injected readiness loss
is not physical volume-loss acceptance. The historical privileged-link skip and
earlier package evidence remain separately scoped in [Phase 7 verification](PHASE7_VALIDATION.md).
