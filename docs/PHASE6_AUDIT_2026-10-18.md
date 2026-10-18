# Phase 6 implementation audit — 2026-10-18

## Conclusion and scope

Follow-up: finding A3 (the first user-facing finding) is addressed by the
[recovery-identity correction](MOUNT_RECOVERY_IDENTITY_VALIDATION.md). The original
reproduction below is retained as historical evidence. A1 (the second user-facing
finding) is addressed by the [background Activity correction](MOUNT_ACTIVITY_VALIDATION.md).
A2 (the third user-facing finding) is addressed by the
[exceptional-start correction](MOUNT_START_FAILURE_VALIDATION.md). All three
reproduced code defects are corrected. The subsequent
[full-gate follow-up](FULL_GATE_VALIDATION_2026-10-18.md) corrects native test
drivers and passes the unchanged full gate: **1,564 passed, one privileged-link
skip**, fresh coverage **94.67%**, every required non-UI module at least 95%,
and all static/catalog/security checks passed. The original findings and failed
audit run below remain historical evidence; backend/package/manual acceptance
gaps remain separate.

The implemented phase at audit time was **Phase 6**. Its main mount workflows
existed, but three reproduced defects prevented an unconditional implementation
completion claim. A3 was a data-safety acceptance blocker: retained writes could be orphaned
after a remote rename while recovery incorrectly reports a clean stop.
Phase 6 acceptance remains pending until the remaining backend/package/manual
evidence is complete; the current automated full gate is green.
Phase 7 has not been implemented or authorized by this review.

The user reports that NVDA tests are green. Record that as user-confirmed NVDA
acceptance of the current workflow. The message does not identify the binary,
language/scaling matrix or individual scenarios; it is not separate evidence for
JAWS, high contrast, clean-machine use or a packaged mount/Explorer test.

The initial working tree was clean. This audit reviews current production code,
tests, the plan, ADRs 0003–0006 and earlier executed evidence. Production behavior
and production credentials/configurations/mounts/caches are unchanged. Real audit
mounts and writes use separate disposable local fixtures; their evidence is retained.

## Reproduced implementation findings

P1/P2 below denote code-review severity, not the roadmap's feature priorities.
All three findings belong to the existing Phase 6 work.

### A3 — Renaming an interrupted remote orphans retained writes (P1)

A stopped/forced mount leaves a run record with only the outer target/cache
paths. `remote_basics.basic()` prohibits deletion of profile-referenced remotes,
but permits renaming them when no live process remains. The remote UUID and
profile reference correctly survive that rename.

