# Background mount Activity correction — 2026-10-18

Scope: audit finding A1, the second user-facing finding. A3's recovery changes
remain intact; exceptional-start GUI state (A2) is separate. No Phase 7 automatic
mount retry, adoption or restart is introduced.

## Behavior and boundaries

`MountController` submits the measured profile/observation batch to the existing
serialized worker. `MountActivity` persists a sanitized attention event for each
profile's newly observed fault, including process exit, RC/readiness degradation
and failed uploads. A changed safe issue code gets a new entry. Repeated faults,
timestamp changes and counter changes within the same fault do not create spam.
The failed-to-retained-recovery row transition keeps the same fault event.

A mounted, ready observation with a successful counter read and measured zero failed-upload
count can record successful status checks after a fault. Stopped or uncertain
observations do not establish recovery. This event does not claim that pending
uploads are finished or that unmounting is safe; normal stop keeps its existing
queue, handle and writer-coordination checks.
An unsupported optional polling-capability query can leave the observation's RC
availability flag false after successful authenticated counter reads. That flag
does not suppress status recovery; no mount/control/stop safety condition changes.

The allowlisted durable stream contains timestamps, event codes and safe issue
codes only. It excludes profile names/paths, provider/process output, passwords
and RC authentication material. The GUI receives immutable completed events,
appends them to the existing bounded Activity list and renders native rows
without modal errors, notifications or focus changes. Unchanged Activity content
is not rewritten, preserving text selection/caret during quiet polls.

An Activity write failure does not discard the measured row update. Its sanitized
English/German status reports the failure and retries persistently queued events
on the normal poll interval, even when the last owned process has exited. The
retry buffer holds at most 200 events. Saturation reports the same error, keeps
existing queued events and retries the latest skipped state after space is freed;
unlimited intermediate transitions cannot be retained. This is an in-memory
buffer: an unavailable disk cannot provide durability and exiting loses events
that have not reached disk. A successful retry clears the logging error.

Process ownership, retained run records, cache content, source/protection policy,
credential handling and explicit mount-recovery consent remain unchanged.

## Verification

Environment: CPython 3.15.0 x64, wxPython 4.3.2, locked uv environment, external
rclone 1.75.2 and WinFsp 2.1.25156.0. All configurations, credentials, mountpoints,
backends and caches are disposable fixtures.

Final quick gate:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_activity.py tests/test_activity.py tests/test_mount_menu_native.py tests/test_mount_configuration_delivery.py
```

Passed **852 fast tests** (31.86s) and **66 selected tests** (12.49s), Ruff
lint/format, strict Pyright (zero errors/warnings), rclone policy, validation and
compilation of **515 German messages**, and Bandit (zero medium/high findings;
12 low-severity findings). Log: `target/mount-activity-2026-10-18-final-check.log`.

The dedicated regression command:

```powershell
uv run --locked pytest -x -vv --no-cov tests/test_mount_activity.py tests/test_mount_activity_native.py
```

passed **16 tests** (79.39s), including all **eight real native mount cases**.
Log: `target/mount-activity-2026-10-18-regression.log`. Counts overlap with the
quick gate; they are not additive.

The earlier broad selection (Activity, new native Activity, configuration delivery,
native mount matrix, status and boundaries) passed **110 tests** but failed all
eight new recovery assertions (371.60s). Its log is retained as
`target/mount-activity-2026-10-18-check.log`. The isolated diagnostic measured
successful zero-error counter reads with `rc=False` after the optional unsupported
polling query (`target/mount-activity-2026-10-18-diagnostic.log`). The classification
was corrected without changing mount/control/stop safeguards; all eight cases now
pass in the dedicated run above. The earlier failed command is not a green gate.

The native regression runs both protection modes and both languages, with and
without injected log-write failure. It starts a real owned local WinFsp mount,
injects RC failure, checks fault/restoration coalescing, kills only that disposable
owned child, and checks durable Activity, retained cache/run intent and inactive
logging retries. It also checks worker-only logging, native focus/selection and
absence of secret canaries. Plaintext setup guards against credential-store use.
Existing native integration coverage checks all source/protection modes and
both languages, plus final-stop configuration delivery and counter/handle safety.

Main production files: `infrastructure/mount_activity.py` owns classification,
coalescing and bounded durable-write retries; `infrastructure/activity.py` validates
the two added codes on write/read; `ui/mount_controller.py` handles queued native
delivery; `ui/controller.py` avoids rewriting unchanged Activity content.
`domain/models.py`, `ui/messages.py` and POT/PO/compiled MO resources supply the
safe logging-error code and complete English/German presentation.

No full gate, coverage acceptance, dependency audit or packaged/manual mount test
is claimed by quick results. The audit's earlier full-gate failures and native
link privilege skip remain unresolved by this correction. The user's green NVDA
report is retained; fresh NVDA/JAWS, scaling/high contrast, clean-machine and
packaged-mount/Explorer acceptance of this change are unrun.

Phase 6 remains **Implementation gaps found — acceptance pending** because A2
and separate phase/release acceptance gaps remain.
