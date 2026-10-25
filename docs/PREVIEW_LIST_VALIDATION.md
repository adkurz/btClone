# Searchable transfer preview validation — 2026-10-24

Status: **Implementation complete — acceptance pending**. This is a focused
Phase 9 extension; scheduling, bisync and the first-release gate remain outside it.

## Follow-up: preview access keys — 2026-10-25

Native preceding labels now define these Alt access keys:

| Control | English | German |
| --- | --- | --- |
| Search names and paths | N | P |
| Action | A | K |
| Item type | T | T |
| Changes on | O | N |
| Sort by | B | O |
| Sort order | E | R |
| Planned changes list | P | G |
| Displayed changes | H | Z |

German Refresh preview uses V instead of A to avoid Cancel. English Refresh,
Start, Cancel and Item details retain R/S/C/D; German uses V/S/A/D.
The native review regression checks each target's preceding label/key and the
combined browser/button scope in both languages and all source/protection pairs.
Ctrl+F, native focus associations and explicit start/expiry guards are retained.
Executed:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_native.py tests/test_preview_table_native.py
git -c core.safecrlf=false diff --check
```

The combined quick gate passed **1,813 fast tests** and **9 selected native tests**
(155.22 seconds for the native selection), including all six source/protection
review cases. Ruff lint/format, Pyright (zero errors/warnings), rclone policy,
**782** validated/compiled German messages and Bandit (zero medium/high findings)
passed. `git diff --check` passed. Physical Alt-key dispatch and NVDA/JAWS,
packaged scaling/high contrast, full coverage/dependency-audit and release
acceptance were not run for this label-only change. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Follow-up: file size column — 2026-10-24

Size / Größe uses the saved size display unit and selected language. Structured
nonnegative int64 byte evidence is collected with existing worker/batch/disk
bounds. Old destination/backup sizes cannot replace incoming copy sizes.
Unavailable/conflicting observations stay Unknown; directory cells remain empty.
No additional remote listing, durable migration or credential access is added.

Executed broader development selection:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_catalog.py tests/test_preview_integration.py tests/test_preview_native.py tests/test_preview_table_native.py tests/test_transfer_completion_native.py tests/test_transfer_metrics.py tests/test_size_unit_settings.py
```

This passed **1,797 fast tests** and **184 selected tests** (368.14 seconds).
Selected native EN/DE cases verify all five units, localized header/cells,
zero/unknown/directory sizes, retained selection/focus and the 100,000-row bounded
list. The six real source/protection pairs inspect copy/overwrite/delete/move
byte sizes, unchanged configurations, expiry, refresh, cancellation, actual
execution and final configuration-change/retry guards. Ruff, Pyright,
rclone policy, **779** checked/compiled German messages and Bandit
(zero medium/high findings) passed.

An added real overwrite-backup regression initially found Unknown instead of
the incoming size: rclone 1.75.2 reports the old file's backup as `move`, then
the new content as `copy`. A disposable local dry-run confirmed the copy/sync
sequence and ambiguous Move events. Copy/sync now excludes backup `move` sizes.
Move can emit identical structured operation fields for both sizes; conflicting
observations stay Unknown. Unit cases cover both arrival orders, missing/hostile
values and conflicts across batches. Earlier development runs also caught
outdated size-free equality assertions and missing test parameter arguments;
both were corrected without weakening the behavioral checks.

Corrected catalog and real-backup selection:

```powershell
uv run --locked pytest -q --no-cov tests/test_preview_catalog.py tests/test_transfers_integration.py::test_real_sync_preview_limits_overwrites_backup_and_explicit_retry
```

