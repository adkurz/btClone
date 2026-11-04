# Local test performance

## Running the checks

Use the locked environment and the same complete quality command:

```powershell
uv run --locked python scripts/check.py
```

The default is six processes for explicitly reviewed, independent integration
workflows. All other tests run serially after that group. No test is dropped.
Ruff, strict mypy, policy/catalog checks, complete coverage thresholds, Bandit
and pip-audit remain part of the full gate. Packaging and manual acceptance are
still separate. Use `--workers 1` for a completely serial comparison. Worker
counts are bounded to 1–8 and capped to the number of selected independent cases;
a single case runs without an xdist worker. The runner never chooses the machine's
entire CPU count. Use `--workers 3` on machines where six concurrent external
process workflows cause resource pressure.

Both test groups now stop after the first failure, allowing in-flight workers
to finish their owned cleanup. Failed builds no longer continue through hours
of remaining tests. `--keep-going` on `check.py` or `test_runner.py` explicitly
collects further failures for diagnosis. It cannot accept a failed run. A green
gate still requires every freshly collected test to complete exactly once.

Focused development keeps the documented selection:

```powershell
uv run --locked python scripts/check.py --quick
uv run --locked python scripts/check.py --quick --tests tests/test_remotes.py tests/test_phase10_native.py::test_schedule_information_follows_selection
```

Quick checks exclude integration/native tests and disable coverage; selected
files/node IDs run additionally, including their integration/native cases. Both
invocations preserve existing full coverage evidence. Selected files can overlap
the quick group; counts from the two invocations are not distinct test totals.

Use the quick command without `--tests` while working in other applications.
Native focus/keyboard tests need an unlocked, otherwise unused interactive
Windows desktop. Serial execution prevents tests from competing with each other;
it does not isolate them from physical input, switching applications, locking
the session or other windows. Posted keys target owned test windows and synthetic
modifiers are scoped to the test thread, but native focus still belongs to the
shared desktop. Run the full gate and selected native cases during a quiet
desktop session, or in a dedicated interactive test environment. Do not dismiss
a failure as interference without inspecting its assertion; preserve strict focus
checks and report an interrupted/interfered run separately from passed evidence.

For a standalone timing or coverage investigation:

```powershell
uv run --locked python scripts/test_runner.py --workers 3 --tests tests/test_remotes.py
uv run --locked python scripts/test_runner.py --workers 1 --tests tests/test_remotes.py
uv run --locked python scripts/test_runner.py --coverage --tests tests/test_remotes.py tests/test_test_runner_integration.py
```

These are focused investigations, not full-gate acceptance. The standalone
runner does not execute static/security/coverage-threshold checks. An optional
`--report-dir` must name a new directory. Existing directories are refused.

## Parallel policy and isolation

`scripts/pytest_gate.py` lists reviewed **functions**, not whole directories or
filename patterns. Its current workflows cover isolated configuration/remote
CRUD, protocol/SSH trust, Crypt, Bisync, local transfer/preview and scheduling
cases, plus reviewed directory-mount recovery/VFS workflows. Each case retains
its own workspace, SQLite state, configuration identity and exact credential namespace.
RC and writable WebDAV listeners use OS-assigned loopback ports. Test credentials
are deleted through the original real fixture cleanup. No configuration,
credential, process, controller or mutable database is shared between cases.

New functions default to serial, including new functions in approved files.
Native-marked tests always run serially, even if their function is listed.
GUI/focus tests, OAuth's fixed callback port, automatic drive-letter reservations,
login changes and other unreviewed Windows resources remain serial. Directory
mounts on the list use targets and caches within their own UUID workspace,
ephemeral authenticated RC ports, and finally cleanup of only their owned
processes. Mixed directory/automatic-drive matrices remain serial in full.
The groups never overlap in time. A function's new parameters must retain its reviewed
isolation assumptions. To extend the list, inspect all fixtures, environment and
process ownership, shared ports/names/volumes, module fixture scope, teardown and
failure paths; then run the complete function matrix with the selected workers.

