# Searchable transfer preview validation — 2026-10-24

Status: **Implementation complete — acceptance pending**. This is a focused
Phase 9 extension; scheduling, bisync and the first-release gate remain outside it.

## Behavior and safety

- Review includes Summary and Planned changes tabs. Name is first, followed by
  Changes on (Source/Destination), Action, Type and Relative path. Side is explicit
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
