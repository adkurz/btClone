# Local test performance

## Running the checks

Use the locked environment and the same complete quality command:

```powershell
uv run --locked python scripts/check.py
```

On one Windows test environment, the full check aims for about 30 minutes and
should finish within an hour. Record elapsed time with the run evidence below.
Package verification runs separately. The default uses up to seven worker
processes. Use `--workers 1` for a completely serial comparison or
`--workers 3` if concurrent rclone processes cause resource pressure.

Both test groups now stop after the first failure, allowing in-flight workers
to finish their owned cleanup. Failed builds no longer continue through hours
of remaining tests. `--keep-going` on `check.py` or `test_runner.py` explicitly
collects further failures for diagnosis and runs the serial group after a
completed parallel group with test failures. Incomplete groups still stop the
run. A green gate requires every freshly collected test to complete exactly
once and all groups to succeed.

Focused development keeps the documented selection:

```powershell
uv run --locked python scripts/check.py --quick
uv run --locked python scripts/check.py --quick --tests tests/test_remotes.py tests/test_scheduling_native.py::test_schedule_information_follows_selection
```

Quick checks exclude integration/native tests and disable coverage; selected
files/node IDs run additionally, including their integration/native cases. Both
invocations preserve existing full coverage evidence. Selected files can overlap
the quick group; counts from the two invocations are not distinct test totals.

