# 0007: Bounded mount recovery and coordinated configuration maintenance

### Current recovery policy

A new run uses the selected configuration and existing cache. Enabled logon
mounts and automatic recovery use that same launch path. Live reload updates
the public configuration view. Process health and upload evidence come from
the existing child. [ADR 0003](0003-configurations-and-recovery.md) defines current
source and protection handling. The configuration-readback comparison and
approval conditions in the earlier recovery policy below are superseded.
Explicit restore and protection conversion still coordinate workload shutdown.

User-directed refresh revision (2026-10-20): before reporting a live configuration
conflict, attempt a bounded read-only reconciliation. A fresh rclone controller
validates the same approved source; the owned mount's authenticated `config/dump`
must return the same complete configuration, including unrelated fields that a
later token save must preserve. Both config readbacks use the shared 256 MiB
configuration response bound. Mount status and VFS responses retain the
1 MiB bound. Matching rclone reads and
unchanged mounted settings permit token renewal without remounting. Unknown or
unsafe changes remain actionable. The previous UI-only correction below is
historical; its instructions now describe failures that remain after this attempt.

An in-memory, randomly keyed MAC covers only the currently mounted dependency
chain, allowing standard OAuth JSON access-token/expiry changes while preserving
the refresh grant, token type, client/account options and all other fields. No
raw definitions, MACs or keys enter persistence, diagnostics or UI. Opaque tokens,
changed refresh grants (including rotation), mounted options/Crypt keys and source,
context, protection or permission changes require review. This session evidence
is discarded with the process and is never a retained-cache/restart/executable
compatibility gate. Rclone remains authoritative for reviewed retained recovery.

Attempt once per failed observed revision; explicit live retry can request a new
read. A successful read updates public configuration metadata and existing
current-run recovery authority without changing launch arguments, granting new
authority, replenishing retry accounting or stopping the mount. Re-read actual
health/write counters afterward. Unexpected failures revoke replay immediately
and retain the original safe exception path. Ordinary starts can refresh once
before retrying, only when no process or retained launch exists. Cancellation,
configuration transactions and reviewed retained-write resumes are not replayed.

Focused UI correction (2026-10-20): **Resolve problem** exposes native,
selectable English/German instructions and routes to the existing guarded
workflows. A live configuration conflict can follow an ordinary OAuth token
refresh; the safe diagnostic does not identify the writer or imply expired
authorization. Status/reload does not replace the immutable live launch context.
The instructions describe safe unmount, configuration review and a fresh mount,
and explain the explicit force-stop/retained-write path when failed uploads
prevent quiescence needed for reauthorization. No automatic approval of token changes, process termination, source rebinding or cache cleanup is added.

Date: 2026-10-18. Use [Testing](../TESTING.md) for verification.

Recovery builds on
owned foreground processes, immutable launch contexts, retained run records,
native target/cache reservations and explicit interrupted-write review.

## Desired state and recovery authority

A supplementary `recovery` table in the private mount database stores desired
state, current run's automatic policy, attempts consumed, next UTC deadline and a safe issue
code. It references profile UUIDs with foreign keys. Existing v1/v2 profile/run
and optional cache observations retain their format and authority. The additive
table requires no rewriting of profiles, settings or retained launch history.
Malformed values fail closed. No password, RC token, PID or configuration dump
is stored here.

User-directed revision (2026-10-20): `MountProfile.automatic_recovery` stores the
durable opt-in separately from current-run policy/authority. Missing JSON fields
default to false without rewriting legacy profiles or promoting old session
flags into durable consent. A dedicated write transaction reads the current
validated profile and updates only this field with SQL UPDATE, preserving all
other settings and launch/policy rows. It is permitted for active and retained
profiles. Retained launches block general profile edits and ordinary removal.
Explicit emergency removal of an inactive profile revokes replay and abandons
the run and its recovery policy together, as described in [ADR 0006](0006-real-mounts.md).

An unreadable/full/corrupt policy store revokes in-memory automatic authority and
publishes Needs user action with unknown write-back/readiness, retaining the owned
process handle. It never leaves previously sampled zero counters actionable or
writes a replacement database to repair missing policy. Desired state is displayed
as unknown when its persisted value cannot be read.

