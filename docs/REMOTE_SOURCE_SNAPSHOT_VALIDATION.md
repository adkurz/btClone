# Scoped source readback for remote draft preparation

Date: 2026-10-16. Scope: implement recommendation 3 from the
[performance investigation](RCLONE_PERFORMANCE_ANALYSIS.md), after the shared-view
and controller-owned HTTP-client changes. No dependency or phase scope change.

## Implementation and safety boundaries

`application/config_source_snapshot.py` supplies a typed source readback inside
the existing config lease. `RemoteService.begin()` uses this one read for provider/
dependency validation, remote UUID reconciliation and same-mode in-place candidate
preparation. `ConfigCommit.prepare()` accepts this optional authority only for
replacement of that exact source without a protection/password change. Import,
export, restore, protection changes and basic duplicate/rename/delete retain their
existing independent source-read path.

The snapshot belongs to its service and originating thread. It records the exact
binding, executable/hash, working directory, state directory and sanitized launch
environment; current location inputs must still match. Copies share expiry and
the private readback dictionary. Context exit expires all copies and clears that
dictionary on success, failure or cancellation, before a dialog can wait. Repr
excludes the entire snapshot state. Callers receive independent dictionaries for
the existing bounded setup before-state; no snapshot enters `Setup`, the GUI,
SQLite, diagnostics or a later explicit Save. Dictionary disposal does not promise
Python memory zeroization.

Reuse retains the live pending-state, held executable and encrypted credential
lookup checks. Plaintext never probes keyring. Default discovery still runs at
the same operation-entry boundaries; the removed source dump did not rediscover
the default. Complete source observations (including identity, target, bytes,
protection and access state) are checked at capture and before/after the copy.
The bytes read for the copy must match the recorded source hash before a private
candidate is created. Source/context changes fail rather than using old values.

Same-mode backups, actual rclone candidate validation, post-mutation readback,
unknown-field/credential preservation, explicit Save, commit intent, held-target
comparison and final target readback remain. Controllers still close at their
existing step boundaries. No persistent process, cross-operation definition
cache, automatic retry or stale full-file rollback is introduced.

## Paired performance evidence

The retained six-case workflow harness was adapted only to name separate output
artifacts and omit the unrelated HTTP-only batches. No production behavior is
substituted. Before and final after runs use the same locked CPython 3.15.0,
wxPython 4.3.2, HTTPX 0.28.1 and real external rclone 1.75.2, with cProfile enabled
and coverage disabled. Both runs exited 0 with 96 measured steps, using disposable
files and unique test credential namespaces deleted afterward. Plaintext fixtures
reject keyring access; assertions preserve read-only/original bytes, explicit
draft Save, expected stored values, committed views and cleared journals.

```powershell
uv run --locked python target/source_snapshot_probe_20261016.py before > target/source-snapshot-before.log
uv run --locked python target/source_snapshot_probe_20261016.py after > target/source-snapshot-after.log
uv run --locked python target/summarize_source_snapshot_measurement.py
```

The local harness/summary scripts, JSON, profiler counters and logs are ignored
investigation artifacts under `target`, not new supported application commands.
Final evidence: `target/source-snapshot-before-2026-10-16.json`,
`target/source-snapshot-after-2026-10-16.json` and
`target/source-snapshot-performance.json`. The intermediate implementation's
measurement is retained separately as `source-snapshot-after-initial-*`: its extra
default-location probe at reuse reduced the benefit. The final implementation
preserves the original discovery boundary and directly rechecks live file,
executable, credential and context authority instead.

Times below are single observations in seconds for the affected Next preparation
step. User think time, widget creation and external provider/browser latency are
excluded. Each row uses the same source and protection mode before and after.

| Source / protection | Create before | Create after | Edit before | Edit after |
|---|---:|---:|---:|---:|
| Default / plaintext | 2.078 | 1.823 | 2.149 | 1.790 |
| Default / encrypted | 3.696 | 3.186 | 3.646 | 3.166 |
| Explicit / plaintext | 1.614 | 1.377 | 1.689 | 1.360 |
| Explicit / encrypted | 3.309 | 2.603 | 3.316 | 2.645 |
| Private / plaintext | 1.601 | 1.391 | 1.636 | 1.320 |
| Private / encrypted | 3.374 | 2.620 | 3.240 | 2.663 |

Preparation improved by **12.3-22.4%** in these observations. The sum of the twelve
affected steps fell from **31.350s to 25.945s (17.2%)**. Each now starts four RC
controllers instead of five and makes three dumps instead of four; preparation
totals fall from **60 to 48 controllers** and **48 to 36 dumps**. Real tests also
distinguish paths: exactly one source read and two candidate readbacks per Next.

The sum of all 96 measured steps fell from 92.276s to 87.559s, about 5.1%. This is
summed operation time, not harness wall time or pytest elapsed time. Unchanged
steps have ordinary run-to-run variation. These are local small-configuration
measurements, one run per final version, not statistically repeated benchmarks,
full-suite speed claims or guaranteed live-provider latency.

## Regression verification