The locked development dependency is `pytest-xdist==3.8.0`. The runner uses
`--dist=load --maxschedchunk=1` and disables worker restarts; it does not silently
retry a failed test. Small dispatch batches keep slow end-to-end cases from stranding a worker
behind a long private queue. Previously measured long cases run first, with
unknown/new cases ahead of them; ties retain collection order. Serial tests
retain their original order. This distributes independent parameter cases instead
of serializing the entire CRUD matrix on one worker. See the upstream [distribution policy](https://pytest-xdist.readthedocs.io/en/stable/distribution.html)
and [pytest-cov worker/subprocess coverage](https://pytest-cov.readthedocs.io/en/latest/xdist.html).

`scripts/test_timing.py` reads bounded JUnit timing hints from the latest complete
full run, or a complete standalone run if no full timings are available. Missing,
corrupt or oversized hints are ignored. Historical IDs are intersected with the
fresh inventory for ordering only: no result, skip, credential, configuration,
coverage data or acceptance decision is reused. No dependency/lockfile changes
are needed.

## Complete selection and current coverage

Before execution, a real collection writes `plan.json`. The runner validates
unique IDs and divides the inventory into disjoint groups. Argument files avoid
Windows command-line length limits. Test IDs must be stable between processes:
the uppercase-UUID validation case now has explicit IDs while retaining its
random invalid value and original assertions.

The controller records actual teardown completions from every worker and serial
test. Each selected ID must finish exactly once, with no foreign or missing IDs.
Collection errors, missing tests, worker crashes, test failures, duplicate or
missing completions stop the runner. Empty groups are skipped only when the
validated plan contains no tests for that group; an empty overall selection fails.

The runner owns selection, workers, temporary directories and coverage flags.
It clears inherited `PYTEST_ADDOPTS` and configured pytest `addopts`, including
filters, `--lf`, worker and coverage options. Supply affected paths/node IDs
through `--tests`, and workers through `--workers`. Old `PYTEST_ADDOPTS` examples
in dated validation reports are historical; new test temp roots live in the
current evidence directory.

Coverage uses the repository configuration and a previously nonexistent data
file inside the new run directory. pytest-cov merges the parallel workers and
their Python subprocesses; the serial group appends to **that same current run**.
Reports are generated only after both groups and their completion inventories
pass. The full gate checks that run's JSON directly with the unchanged
`check_coverage.py`: 95% per non-UI module, 85% overall, complete production file
inventory. No source modules or subprocess measurements are excluded.

A successful full test invocation also refreshes `.coverage`, `coverage.xml` and
`target/coverage.json` for existing local consumers. Failed or focused runs do
not publish those copies. Existing reports never establish a new gate result.
`complete.json` means only that the selected test inventory completed; it does
not mean coverage thresholds, dependency audit, packaging or release acceptance
passed. A failed later report/check retains its actual nonzero exit code.

## Faster fixtures and history setup

The 70 mocked mount cases formerly using the real `configs` fixture now use
`unit_configs`. They retain real isolated SQLite/Win32 file behavior but supply
test-only dependency/capability assessments. Unexpected subprocess or credential
backend access fails immediately. Real integration/native tests keep the original
`configs` fixture, actual executable validation, helper and vault behavior.
A collection guard rejects accidental mixing of real and unit configuration
fixtures across these test layers.

`tests/history_helpers.py` inserts historical filler through production encoding
and a single real SQLite transaction. Tests still perform the decisive production
`record()` calls across the 200-row pruning boundary, and retain all paging,
latest-result, error retention, restart and recovery assertions. Differential
tests compare batch preparation with the former individual writes and verify
rollback on an insertion error. No production transaction or durability setting
is changed.

The newer real and EN/DE native latest-result paging tests now use this same
batch helper for their first 198 filler rows, followed by three real `record()`
calls across the retention boundary. Their original paging, migration, status
and selectable-error assertions remain intact.

## Evidence and measurements

Every invocation prints its evidence directory under `target/checks/<id>` or
`target/test-runs/<id>`. `timings.json` records each command's elapsed seconds and
exit code, including failures. Test groups additionally write JUnit XML,
`--durations=30` output, collection/argument files, and completion manifests.
These are local test artifacts, not hosted automation.

### 2026-11-03 paired measurement

Eighteen real cases cover linked-config transfer safety, Bisync backup recovery
and live mount protection changes across all three sources and both protection
modes. Both invocations enable coverage, use the same locked environment and
fresh inventory, complete every ID exactly once, and run sequentially:

| Execution | Test-process wall time | Runner steps including collection/reports |
| --- | ---: | ---: |
| Serial, one process | 606.711 s | 609.407 s |
| Six reviewed workers | 177.396 s | 179.936 s |

The test-process measurement includes interpreter/worker startup and teardown.
This sample is **3.42 times faster (70.76% less time)**. Its 83 measured coverage
file records are exactly identical, including executed/missing lines and counts.
No threshold or assertion was relaxed. These sample measurements do not predict
the full suite's duration; the remaining native/shared-resource stage is serial.

```powershell
uv run --locked python scripts/test_runner.py --workers 1 --coverage --report-dir target/test-speed-baseline-01 --tests tests/test_transfer_config_target.py tests/test_bisync_recovery.py::test_recover_preview_preserves_backups_and_runs_without_resync tests/test_phase7_mounts.py::test_protection_change_blocks_open_writes_then_rebuilds_launch
uv run --locked python scripts/test_runner.py --workers 6 --coverage --report-dir target/test-speed-parallel-01 --tests tests/test_transfer_config_target.py tests/test_bisync_recovery.py::test_recover_preview_preserves_backups_and_runs_without_resync tests/test_phase7_mounts.py::test_protection_change_blocks_open_writes_then_rebuilds_launch
```

Use new report directories when repeating. Evidence:
`target/test-speed-comparison-01.json` and each run's plan, completions, JUnit,
timings and coverage. Broader verification is recorded in
[Testing](archive/TESTING_THROUGH_2026-11-04.md#slow-serial-test-acceleration--2026-11-03).

### Initial 2026-10-28 measurements

The 2026-10-28 baseline measured 2,205 quick tests in **69.03 seconds**. The
six real CRUD cases took **128.05 seconds** serially and **57.60 seconds** in
three source-isolated processes, both with cProfile and without coverage. This
55% sample improvement is not a prediction for the full suite. Four mount test
modules accounted for 29.35 seconds of the quick baseline; 70 quick cases used
real dependency setup. Subsequent implementation verification and limitations
are recorded in [Testing](archive/TESTING_THROUGH_2026-11-04.md#test-runner-performance).

No production code, application UI, gettext message or credential/security policy
changes. English/German workflows and screen-reader acceptance retain their
existing requirements. Phase 10 acceptance is unchanged.