Each regular mount or confirmed resume with the saved preference enabled receives at most five retry
attempts. Delays are 5, 10, 20, 40 and 80 seconds plus 0–25 percent independent
positive jitter. A monotonic deadline controls execution, while its UTC deadline
is persisted for review. Clock changes, resume from sleep and missed polls never
cause a catch-up batch. The attempt is committed before launch. Healthy samples
do not replenish the budget. Automatic relaunches retain consumed attempts;
regular starts, confirmed resumes and explicit live reactivation reset only that
profile's run budget. Saving the preference while stopped never starts a run.

Only the current manager's in-memory authorization permits automatic replay.
After a manager crash/restart, persisted intent is presented as Needs user action;
reviewed explicit resume remains available. PID values are observations only:
owned Popen handles and the Windows Job establish process ownership. No process
is adopted, enumerated for termination or reopened by a persisted PID. The
existing kill-on-close Job also covers manager crashes. A surviving/busy target
or cache is refused by the real reservations and handle checks, never removed.
The durable preference survives normal stop and manager restart, but authority
is created only after a new owned process launch. Enabling a retained, exited
profile saves consent for future reviewed launches without granting replay of
its old run. Disabling revokes in-memory authority before persistence, so a
failed database write cannot leave retries running against the user's request.
The UI reports any failure; it does not claim the preference was saved.

Retries can relaunch only an exited owned process. They preserve its exact
retained target/cache and reviewed configuration binding. Supported executable
updates are validated and probed afresh; historical executable hashes are not
recovery gates. Unreconciled source/location inputs/file observations, credentials,
uncertain target/cache and other preflight failures revoke automatic authority.
Manual recovery uses the current reviewed rclone definitions, including legacy
v1/v2 runs, without a historical definition/token fingerprint requirement.

Live RC/readiness faults receive bounded health retries when automatic recovery
is enabled. Failed observations clear readiness/control/write-back claims while
waiting. The existing process is never killed to repair network/RC trouble.

After a verified mounted sample, the first failed local RC status read starts
a ten-second monotonic grace period for that mount. Status and Activity report
the fault immediately. Normal polls continue without charging an attempt or
scheduling backoff. Only a fresh RC failure at or after the deadline can
trigger a Windows warning and the usual retry policy. A successful sample
ends the episode silently. A partial VFS failure with working `core/stats`
still permits ongoing transfer measurements without consuming retries.
The deadline lives only in consecutive observations of the same launch.
Startup, other failures, process exit and unmount checks do not wait for it.

Readiness correction (2026-10-20): successful RC reads with an unverified
filesystem report the existing `MOUNT_START` issue, rather than an issue-free
degraded state. They therefore enter the same bounded live-health policy. Stored
health faults/deadlines are cleared only when both filesystem readiness and the
current health result are verified, preserving consumed attempts. Exhaustion
requires explicit health retry/reset; neither a recovered probe alone nor a new
manager session silently replenishes or authorizes recovery. Real-mount tests
inject only the readiness probe fault while preserving the owned process, real
RC/VFS counters, retained launch and exact backend payload.
Unknown backend failures cannot be reliably classified as authentication versus
network errors from the safe RC counters. Current write failures revoke
automatic relaunch authority. A verified live VFS retry is shown in the mount
status. Historical errors appear in the failed count. Local cache free space is
measured. Insufficient space requires action and retains the live process and all files.
An external configuration edit likewise retains the original running context.
No automated cache deletion, key change or remote retargeting is performed.

## Executable changes and configuration maintenance

Before every new launch, validate the explicitly selected executable in place,
including PE/version/hash and held capability probes. `mount --help` supplies
the mount flags; `help flags rc` supplies `--rc-htpasswd`. The former needs a
bounded 128 KiB output cap on the tested rclone build. Changed executables
invalidate protection capabilities; provider catalogs already key on executable
path/hash and sanitized context. Re-run rclone-led default discovery and startup
file/context validation before using the changed executable. Missing/unsupported
binaries pause new launches; running processes retain their original identity.
There is no automatic dependency update or PATH fallback.

