# Automatic mount configuration refresh — 2026-10-20

## Behavior and safety boundary

The user requested that rclone first refresh configuration conflicts and only
remaining problems require action, except where automatic handling is unsafe.
The implementation attempts read-only reconciliation before reporting a live
conflict. The confirmed source UUID, path, location context, protection, credential
reference, resolved target and permission classification must remain unchanged.
It never rewrites the config, switches sources or restarts a live mount.

Fresh rclone validation and authenticated `config/dump` from the owned process
must agree on the complete configuration, including unrelated fields that later
token saves must preserve. The latter causes rclone to check its
file storage for changes. It can retain old state after a failed reload, so RC
success alone is insufficient. The reviewed baseline is rclone v1.75.2's
[configuration RC implementation](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/rc.go)
and [file storage reload logic](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/configfile/configfile.go).
No unsupported global backend-reload API or unsafe `config/setpath` workaround is
invented. Existing backends and their immutable launch arguments stay in place.

A randomly keyed, process-local MAC covers all mounted-chain fields. Only valid
standard OAuth JSON access-token/expiry values may differ while its refresh grant,
token type and unknown fields remain stable. Client/account options, target paths,
Crypt keys and other mounted options stay pinned for this live comparison.
Unrelated remote edits and file formatting do not change mounted semantics.
Opaque/malformed tokens and rotated refresh grants require review. This is a
conservative live-read boundary, not a claim that tokens authenticate an account
merely by parsing. Actual remaining health/write failures are measured again and
remain actionable.

No raw credentials/definitions, MACs or MAC keys are persisted or shown. Evidence
expires with the owned process and is not checked for retained-write resumes,
manager restart or supported executable updates. There is no restored historical
definition/token/executable compatibility gate and no profile/database migration.
Plaintext readback never accesses the unlock store/helper.

An ordinary new mount may refresh its stale same-source binding and retry its
preflight once when no process or retained run exists. A reviewed retained resume,
configuration transaction or existing process is never replayed. Cancellation
stays effective. A failed live revision receives one attempt until the file
changes or the user explicitly retries. Successful reconciliation preserves
current-session authority and consumed attempts; it never creates authority or
replenishes the budget. Reactivation uses the last validated binding while the
process keeps its original launch context.

Public metadata is delivered before operation completion/error through the
existing serialized worker queue. Failed reads revoke GUI configuration readiness
instead of leaving stale rows actionable. Remaining conflicts lead to the native
English/German problem dialog, which explains why automatic refresh could not
resolve them. Existing response/time limits continue to apply. If a second
ordinary-start attempt encounters a new source failure, invalidate the earlier
successful view rather than leaving its now-stale rows actionable.

Temporary configuration unavailability clears stale remote rows and disables
their actions, while remembering only the selected config/remote UUIDs. Restore
selection after fresh same-source readback without changing keyboard focus.
Different/unknown source identities and removed/recreated remotes never inherit
the previous selection. Eight native transition cases and a complete real mount
workflow passed after correcting this selection regression.

After a failed live refresh, an external in-place edit may restore the exact
previous bytes and file identity. Revalidate that revision through both rclone
reads and republish ready metadata; do not treat the old matching observation
alone as success or regrant revoked automatic-recovery authority. Two regressions
first demonstrated the missing read/publication and exercise this recovery path.

## Verification

The main implementation is in `application/mount_configuration.py` (same-source
readback and publication), `domain/live_configuration.py` (session-only live
semantics), `application/mounts.py` and `application/mount_supervision.py` (bounded
start/live handling). `infrastructure/config_rc.py` shares response validation;
`infrastructure/mount_process.py` permits authenticated read-only config dumps.
`ui/remote_controller.py` preserves safe selection and `ui/mount_guidance.py`
provides the updated native English/German instructions. No dependency, schema or
configuration-format change is introduced.

The initial focused real/unit selection passed 115 cases, including all six
source/protection refresh cases and both ordinary-start refresh cases. Real
mounts retained the same PID, target, cache and immutable launch context, uploaded
the exact fixture payload, retained retry accounting and rejected changed mounted
options without terminating the process. The real fixtures use a local backend
with synthetic OAuth-shaped token fields, not production cloud credentials.
They prove real config-file/rclone/WinFsp reconciliation; they are not a live
Dropbox or provider token-rotation acceptance test.

The final-source quick selection initially passed **1,151 fast cases** and
**175 selected cases**, with two native focus failures in the twelve-case real
source/protection/language matrix (484.95s for the selected layer). One observed
no active application window; the other retained focus on the previous table
after a page/details transition. Their cause is not established. Both cases
passed unchanged together in isolation (**2 passed in 76.23s**), without focus
retries, activation tricks or weakened assertions. Repeating the identical
complete quick selection then passed **1,151 fast cases in 44.07s** and
**177 selected cases in 511.91s**, including the complete twelve-case real native
source/protection/language matrix, all eight real refresh/start cases and all
eight selection-recovery cases. Counts overlap. Ruff, format, Pyright (zero
errors/warnings), rclone policy, 558-message German catalog validation/compilation
and Bandit passed. This successful repeat does not establish the cause of the
earlier focus failures or replace physical keyboard/screen-reader acceptance.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_configuration_refresh.py tests/test_mount_native.py tests/test_remote_selection_native.py tests/test_remote_menu_native.py tests/test_mount_menu_native.py tests/test_mount_actions_native.py tests/test_mount_status.py
```

Logs are `target/mount-config-refresh-check-final-source-2026-10-20.log`,
`target/mount-config-refresh-focus-recheck-2026-10-20.log` and
`target/mount-config-refresh-check-recheck-2026-10-20.log`.
Standalone `uv run --locked bandit -r src -ll` also completed with zero medium/high
findings. Static checks, catalog validation/compilation and focused
native/integration evidence remain distinct from full coverage/dependency audit
and release/manual acceptance.

The subsequent exact-reversion correction adds two fast regressions and a real
plaintext in-place file restoration: the original observation is restored byte
for byte, both reads run again, readiness returns, the PID survives and revoked
replay authority stays revoked. Its final-source follow-up command is:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_configuration_unit.py tests/test_mount_configuration_refresh.py tests/test_mount_supervision.py tests/test_mount_live_retry.py tests/test_remote_selection_native.py
```

This final-source gate passed **1,153 fast cases in 44.49s** and **98 selected
cases in 134.93s** (overlapping counts), including all nine real refresh/start/
restoration cases, live-only retry, supervision, failure regressions and the eight
native selection transitions. Both previously failing unit regressions and the
real in-place restoration passed. Ruff, format, Pyright, rclone policy, catalog
validation/compilation and Bandit passed again. `git diff --check` also passed.
The log is `target/mount-config-refresh-restored-final-2026-10-20.log`.
The earlier complete native matrix remains separate evidence from this final
branch correction; its normal refresh path was unchanged.

The full unchanged gate, package rebuild, real Dropbox token refresh,
physical keyboard/NVDA/JAWS, reboot/suspend and full-cache-volume acceptance were
not rerun for this focused correction. Phase 7 retains its existing acceptance
limits; Phase 8 is not started.