During explicit resume, `MountService.start()` verifies the outer paths but
constructs `process.remote` from the **current** remote name. In the selected
rclone 1.75.2, the actual VFS data/metadata subtrees also contain the backend's
name and root; see the [version-matched cache implementation](https://github.com/rclone/rclone/blob/v1.75.2/vfs/vfscache/cache.go#L84-L104).
The new name therefore opens a different inner cache subtree. Dirty files under
the old name are ignored by the new VFS instance. Its queue is empty and the
outer native handle scan sees only closed files, so normal stop succeeds and
`_finish(clean=True)` removes the retained run record. The original payload is
still on disk but has not reached the backend and has lost its recovery marker.
Read-only inspection after the false clean stops confirmed `Dirty=true` and
`Size=24` in each original VFS metadata file, in both protection modes.

This was reproduced in both configuration protection modes with an actual local
WinFsp mount, a 120-second write-back delay and a measured queued file. Force stop
preserved the file. Renaming disk
to renamed through the real remote service preserved its UUID. Explicit resume
used the same target and outer cache, reported `writes.clear=True`, and stopped
normally. The backend still had no pending.txt, the old data/metadata files
remained, and `MountStore.previous()` returned None after stop. No production
files or cloud data were used. This is an orphaned-write/false-clean result,
not a claim that the preserved cache file itself was deleted.

Locations: `src/btclone/application/remote_basics.py` (profile guard in `basic`),
`src/btclone/application/mounts.py` (recovery checks, `process.remote`, `_finish`),
and `src/btclone/infrastructure/mount_store.py` (`previous`, `launch`, `stopped`).

Required correction: bind retained recovery to the historical effective VFS
identity, including its inner data/metadata locations, and refuse unverified
identity changes. At minimum, defer affected remote renames while retained runs
exist; externally renamed or changed backends must remain blocked too. Never
clear recovery based solely on a new empty cache namespace. Keep retained data
and require an explicit verified recovery path; do not silently move or replay it
against a changed backend. Add real regressions in both protection modes.

### A1 — Background mount failures are absent from durable Activity (P2)

Resolved by the [focused Activity correction](MOUNT_ACTIVITY_VALIDATION.md).
The original finding below describes the code at audit time.

When an owned rclone process exits, `MountService.inspect()` calls `_finish()`
and returns a failed observation with `Issue.MOUNT_RECOVERY`. This is an ordinary
result, not an exception. `MountController.poll()` submits a tuple of profiles
and observations with `background=True`. `Controller.submit()` deliberately
suppresses Activity records for every successful background result, including
these failure observations. Consequently the row changes, but the failure is
absent from both the in-memory Activity list and its durable log. RC failures
returned as degraded observations have the same missing-event path.

This violates the plan's requirement that critical background changes and every
failure remain reviewable in Activity (Sections 5 and 11). Table/Details visibility
does not provide the missing durable history.

Locations: `src/btclone/application/mounts.py` (`inspect`, `_finish`),
`src/btclone/ui/mount_controller.py` (`poll`), and
`src/btclone/ui/controller.py` (`submit`).

Required correction: publish sanitized state/issue transitions once when they
become actionable, without logging every healthy poll or repeatedly interrupting
speech. Preserve the observed failure, recovery record and cache. Add regression
coverage for process exit, RC degradation, repeated unchanged polls and recovery.

### A2 — Exceptional starts leave stale GUI operation state (P2)

Resolved by the [focused start-failure correction](MOUNT_START_FAILURE_VALIDATION.md).
The original finding below describes the code at audit time.

`MountController.launch()` sets `starting=True`. Only the success callback,
`completed()`, resets it and requests a row reload. If `MountService.start()`
raises, `Controller.submit()` displays the error without calling that callback
or another mount failure completion path. The stale starting flag remains.
An unrelated subsequent busy operation can therefore expose Cancel start.

If the failed process has already exited and been removed from the service,
`poll()` no longer refreshes the loaded list because `service.active()` is false.
The row can keep its old stopped state and miss the retained recovery state until
F5/manual reload. The service and SQLite checks still refuse unsafe starts,
edits and deletion; this is a stale UI/recovery affordance defect, not evidence
that those safeguards can be bypassed.

Locations: `src/btclone/ui/mount_controller.py` (`launch`, `completed`, `poll`)
and `src/btclone/ui/controller.py` (`submit` exception delivery).

Required correction: complete mount-start UI state on both success and exception,
reload measured rows after failure, and preserve the original error and live
process ownership. Test a failure before launch, a failure with a retained dead
process, and a failure that leaves a live owned process.

### Reproduction evidence

`uv run --locked python target/phase6_audit_repro.py` completed with exit code 0
and reproduced A1 and A2 through the production inspection, polling, submission
and delivery methods. The disposable probe uses test doubles for process/storage/
widget boundaries and a synchronous test executor. It creates no wx application,
real mount, configuration, credential entry or cloud content. It is diagnostic
evidence, not real-mount or native accessibility acceptance. Its source is retained
under ignored `target/` for local inspection.

`uv run --locked python target/phase6_recovery_identity_repro.py` completed with
exit code 0 and reproduced A3 using real production services, external rclone,
WinFsp and disposable local storage. Its output is
`target/phase6-audit-2026-10-18-recovery-identity.log`; retained evidence is under
`target/audit-recovery-identity-681f49e9-d31b-49e0-a73d-62d98cf97a53/result.json`.
Plaintext operations were checked with credential-backend initialization forbidden.
The script stops only its own test mount and preserves its cache/evidence.

`uv run --locked python target/phase6_recovery_identity_repro.py encrypted` also
completed with exit code 0, reproducing the same false-clear/false-clean result
with the real Windows credential store and encrypted-only helper. It uses a
fresh `btClone-test-<UUID>` namespace and removes exactly its isolated credential
references after stopping its owned process. Output:
`target/phase6-audit-2026-10-18-recovery-identity-encrypted.log`; retained result:
`target/audit-recovery-identity-47f51910-aa73-42a3-ae7f-25d12594bc12/result.json`.

The control command, `uv run --locked python
target/phase6_recovery_identity_repro.py control`, completed with exit code 0
using the same 120-second write-back setting and the same queued-write/forced-stop/
resume sequence, without renaming the remote. The backend received the actual
file before the clear observation and normal stop. This distinguishes A3 from a
generic failure to resume forced-stop data. Output:
`target/phase6-audit-2026-10-18-recovery-identity-control120.log`; retained result:
`target/audit-recovery-identity-a8cc9a7f-9307-4e6e-9a12-c7fa4c126d91/result.json`.
An earlier control with a 15-second delay also passed; the final 120-second
control provides the matching-settings comparison.
Independent backend readback after stop confirmed all 24 bytes matched the
original test payload.

## Requirement mapping

| Phase 6 requirement | Current implementation and evidence | Remaining issue or proof |
| --- | --- | --- |
| Native Mounts view and durable profiles | Native lists/forms/menus; independent SQLite profiles bound to config/remote UUIDs | A2 corrected by focused exceptional-start delivery regressions |
| Preflight, reservations and target modes | Unelevated launch, native drive checks, target/cache semaphores, fixed/network letters and fixed-only local NTFS folders | Existing real target/source/protection tests; no missing main implementation found |
| Owned hidden foreground processes | Suspended creation, Job assignment before resume, immutable executable/config context, bounded output drain | Crash observation and durable event A1 are implemented; see focused Activity evidence |
| Mode-correct configuration delivery | Original confirmed absolute path; encrypted helper only; plaintext fixtures fail on keyring access | Covered by source/protection launch and native matrices |
| VFS settings, cache isolation, limits and presets | Validated settings serialize to real rclone flags; private config/profile cache hierarchy; exact preset reconstruction | Limits are documented soft limits; no offline-sync claim |
| Remote polling capability | Nonzero polling requires real remote-specific `operations/fsinfo` ChangeNotify support | Capability rejection tests exist; no provider allowlist |
| Authenticated RC, refresh, status and Explorer | Random credential/private htpasswd, loopback dynamic port, route/response limits, native readiness and real refresh | Fresh packaged mount and actual Explorer interaction remain unrecorded |
| Conservative stop/cancel/remount/Exit | Measured queue/errors/transfers plus native cache-handle checks and reread; bounded cooperative quit; explicit force consent | External writers must remain closed; no atomic external-writer freeze is claimed |
| Interrupted-profile persistence | Retained target/cache and actual inner paths, affected-rename guards, fresh review and explicit manual resume; no cache deletion | A3 corrected under the current user-directed recovery policy; automatic reconciliation remains Phase 7 |
| English/German and accessibility | Native controls, persistent labels, catalog checks and native matrices; user reports NVDA green | A1/A2 corrected with native follow-up evidence; separate fresh screen-reader/JAWS/scaling/high-contrast evidence remains unrecorded |
| Backend proof | Real local source/protection/target matrix and WebDAV/Crypt mount round trips exist | No dedicated SFTP mount round trip exists in `tests/test_mount*.py`; earlier SFTP connection tests do not prove mounting |

## Documentation consistency

The Phase 6 row in the phase register still said Not started despite the newer
implementation entries. It is reconciled with this audit. Earlier dated evidence
is retained as historical evidence, not represented as a fresh result.

The plan still required the removed Notes column and a generic action-button
row. The later focused UI decisions already removed those elements. The plan is
aligned with those recorded changes; their removal is not a new implementation
defect or an instruction to restore redundant controls.

## Historical audit verification

Live read-only runtime probes confirmed CPython 3.15.0 x64, wxPython 4.3.2
(wxWidgets 3.3.4), external rclone 1.75.2 and ready external WinFsp 2.1.25156.0.
The host is Windows 11 Pro 26H2, kernel 10.0.26300.9711. The output is retained
in `target/phase6-audit-2026-10-18-runtime.log`.

The full local quality gate was run on the source at audit time:

```powershell
uv run --locked python scripts/check.py
```

The first sandbox attempt could not query the interpreter because uv's cache
write was denied (exit 2). The host rerun completed with exit 1; its output is
`target/phase6-audit-2026-10-18-check-host.log`.

- Ruff lint/format, strict Pyright (zero errors/warnings), rclone policy and
  validation/compilation of 511 German messages passed.
- Pytest completed with **1,483 passed, two failed, one skipped in 4,791.57s
  (79:51)**. The full gate is **not green** and stopped before its later stages.
- The English writable F2-rename native case passed direct event dispatch but
  timed out waiting for the simulated native F2 keypress. The isolated repeat
  reproduced that timeout.
- `test_verified_nested_sftp_survives_unrelated_unknown_wrapper[plaintext]`
  raised `Issue.CLEANUP` during `dispose_leaf(directory, directory=True)` in
  `remote_testing.py`, at native `SetFileInformationByHandle`. This does not
  identify an SSH trust or authentication failure. The isolated repeat passed;
  the original cleanup failure's exact Windows cause remains unproven.

The exact isolated repeat was:

```powershell
uv run --locked pytest -vv --no-cov -o faulthandler_timeout=45 'tests/test_remote_menu_native.py::test_f2_rename_respects_action_and_editor_state[writable-en]' 'tests/test_remote_test_trust.py::test_verified_nested_sftp_survives_unrelated_unknown_wrapper[plaintext]'
```

It returned exit 1: **one failed, one passed in 15.13s**. Evidence:
`target/phase6-audit-2026-10-18-failures-rerun.log`. No test, assertion, native
deadline or production behavior was changed to obtain a pass.

A subsequent read-only focus probe replaced only the test simulator with an
ownership guard. Immediately before injection, the foreground window belonged
to another process and wx focus was a Button rather than the ListCtrl. The
guard intentionally aborted without injecting F2 into that other application:
**one diagnostic failure in 0.61s**, exit 1. Command:

```powershell
uv run --locked python -m pytest -q -s --no-cov -p target.phase6_focus_probe 'tests/test_remote_menu_native.py::test_f2_rename_respects_action_and_editor_state[writable-en]'
```

Evidence: `target/phase6-audit-2026-10-18-f2-focus-probe.log` and the disposable
`target/phase6_focus_probe.py`. This demonstrates unmet native focus/foreground
preconditions in that diagnostic run. The original full run did not record its
foreground state, so its exact trigger is not retrospectively proven. Stabilize
and verify the test's native targeting; do not remove the keypress assertion or
claim that the production F2 command itself is proven broken by these timeouts.

The fresh coverage report from the full run was validated separately:

```powershell
uv run --locked python scripts/check_coverage.py
```

It passed (exit 0): **7,195/7,609 lines, 94.56% overall**, with every required
non-UI module at least 95%. Evidence:
`target/phase6-audit-2026-10-18-coverage.log`. This coverage belongs to the failed
audit snapshot; it is not acceptance of its two failures or an old report.

The independent security commands completed separately with exit code 0:

```powershell
uv run --locked bandit -r src -ll
uv run --locked pip-audit --skip-editable
```

Bandit reported zero medium/high issues and 12 low issues. Pip-audit found no
known vulnerabilities in the installed dependency set; the editable btclone
application is excluded as documented. Evidence:
`target/phase6-audit-2026-10-18-bandit.log` and
`target/phase6-audit-2026-10-18-dependencies.log`. These separate results do not
turn the failing full gate into a pass.

`uv run --locked pytest --collect-only -q` collected 1,486 tests in 2.10s.
The final isolated A1/A2 probe, including the stale Cancel start availability
and skipped inactive-row poll, passed; output is retained in
`target/phase6-audit-2026-10-18-repro.log`.

The isolated skip-diagnostic command,
`uv run --locked pytest -q --no-cov -rs
tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change`,
completed with one skip in 1.01s: native symlink creation is unavailable with
Windows error 1314. Output is retained in
`target/phase6-audit-2026-10-18-link-skip.log`. This identifies the environment
limitation; it does not establish successful linked-configuration acceptance or
replace the full run's coverage evidence.

The older full gate (1,250 passed/one privileged-link skip) and Onedir smokes
predate the current follow-up changes. They establish historical evidence only.
Fresh packaging, an actual packaged mount/Explorer workflow, privileged native
link acceptance, JAWS, scaling/high contrast and clean-machine checks are not
established by this audit. Full Windows reboot/retry/adoption acceptance belongs
to Phase 7 and must not be counted as an unfinished Phase 6 implementation.

## Next bounded work

A3 is addressed by the [focused correction](MOUNT_RECOVERY_IDENTITY_VALIDATION.md).
A1 is addressed by the [Activity correction](MOUNT_ACTIVITY_VALIDATION.md).
A2 is addressed by the [start-failure correction](MOUNT_START_FAILURE_VALIDATION.md).
The [full-gate follow-up](FULL_GATE_VALIDATION_2026-10-18.md) corrects F2 native
targeting and mount/setup fixture synchronization, preserves exact focus and
safety checks, and passes both affected matrices and the full gate. Both SFTP
snapshot-cleanup cases pass; the original native cause remains unproven and no
production ownership/cleanup safeguard is weakened. Close remaining dedicated
SFTP mount and fresh package/Explorer evidence. Keep privileged-link, other
manual/release checks and Phase 7 reconciliation distinct. User-confirmed NVDA
acceptance remains recorded; this automated follow-up is not a fresh screen-reader test.