Protection conversion/password rotation now offer explicit writer-close/stop
consent and optional restart consent. Pause every automatic policy before the
first stop. Check each mount for an open cache writer before stopping it so the
writer can finish while the filesystem remains available. All owned mounts must
stop without leaving a run requiring write-back recovery before this combined
change and optional restart proceeds. Partial quiescence leaves already stopped
profiles stopped.
Only after complete quiescence may the existing transaction execute, retaining
its independent-writer conflict checks, same-mode backups and credential
generations. Failed/interrupted transactions never restart workloads. Successful
changes rebuild launches from the verified new binding/protection mode. Plaintext
launches have no old helper or unlock credential. Restart failures stay visible
and manually recoverable. Successful, explicitly requested restarts apply each
profile's saved recovery preference using the new verified context. Stops and
failed/interrupted maintenance revoke current authority while preserving that
preference; no failed transaction restarts a workload.

Active profile edits and source/remote mutations continue to defer while writers
exist; the sole exception is the independent recovery preference, which changes
no mount arguments or target/cache identity. The GUI's existing
serialized result delivery publishes exact configuration views before operation
continuations, including failures. Native menus provide enable and disable in
both languages. **Resolve problem** in the mount context menu opens a dialog
with **Recheck and reset attempts**
for a running mount with a measured issue. **Check status** uses the regular
observation path. The native dialog restores focus before dispatching the chosen
action and rechecks the selected profile and current observation. Stopped
profiles use **Mount** in their context menu for regular starts and resumes.
Remount uses the same launch/failure continuation as initial Mount. Protection
maintenance also invalidates mount rows after an exception, ensuring a worker
readback even when every process has already stopped. Original errors and exact
configuration-before-error ordering remain intact.

Consent and process lifetime are checked at the worker boundary. A live health
retry explicitly uses `live_only=True`: a process disappearing while the action
waits cannot turn that read into a fresh start or retained-write replay. It
preserves desired intent, resets accounting and revokes automatic replay for
the current mount while preserving the saved profile preference.
Maintenance receives a separate explicit `quiesce` permission; a workload that
appears after a no-mount GUI snapshot blocks the change before any pause/stop or
configuration mutation. Configuration-change consent alone never grants stop
permission.

Worker-owned nested launch scopes cover preflight and optional maintenance
restarts, including intervals with no PID. GUI Exit waits for these scopes and
in-flight authorized recovery during both background and explicit foreground
status work. A foreground reload can also relaunch; its preflight must not be
mistaken for unrelated cancellable work merely because no PID exists yet.
Ordinary non-mount cancellation without pending recovery stays available.
Scope release is guaranteed on success,
cancellation and exceptions. Actual-process quiescence remains separate so a
maintenance scope does not block its own already-quiescent protection transaction.
This is an ownership signal, not a fabricated mounted state.

Observations expose effective current-session recovery authority separately from
desired mount intent and the profile's durable preference. Enable/disable return
a worker-backed readback, with localized saved-preference and active/inactive
feedback in operation status and Details. The context menu shows one action.
For a running mount it offers **Enable automatic recovery** when recovery is
inactive, including after a fault or reset. For a stopped profile the saved
preference determines which action appears. The native profile checkbox exposes
the same setting with a persistent label and retained-write warning. Persisted
enablement alone cannot appear active after a restart; storage/source faults
revoke the displayed authorization along with execution.

The existing MountController retains its documented module-size exception: it
owns native modal continuation and selection/action lifecycle together. Retry
policy, persistence and maintenance are separate small modules. MountService also
retains its existing orchestration in one module: ownership/reservation cleanup,
the final configuration readback and safe-stop invariants share one lifecycle.
The additional launch scope is a small wrapper around that lifecycle; moving its
cleanup during this resilience change would expand the risk without isolating
new policy. Both existing modules are narrow exceptions to the 400-line target;
the new policy, storage and maintenance modules remain below that target. No new
worker or GUI-thread I/O path is introduced.
