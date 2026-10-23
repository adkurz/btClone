# Storage leaf validation (R4) — 2026-10-23

## Behavior and scope

`verify_leaf` uses one `lstat()` observation for each main file and its `-wal`,
`-shm` and `-journal` sidecars. The observation supplies file type, Windows
reparse attributes and hardlink count. No following `exists()`, `is_file()`,
`stat()` or `os.stat()` query is used. Actual absence is allowed; other metadata
errors become the existing safe `STATE_STORAGE` issue without displaying the
underlying exception. Directories, reparse points and hardlinks remain refused.

MountStore and TransferStore also run the guard before initial empty private-file
creation, rather than treating a dangling link as a missing database. The other
stores, the scoped password helper and current/rotated Activity logs already use
the shared guard before opening their files.

The change performs no writes to inspected targets, ACL changes, cleanup,
credential lookup or persistence migration. External configuration links use
their separate direct-use/observation policy and remain supported. R1/R2 transfer
protection and R3 outcome/logging behavior remain in place. Existing selectable
English/German storage errors are reused; there are no new UI strings, controls,
focus changes or localization entries.

This is a non-following precheck, not an atomic SQLite-open or namespace lock.
It does not claim to prevent independent same-user writers substituting a leaf
after inspection. Existing held-handle checks for sensitive file operations are
preserved. No driver installation, elevated process or system privilege change
is introduced to obtain file-symlink test coverage.

## Verification

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_storage_leaf.py tests/test_safety.py tests/test_storage_boundaries.py tests/test_configurations.py tests/test_config_credentials.py tests/test_config_helpers.py tests/test_transfer_config_target.py tests/test_operation_activity.py tests/test_operation_failure_delivery.py tests/test_ui_errors.py
```

The completed gate passed **1,628 fast tests** (48.91s) and **139 selected tests**
with **8 explicit skips** (396.86s). The skips are the main/sidecar file-symlink
cases (existing and dangling targets): Windows returned error 1314. They are not
success-path evidence. Ruff lint/format, strict Pyright, rclone policy, **715**
checked/compiled German messages and Bandit (zero medium/high findings) passed.
The command and output are retained in `target/r4-quick.log`.

The storage-only selection passed **67 tests, 8 skipped** (1.31s), recorded in
`target/r4-focused-corrected.log`. It includes real ordinary/absent files,
hardlinks, live/dangling junctions for all five store types and four leaf names,
and current/rotated Activity logs. Rejections occur before SQLite opens and
preserve the target bytes or absence. Injected metadata faults cover access
denial, invalid parents, general I/O errors and regular-mode reparse files without
using target-following queries. No production data or credential entry is used.

After adding the new real-junction EN/DE native error cases, final standalone
Ruff lint and format checks passed again. The native file was also rerun:

```powershell
uv run --locked pytest -q --no-cov tests/test_ui_errors.py
```

All **5 cases passed** (2.65s), including the added EN/DE storage failures caused
by an actual junction, without skips or teardown errors. The log is
`target/r4-native-final.log`. Native tests exercise real widgets and the serialized
worker; they are separate from physical screen-reader acceptance. Existing real
configuration, credential persistence/conversion, scoped helper, six-source/
protection R2 and R3 outcome/logging regressions passed in the gate above. No
source, credential, protection, process/cache or saved-profile policy was changed.

### Initial failures and environment

The first sandbox attempt stopped at uv interpreter-cache persistence with access
denied (`target/r4-focused-initial.log`); authorized host execution used the
already-installed uv directory in process-local PATH only. No installation,
global PATH change, elevation or privilege adjustment was performed.

The first host selection exposed two genuine additional ordering cases: dangling
main-file junctions in MountStore/TransferStore reached their private-file-create
attempt before the shared guard, yielding `CONFIG_ACCESS`. Both stores now check
first and consistently produce `STATE_STORAGE`, before SQLite or file creation.
That initial run was **65 passed, 2 failed, 8 skipped** (`target/r4-focused.log`);
the assertions were retained for the corrected passing run. The new test files
were formatted before the final checks.

Final `git diff --check` passed. Changes are limited to the shared guard, the two
initial-create call sites, regressions, changelog and verification/architecture
documentation. Dependencies, lockfile and translation catalogs were not changed.

## Acceptance boundaries

The unchanged full regression/coverage gate, dependency audit, fresh packaging,
physical NVDA/JAWS, manual keyboard/scaling/high contrast and live-provider checks
are not established by the bounded selection. File-symlink success requires the
Windows creation privilege; explicit skips must not be counted as passes. Real
junction/hardlink tests run independently of that privilege. Other outstanding
review findings and historical focus/cleanup evidence remain separate work.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is not
started. No commit is created.