Use the quick command without `--tests` while working in other applications.
Native workflow and keyboard-command tests use the interactive Windows desktop.
Posted keys target owned test windows and synthetic modifiers are scoped to the
test thread. [Actual keyboard focus is verified manually](TESTING.md#manual-focus-verification).

For a standalone timing or coverage investigation:

```powershell
uv run --locked python scripts/test_runner.py --workers 3 --tests tests/test_remotes.py
uv run --locked python scripts/test_runner.py --workers 1 --tests tests/test_remotes.py
uv run --locked python scripts/test_runner.py --coverage --tests tests/test_remotes.py tests/test_test_runner_integration.py
```

The standalone runner does not execute static/security/coverage-threshold checks. An optional
`--report-dir` must name a new directory. Existing directories are refused.

## Parallel policy and isolation

`scripts/test_resources.py` and `scripts/test_windows_resources.py` list
reviewed **functions** and their resource requirements. The lists cover isolated configuration/remote
CRUD, protocol/SSH trust, Crypt, Bisync, local transfer/preview and scheduling
cases, plus the explicit directory-mount round trip and manager-restart workflows. Each case retains
its own workspace, SQLite state, configuration identity and exact credential namespace.
RC and writable WebDAV listeners use OS-assigned loopback ports. Test credentials
are deleted through the original real fixture cleanup. No configuration,
credential, process, controller or mutable database is shared between cases.
The underlying same-user Windows vault is shared even by unique namespaces.
Production SecretStore operations therefore serialize through the bounded private
vault mutex, including helpers. A separate serial integration regression starts
six owned Python process trees, verifies 600 write/read/delete cycles and checks
that no credentials remain in its newly allocated test namespace.

The parallel phase includes a worker group for each reviewed Windows resource:
the desktop, automatic WinFsp drive letters and the fixed OAuth callback port.
Tests within each group run one at a time in collection order. Groups for
distinct resources can overlap with one another and with reviewed independent cases.
Reviewed native cases that interact only with windows owned by their process
can run independently or in a drive or OAuth group when they use that resource.
Desktop workflows that need exclusive access exercise native controls and
keyboard commands in the desktop group or the separate serial phase. Actual focus is verified
manually.

A new or unreviewed test runs in the separate serial phase. With enough free
letters, the OAuth and desktop groups can each use a private drive pool for
reviewed cases that need both resources. Without a private pool, those cases
stay in the serial phase. Login registration and the vault
stress test stay in that phase. No other test is scheduled during the serial
phase. An approved directory mount uses its own target and cache, authenticated
ephemeral RC port, and cleanup restricted to its own processes.
Drive cases reviewed for separate drive pools use up to three disjoint sets of
free drive letters, with two letters per pool. Each pool's worker uses that set
for automatic reservation and keeps it through recovery and teardown. Windows
still checks the actual drive state and reserves the actual target. These
are real WinFsp drives and work under enforced RedirectionGuard. Cases that
exercise unrestricted automatic selection or select drives in a child manager
run in the separate serial phase when pools are active. If there are too
few free drives or workers for two pools, the runner uses one drive group
with the ordinary automatic search.

Explicit folder-success cases skip when RedirectionGuard disallows them; the
real rejection-before-launch regression still executes. No mitigation is disabled.
The manager-crash recovery test separates the six directory-mount source and
protection pairs from the two automatic-drive cases. Both use the same recovery
assertions. Only the directory cases are scheduled independently. The test contains the
child manager's process tree on failure and verifies that the manager's own job
releases the mount before closing the outer test job.
The ordinary WinFsp round trip runs its six directory cases independently
and ten automatic-drive cases in drive pools. One fixed-drive case and one
network-drive case exercise unrestricted automatic selection. All twelve real
drive cases use the same assertions. The identical-file Move previews and locked-source deletion test work inside per-case local
directories and clean up the owned transfer and preview on failure.
The wrapped transfer cache check runs all 18 source/protection/backend cases in
parallel. Its cache path is inside the case's private state directory. The real
transfer and independent rclone config edit use case-owned local files and
authenticated loopback listeners, independent of shared WinFsp targets.
A function's new parameters must retain its reviewed isolation assumptions.
To extend the lists, inspect all fixtures, environment and process ownership,
shared ports/names/volumes, module fixture scope, teardown and failure paths,
then run the complete function matrix with the selected workers.

The locked `pytest-xdist` uses `--dist=loadgroup` when Windows resource groups
are present. Each exclusive resource is dispatched as one group, then independent
cases are dispatched individually. Resource groups start with the largest
measured workload first. Independent cases are spread across modules to avoid
starting a whole matrix of similar rclone workloads at once. Within a module,
they retain collection order. When the selection has only independent and serial cases, the
runner uses `--dist=load --maxschedchunk=1` and longest-first ordering, with
cases without timing history at the front. Both modes disable worker restarts.
In a grouped fail-fast run, workers finish
current tests and stop before accepting another queued test.

`scripts/test_timing.py` reads bounded JUnit timing hints from the latest complete
full run, or a complete standalone run if no full timings are available. Missing,
corrupt or oversized hints are ignored. Historical IDs are intersected with the
fresh inventory for ordering only: no result, skip, credential, configuration,
or coverage data is reused. No dependency/lockfile changes
are needed.

## Complete selection and current coverage

Before execution, a real collection writes `plan.json`. The runner validates
unique IDs and divides the inventory into disjoint groups. For `loadgroup` the
workers check their assignments, including disjoint drive pools, before starting. Argument files avoid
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
through `--tests`, and workers through `--workers`. Test temp roots live in the current evidence directory.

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
not mean coverage thresholds, dependency audit or packaging checks
passed. A failed later report/check retains its actual nonzero exit code.

## Fixtures and history setup

Mocked mount tests use `unit_configs` for isolated SQLite/Win32 file behavior
and test-only dependency/capability assessments. Unexpected subprocess or
credential backend access fails immediately. Integration and native tests use
`configs` for real helper and vault behavior. Each pytest process reuses the
successful setup assessment of the installed rclone while its filesystem
identity matches. A changed executable is assessed again. The tests still run
real rclone with the normal launch-time validation, and dependency tests
exercise executable selection separately. A collection guard keeps the fixtures
in their respective test layers.

`tests/history_helpers.py` batch-inserts filler using production encoding and
a real SQLite transaction. Tests call production `record()` across the 200-row
pruning boundary to verify paging, latest results, error retention, restart and
recovery. The batch helper has equivalence and rollback tests. The latest-result
native paging test runs in English and checks selectable error details.

The nonempty-directory NTFS test advances the retry clock while exercising
native filesystem calls. A separate regression keeps a real delete-sharing
reader open during cleanup.

## Native workflow and assistant coverage

The transfer-selection regression exercises the real native list, menu and
worker completion with a prepared profile and ready remote state. The
separate slow-poll workflows still run real mounts and transfers with
plaintext and encrypted configurations.

The Add remote test starts on Transfer profiles and cancels at each of the
three stages. It checks that cancellation preserves the page and submits no
configuration change. The shortcut test covers Ctrl+N separately. Missing-file
recovery runs once per source and protection pair. A separate native test
checks the reload shortcuts and keyboard context menu with no active file.

Settings-page tests cover visible fields, checkbox-only settings, re-entry
and one real Dropbox provider schema.
The Crypt assistant still performs a real save for all six source/protection
pairs. Five use the provider defaults. The encrypted explicit-path case saves
changed filename and directory-name encryption options in place. Both modes
still exercise defaults. Cancel, Back and recollection keep both protection
modes.

## Run evidence

Every invocation prints its evidence directory under `target/checks/<id>` or
`target/test-runs/<id>`. `timings.json` records each command's elapsed seconds and
exit code, including failures. Test groups additionally write JUnit XML,
`--durations=30` output, collection/argument files and completion manifests.
These are local test artifacts, not hosted automation. Compare fresh runs in
the same locked environment; old timing hints affect ordering only, never
selection, results or coverage.