Thirty fast cases in `tests/test_config_source_snapshot.py` cover independent
dictionaries, repr redaction, shared expiry of copied objects, exceptions,
cross-thread rejection, source/executable/context/environment changes, exact
location-input changes, credential loss, missing credential references, pending
recovery, cancellation, changed file identity/target/protection/access and bad
copied bytes. Unsupported action/destination/protection/password combinations
cannot use a snapshot. The scoped authority cannot authorize another operation.

Nineteen real-rclone cases in `tests/test_remote_source_snapshot.py` cover create
and edit across all three sources and both protection modes, original-byte
preservation until Save, unchanged unrelated definitions, retained candidate and
target readback, and disposal before dialog review. Injected boundary failures use
actual disposable file edits/replacement, changed copy bytes, writes during copy,
candidate mismatch, cancellation and deleted test unlock credentials. External
newer data is preserved. Candidate validation failure retains the existing
prepared journal; pre-copy failures do not publish or create a pending mutation.

The first focused run passed 44 cases in 123.63s before five additional fast
negative cases were added. Initial Ruff/Pyright feedback identified a loop-local
test initialization and private lifecycle accesses; these were corrected without
suppressions. The first green quick gate passed 644 fast cases. The final results
below supersede these intermediate counts; counts overlap and must not be added.

Separate new-module coverage (exit 0):

```powershell
$env:COVERAGE_FILE='target/source-snapshot-unit.coverage'
uv run --locked python -m pytest -q tests/test_config_source_snapshot.py --cov=btclone.application.config_source_snapshot --cov-report=term-missing --cov-branch
```

**30 passed in 0.69s; 100% of 64 statements and 18 branches**, with no missing or
partial branches. Evidence: `target/source-snapshot-unit-coverage.log`. This
separate file does not replace or establish repository-wide coverage acceptance.

Final quick/integration/native gate (exit 0):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_source_snapshot.py tests/test_remote_source_snapshot.py tests/test_config_boundaries.py tests/test_configurations.py::test_real_keyring_conversion_rotation_restore_and_private_create tests/test_remotes.py tests/test_remote_drafts.py tests/test_remote_setup_cancel.py tests/test_remote_faults.py::test_setup_responses_fail_closed tests/test_phase5_oauth.py tests/test_phase5_remotes.py tests/test_remote_native.py
```

Ruff lint/format (246 Python files), strict Pyright (zero errors/warnings), rclone
compatibility policy and validation/compilation of all 422 German messages passed.
The fast layer passed **649 tests in 5.95s**; the selected layer passed **133 cases
in 1,063.25s (17:43)**. Counts overlap and must not be added as distinct tests.
Bandit reported zero medium/high findings and the nine existing low findings.
Evidence: `target/source-snapshot-quick-focused.log`.

The selection includes all new scope/copy-fault regressions, all six real CRUD
and explicit-draft source/protection cases, source/executable/revision boundaries,
real credential conversion/rotation/restore/private creation, stale/expired/
cancelled drafts, fresh explicit Save and retained recovery, malformed/failed
provider responses, actual loopback OAuth completion/reauthorization and failure
paths, nested Crypt/wrapper graphs across all six combinations, writable-WebDAV
Crypt content round trips in both protection modes, and native English/German
remote workflows in both protection modes. These are real disposable local
integration cases; they do not establish live-provider or manual acceptance.

## Fresh standalone verification

All final commands passed (exit 0):

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/source-snapshot-2026-10-16
uv run --locked python scripts/package.py --check-only dist/source-snapshot-2026-10-16/btClone
git diff --check
```

The fresh **1,982-file Onedir** retains its complete `_internal`, Python 3.15 and
wxPython 4.3.2 runtime, catalogs and manifest, with no bundled rclone or WinFsp.
Automatic verification against external rclone 1.75.2 passed two language starts,
three damaged-catalog recovery starts, four plaintext and four encrypted starts,
deleted-credential helper rejection, cross-identity delivery, four remote metadata
probes and four remote identity restarts. The structural check passed and no
incomplete-build marker remains. The initial check-only invocation omitted its
path argument and was rejected before inspecting/changing the build; the corrected
command above passed.

Evidence: `target/source-snapshot-package.log`,
`target/source-snapshot-package-check.log`,
`dist/source-snapshot-2026-10-16/package-evidence.json` and the referenced
`target/phase3-package-08c09fa7-e624-448e-8c00-3f17eaae28d2/package-config-evidence.json`.
This is development-machine standalone integration, not clean-machine or manual
screen-reader acceptance.

## Impact and acceptance boundary

No widgets, focus rules or application messages change; existing English/German
error mapping and catalogs apply. External configurations stay in place with
unchanged source/protection policy. No schema migration, credential backend,
dependency or external installation changes. Real local peers do not establish
live provider/browser or manual screen-reader acceptance.

The unchanged full suite/coverage gate, dependency audit, physical-keyboard,
NVDA/JAWS, scaling/high-contrast, clean-machine and live-account acceptance were
not rerun for this bounded optimization. Phase acceptance is unchanged; Phase 5
remains **Implementation complete — acceptance pending**. The prior runtime
full-suite focus finding is not resolved by this change.