**55 passed**. Final corrected quick gate:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_catalog.py tests/test_preview_integration.py tests/test_transfers_integration.py::test_real_sync_preview_limits_overwrites_backup_and_explicit_retry
git -c core.safecrlf=false diff --check
```

The final gate passed **1,799 fast tests** and **62 selected tests** (123.84
seconds), including all six real source/protection pairs and the real-backup
regression. Ruff lint/format, strict Pyright (zero errors/warnings), rclone
policy, **779** validated/compiled German messages and Bandit (zero medium/high
findings) passed. Final `git diff --check` passed. The broader native selection
above preceded the copy/sync backup-classification correction; its scenarios
use no backup and the final corrected gate covers the affected backup behavior,
including a missing source-size observation beside a known backup size.

Runtime readback confirmed CPython **3.15.0**, wxPython **4.3.2** / wxWidgets
**3.3.4**. The ordinary version probe hit the sandbox uv-cache access boundary;
the authorized host readback succeeded. Physical NVDA/JAWS, packaged scaling/
high contrast, live providers and the unchanged full coverage/dependency-audit
gate were not rerun. Phase 9 remains **Implementation complete — acceptance
pending**; Phase 10 is not started.

## Behavior and safety

- Review includes Summary and Planned changes tabs. Name is first, followed by
  Changes on (Source/Destination), Action, Type, Size and Relative path. Side is explicit
  and independent of the current copy/move/sync direction.
- Native search, action/type/side filters and sort choices use the application
  worker. The virtual list caches eight 256-row pages and limits pending requests
  to eight. Ctrl+F, Enter, context-menu parity, selectable details, preceding labels,
  default Cancel and focus restoration are covered by native checks.
- Collection uses restricted NTFS session catalogs, distinct from history/logs.
  Affected parent groups mean Contains changes; explicit directory operations
  require structured rclone evidence. Empty source directory behavior is unchanged.
- File paths from line reports must match structured JSON operation evidence and
  distinct counters. Ambiguous/control-character paths, unknown operations,
  duplicates, storage limits and unreadable catalogs cannot authorize a start.
  Configured backup moves are recognized through the real `move into backup dir`
  event. Limits and cleanup policy are documented in [Transfers](TRANSFERS.md).
- Expiry leaves the current list readable. Refresh creates a new real dry-run,
  requires another explicit review and cannot start automatically. Final config
  identity failures retain the existing recovery flow and do not open a startable
  review. Execution still checks the exact live complete catalog and original
  profile/configuration/executable identity.

## Final locked checks

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_preview_catalog.py tests/test_preview_integration.py tests/test_transfers_integration.py::test_real_sync_preview_limits_overwrites_backup_and_explicit_retry tests/test_transfer_mounts.py
uv run --locked pytest -q --no-cov tests/test_preview_native.py tests/test_preview_table_native.py tests/test_transfer_completion_native.py --tb=short
git diff --check
```

The final quick command passed **1,697 fast tests** and **48 selected tests**.
Ruff lint/format, strict Pyright (zero errors/warnings), rclone policy, **774**
validated/compiled German messages and Bandit (zero medium/high findings, no
suppressed lines) passed. The final native command passed **13 tests** in 246.98
seconds: six source/protection review workflows, the 100,000-row virtual list,
and six final configuration-change/retry workflows. The two final selected
commands therefore passed **61 selected tests**. `git diff --check` passed.

The source/protection matrix uses all three configuration sources and both
protection modes with real rclone. It verifies preview-only preservation,
new/changed/destination-removal rows, directory metadata/deletions, move source
removal, expiry, old-catalog rejection, explicit start, backups and exact content
readback. Original config bytes and identities remain unchanged; plaintext does
not acquire a configuration credential. Tests use disposable paths and isolated
credential namespaces, never production configurations or cloud accounts.

Catalog regressions include 10,000+ records, all ten index-backed sort orders,
literal Unicode/special-character search, filters, deduplication, bounds,
failure/rollback and normal cleanup. Real NTFS hardlinks and directory junctions
are refused without altering the target. Missing, closed, mismatched and
incomplete catalogs fail before a start. Raw preview filenames remain excluded
from durable run payloads. The native virtual list uses 100,000 rows and checks
bounded caches/requests, selection/focus and one correctly addressed native
name-change notification request when a focused missing row becomes available.
Physical screen-reader event delivery remains an acceptance check.

## Broader development selection

An earlier extended quick selection, launched before the last corrections,
completed with **263 selected passed, 7 failed and 8 skipped**. One failure
identified the supported backup-move event; six identified an unintended review
after final configuration validation failed. Both were corrected without
weakening assertions or existing identity/error guards. The final targeted
commands above rerun the affected paths and new functionality. The full extended
selection was not rerun after those corrections. The eight skips were native
file-symlink creation requiring unavailable Windows privilege (error 1314);
the privilege-free junction paths were exercised.

## Acceptance still pending

These results do not establish the unchanged full coverage/dependency-audit gate,
a fresh packaged build, physical NVDA/JAWS/keyboard acceptance, German expansion
at all scales, high contrast, clean-machine behavior or live-provider acceptance.
Dialog size is bounded by the current working area, but physical scaling and
screen-reader speech behavior still need release acceptance. The pre-existing
identical-destination Move preview limitation remains documented and conservative.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started.
