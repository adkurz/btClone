# Scoped rclone performance verification

For the follow-up investigation against the current Python 3.15 environment,
including remaining duplicate reads and the HTTP-client experiment, see
[remote workflow performance analysis](RCLONE_PERFORMANCE_ANALYSIS.md).
Its recommendations are not implemented by that investigation.

Date: 2026-10-15. Scope: reduce repeated executable validation and provider queries
in the existing remote workflows. No tests, source/protection matrices, dependency
versions, configuration/credential rules or acceptance thresholds are removed.

## Implementation

`infrastructure/executable_lease.py` reuses validation only while the executable
and its ancestors remain held by the existing Windows sharing policy. The lease
is thread-owned and invalidated on exit; copied contexts cannot extend its
lifetime. A different path/hash receives a separate validation. Every entry checks
cancellation. `application/remote_operations.py` scopes this to synchronous remote
worker calls, including nested steps; return to a dialog releases the handles.
The next answer/Save operation starts a fresh validation.

`RemoteService.registry()` keeps one immutable public provider schema in memory,
bound to executable path/hash, cwd and the sanitized launch environment. Cache
hits still require executable validation. Failed validation, a changed key,
failed/malformed replacement queries and changes during a query cannot authorize
reuse of an old schema. Neither configuration definitions nor secrets are cached.

Controllers still start against their exact immutable launch contexts and close
after each existing step. Configuration readback, source rediscovery, observation
checks, credential retrieval, candidate validation and durable commit/recovery
remain in place. This is not a persistent controller pool. See
[ADR 0004](adr/0004-dynamic-remotes.md).

## Paired development measurement

The same six disposable real CRUD cases cover all three source modes and both
protection modes. The earlier analysis measured the production implementation
before this optimization; the intervening quick-check tooling did not change it.
Both measurements used cProfile without coverage, with unchanged CRUD tests:

```powershell
uv run --locked python -m cProfile -o target/test-performance-crud.prof -m pytest -q tests/test_remotes.py -k test_real_crud_modes_sources --durations=10 --junitxml=target/test-performance-crud.xml
uv run --locked python -m cProfile -o target/rclone-reuse-crud.prof -m pytest -q tests/test_remotes.py -k test_real_crud_modes_sources --durations=10 --junitxml=target/rclone-reuse-crud.xml
```

| Measurement | Before | After |
|---|---:|---:|
| Pytest elapsed time, six cases passed | 170.15s | 141.26s |
| Direct `subprocess.Popen` calls | 332 | 296 |
| Authenticated RC controllers | 267 | 231 |
| Full executable fingerprints | 426 | 136 |
| Time in executable fingerprinting | 25.998s | 8.335s |
| Provider schema queries/parses | 42 | 6 |

The paired workflow is approximately 17% faster, with 68% fewer full executable
fingerprints and 86% fewer provider queries. This is one development measurement
per version with profiler overhead, not a statistically repeated benchmark or a
claim about full-suite runtime. Controller and hash timings overlap and must not
be added. Python children started by external rclone are outside the parent
profiler's direct Popen count.

Local evidence: `target/test-performance-crud.log`,
`target/rclone-reuse-crud.log`, both `.prof`/JUnit files,
`target/rclone-reuse-crud-functions.txt` and
`target/rclone-reuse-performance.json`. Profiles and disposable test artifacts
remain unversioned.

## Automated regression verification

Final development checks:

```powershell
uv run --locked python scripts/check.py --quick
```

Exit 0: **592 fast tests passed in 6.64s**, Ruff lint/format (231 Python files),
strict Pyright (zero errors/warnings), compatibility policy and validation/
compilation of all 420 German messages passed. Bandit reported zero medium/high
findings and the eight existing low findings. Evidence:
`target/rclone-reuse-final-quick.log`.

The additional workflow selection also passed (exit 0):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_executable_lease.py tests/test_remote_registry_cache.py tests/test_config_boundaries.py tests/test_configurations.py tests/test_remote_faults.py tests/test_remote_review_regressions.py tests/test_remote_drafts.py tests/test_remote_setup_cancel.py tests/test_phase5_oauth.py tests/test_phase5_remotes.py tests/test_remote_test_trust.py tests/test_remote_native.py tests/test_remotes.py::test_preserve_secrets_and_block_dependent_mutations
```

The selected invocation passed **140 tests in 1,210.63s (20:10)**. It includes
real Windows file sharing, all source/protection combinations, external edits,
missing credentials, plaintext without keyring, candidate/readback failures,
durable recovery, explicit draft saving/cancellation, real Crypt content round
trips, loopback OAuth and SSH trust boundaries, and four actual native remote
workflows spanning English/German and both protection modes. The final quick
command above also covers three additional worker-scope regressions. Counts
overlap and must not be added as distinct cases. Evidence:
`target/rclone-reuse-focused.log`.

The full suite/coverage gate and dependency audit were not rerun for this bounded
optimization. Existing coverage evidence is not treated as evidence for the new
modules; the unchanged full gate remains required for phase/release acceptance.

## Fresh standalone verification

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/rclone-reuse-2026-10-15
git diff --check
```

Both passed (exit 0), using locked CPython 3.14.7 Windows x64 and PyInstaller
6.22.3. The new Onedir has **1,964 files**, its complete
`_internal` tree and no bundled rclone or WinFsp. With real external rclone
**1.75.2**, automatic verification passed two language starts, three damaged-catalog
recovery starts, four plaintext and four encrypted configuration starts, deleted-
credential helper rejection, cross-identity helper delivery, four remote metadata
probes and four remote-identity restarts. The build's incomplete marker was
removed only after successful verification.

Evidence: `target/rclone-reuse-package.log`,
`dist/rclone-reuse-2026-10-15/package-evidence.json` and its referenced
`target/phase3-package-2f3072a0-0e30-4e0c-b86c-1f08d5d76f56/package-config-evidence.json`.
This is development-machine standalone integration, not fresh-login, clean-machine,
live-provider or manual screen-reader acceptance.

## Security, accessibility and localization impact

New regressions cover nested lease reuse, errors and cancellation, separate
paths/hashes, copied/expired contexts, invalid executable selections and release
before the next UI interaction. A real Windows fixture checks denied write/rename
while held and detects changed content after release. Cache regressions cover
path/hash/cwd/environment changes, failed/malformed queries and failed hit
validation. Real source/protection fixtures compare cached schemas with fresh RC
metadata, reject external edits and retain the missing-credential locked state;
plaintext fixtures prohibit keyring access.

No widgets, labels, focus rules or application messages changed. English/German
catalog and relevant native workflow checks remain part of focused verification;
they do not establish fresh manual NVDA/JAWS acceptance. Phase acceptance is
unchanged, including Phase 5's pending manual/live-account acceptance.
