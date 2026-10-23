# Operation outcomes and Activity persistence (R3) — 2026-10-23

R3 is corrected. A logging failure after successful work no longer selects the
operation's failure callback. Successful saves keep their actual result and live
hotkey commit; genuine typed/unexpected failures retain their original safe issue.
Configuration views still reach the GUI before either continuation. A completion
that finishes safe Exit does not update the closing frame's logging status.

`OperationActivity` separates event observation from persistence. Its worker-owned
queue holds at most 200 safe code/issue/timestamp events, retries at most 20 writes
per turn and waits five seconds after a handler fault. No operation is replayed.
Pending events remain visible after a deliberate Activity reload, with their
original times. An uncertain write may create duplicate disk records; the history
view deduplicates identical events. Overflow retains earlier queued evidence and
a session-long warning. Unsaved entries can be lost at exit; this is not a new
durable transaction journal. Shutdown, configuration protection, credentials,
process/cache ownership and source/remote identity policy are unchanged.

The storage warning is separate from the operation result, nonmodal, selectable
in the existing native Activity control and translated into German. No focus
change, new input/widget/menu or repeated modal alert is introduced. Logs contain
only safe codes, issues and timestamps, never handler exception text, credentials
or provider output. Unknown event codes are rejected before starting work.

## Actual verification

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_operation_activity.py tests/test_operation_failure_delivery.py tests/test_mount_configuration_delivery.py tests/test_activity.py tests/test_mount_activity.py
```

The final run passed **1,561 fast tests** (51.49s) and **49 selected tests**
(7.54s). Ruff lint/format, strict Pyright, rclone policy, **715** checked/compiled
German messages and Bandit (zero medium/high findings) passed. Tests cover
ordinary/deferred/background delivery, success plus failed logging, original
typed/unexpected operation errors, exact configuration-before-callback order,
safe Exit, real log files, permission/unexpected handler faults, time-preserving
retry, memory/batch limits, overflow and uncertain-write history deduplication.

```powershell
uv run --locked pytest -q --no-cov tests/test_operation_activity_native.py tests/test_preferences_native.py tests/test_ui_errors.py tests/test_transfer_save_native.py
```

The wider native selection passed **47 tests** (295.08s), including the six
source/protection combinations, English/German Preferences, existing selectable
error dialogs, transfer draft correction/cancellation and focus checks. This
passing selection does not explain the historical intermittent focus failures.

After the final event-code/closing-frame guards, the final new native selection
was repeated:

```powershell
uv run --locked pytest -q --no-cov tests/test_operation_activity_native.py tests/test_preferences_native.py::test_successful_preferences_save_survives_activity_failure
```

All **8 tests passed** (73.76s), without skips or setup/teardown errors. The real
transfer-profile saves survive failed logging in all six source/protection pairs,
with fresh SQLite readback and unchanged configuration bytes/binding. Native
Preferences verifies modal completion, persisted settings and the committed
Windows hotkey in EN/DE. Both cases keep pending Activity across reload, recover
logging while idle, preserve focus, keep I/O off the GUI thread, exclude injected
secret canaries and prove the save happened once. Plaintext fixtures forbid
keyring access. Tests use isolated UUID-owned data and credential namespaces.

Catalogs were extracted and updated, the one changed German message was reviewed
and its fuzzy carry-over removed, then catalogs were checked and compiled. Final
`git diff --check` passed. No dependencies or lockfile were changed and no commit
was created. Logs are `target/r3-quick-final.log`, `target/r3-native.log` and
`target/r3-native-final.log`.

Initial sandbox commands failed at uv interpreter-cache persistence; host commands
used the already-installed uv and rclone directories in process-local PATH only.
An initial standalone Ruff check reported import order, corrected before the
passing gate. Initial focused feedback passed 27 tests; intermediate quick/native
feedback is separate from the final evidence above.

## Acceptance boundaries

The unchanged full gate/coverage, dependency audit, fresh package, physical
NVDA/JAWS, manual keyboard/scaling/high contrast and live-account acceptance were
not rerun. Historical native focus failures and other review findings (R4/R5)
remain separate work. R1/R2 safeguards remain intact. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.
