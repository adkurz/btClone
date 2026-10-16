# Remote workflow performance investigation

Date: 2026-10-16. The original investigation below changed no production behavior.
Recommendations 1, 2 and 3 were subsequently authorized and implemented; see the
separate [shared-view verification](CONFIG_OVERVIEW_VALIDATION.md) and
[HTTP client verification](RCLONE_HTTP_CLIENT_VALIDATION.md), and
[source-read verification](REMOTE_SOURCE_SNAPSHOT_VALIDATION.md).
The original recommendations/measurements below are historical.
Phase scope and acceptance remain unchanged.

## Result

There is further room to reduce repeated work without removing security checks.
The most useful first change is to build configuration and remote-list results
from one fresh, revision-bound read in a single worker operation. A controller-owned
HTTP client is another small, bounded change. Deduplicating source reads during
draft preparation needs more careful transaction work and should follow separately.
Long-lived controllers or cached configuration/credential results are not required.

The executable lease and immutable provider-schema cache from the
[previous optimization](RCLONE_PERFORMANCE_VALIDATION.md) are already present.
Repeating that recommendation would not address the remaining delays.

## Current measurements

Environment: locked CPython 3.15.0 x64, wxPython 4.3.2, HTTPX 0.28.1 and actual
external rclone 1.75.2. The executable's parent directory contains `1.75.1` in its
name; its real version output and the dependency fixture identify 1.75.2.
No installation or production configuration was changed.

The unchanged six-case real CRUD matrix passed:

```powershell
uv run --locked python -m cProfile -o target/performance-current-crud-2026-10-16.prof -m pytest -q tests/test_remotes.py -k test_real_crud_modes_sources --durations=6 --junitxml=target/performance-current-crud-2026-10-16.xml
```

Result: **6 passed, 1 deselected in 145.16 seconds**. The selected cases span all
three source modes and both protection modes. The deselected case is outside this
benchmark, not a skip. The profile records 231 RC controllers, 486 HTTP requests,
136 full executable fingerprints and 296 direct process launches. Controller
readiness takes 50.11 cumulative seconds; HTTP calls take 47.70, executable
fingerprinting 8.42 and TLS-context creation 2.05. These times overlap and must
not be added. The earlier 141.26-second result used a different Python baseline;
these two single runs do not establish a performance regression.

A separate disposable harness measured the native workflow's service steps:

```powershell
uv run --locked python target/performance_probe_20261016.py > target/performance-stages-2026-10-16.log
```

The harness and its JSON/log evidence are local, ignored investigation artifacts,
not a maintained application command. Its first attempt stopped before setup
because its parent test directory was absent; the corrected run exited 0 with
108 measurements. There was no production-code patch or behavior substitution in
the workflow measurements. The HTTP experiment below substitutes only client
ownership within the harness. Every RC request still reaches real rclone.

All six source/protection cases assert that read-only operations preserve source
bytes, draft preparation leaves the original unchanged, explicit Save publishes
the requested values, and no pending journal remains. Plaintext cases prohibit
keyring backend access. Encrypted cases use uniquely named test credentials,
deleted on completion. Files remain under `target/performance-investigation`;
no cloud backend or production configuration is used.

Times below are seconds. List/editor/warm-catalog entries are medians of three
consecutive observations per case; other entries are single observations. They
exclude user think time, the wx result timer and actual widget creation/rendering.
The provider cache is already warm for editor and warm-catalog measurements.

| Service step | Explicit plaintext | Explicit encrypted | Default plaintext | Default encrypted | Private plaintext | Private encrypted |
|---|---:|---:|---:|---:|---:|---:|
| List | 0.39 | 0.74 | 0.62 | 1.01 | 0.41 | 0.74 |
| Open editor | 0.40 | 0.71 | 0.65 | 0.98 | 0.39 | 0.74 |
| Open create catalog, warm | 0.41 | 0.73 | 0.60 | 0.98 | 0.39 | 0.74 |
| Open create catalog, cold | 0.73 | 1.03 | 0.95 | 1.32 | 0.73 | 1.03 |
| UI refresh: reload then list | 0.76 | 1.51 | 1.49 | 2.08 | 1.31 | 1.47 |
| Create: Next prepares draft | 1.76 | 3.34 | 2.25 | 4.06 | 1.69 | 3.41 |
| Create: explicit Save | 0.81 | 1.43 | 1.42 | 2.27 | 0.76 | 1.47 |
| Edit: Next prepares draft | 1.74 | 3.36 | 2.31 | 3.90 | 1.75 | 3.41 |
| Edit: explicit Save | 0.76 | 1.44 | 1.31 | 2.34 | 0.74 | 1.42 |
| Additional refresh after Save | 0.77 | 1.40 | 1.37 | 1.95 | 0.78 | 1.44 |

These are local development measurements with cProfile overhead and very small
local-backend configurations, not statistical benchmarks or live-provider/OAuth
latencies. Single-observation variation is visible in the private plaintext
refresh. Encryption adds actual unlock/helper work; default discovery adds real
`config file` probes. Neither can simply be disabled for performance.

## Recommended changes, in order

### 1. Produce both views from one fresh worker result

`RemoteController.refresh()` submits `ConfigBindingService.reload()`. The resulting
`ConfigurationController.render()` calls `configuration_changed()`, which submits
`RemoteService.list()`. Both service calls read definitions using separate RC
controllers. Each measured refresh therefore starts two controllers and issues
two `config/dump` requests, even when no intervening action occurred.
`RemoteWorkflows.completed()` renders the committed rows and then triggers this
same refresh. Default-source commit also performs an internal reload.

Introduce one service operation returning the validated `ConfigView` and remote
UUID/revision rows together. Keep full definitions inside the worker, derive both
public results from that same fresh read, and deliver them together to the GUI.
Use the result to refresh both views after Save as well. This can remove one
controller/read from ordinary refresh and avoid redundant post-save work; a
measured optimized end-to-end saving is not yet available.

Retain source/default-location validation, actual protection and credential
checks, final file identity/hash checks, remote UUID reconciliation and error
states. A result is authoritative only for its recorded revision. Every later
edit/Save still performs its own checks. Do not add a timeout-based remote-list
cache or pass secret-bearing definitions to widgets. Preserve list selection,
focus restoration and reviewable status in English/German.

### 2. Own one HTTP client per short-lived RC controller

`ConfigController.call()` currently creates and closes an `httpx.Client` on every
request. Even `core/version` followed by `config/dump` uses two transports and
two certificate-store initializations. The installed HTTPX transport initializes
a TLS context even for the local HTTP endpoint. The upstream
[client documentation](https://www.python-httpx.org/advanced/clients/) confirms
that retaining a Client enables connection pooling.

An isolated experiment issued 20 authenticated `core/version` requests against
one already-running real controller, three batches per variant and protection
mode. Client construction is included; process startup/unlock is excluded:

| Median batch time | Fresh client per request | One shared client |
|---|---:|---:|
| Plaintext binding | 0.402s | 0.049s |
| Encrypted binding | 0.324s | 0.034s |

This is an approximately 88-89% reduction for this transport microbenchmark,
not for creation/editing as a whole. Typical controllers currently make only two
requests, so their total gain will be much smaller. OAuth polling or multi-request
steps may benefit more; those flows were not benchmarked here.

Create the client before the readiness request, use it only with that controller's
exact loopback URL and random authentication, and close it on every exit before
discarding credentials. Keep `trust_env=False`, TLS verification defaults,
timeouts, no redirects, route/size bounds, cancellation and error classification.
Do not share clients/authentication across controllers, configurations or user
interaction boundaries. No TLS verification change was used in the experiment.

### 3. Deduplicate unchanged source reads within draft preparation

Next currently starts five controllers: the source snapshot, a second source
read in `ConfigCommit.prepare()`, candidate-copy validation, the actual
create/update continuation, and post-mutation candidate readback. The measured
create/edit Next step therefore makes four dumps plus one mutation, in addition
to five readiness requests. Explicit Save starts another two controllers, or
three for a default source. These are separate from the UI refresh.

The first two reads are candidates for sharing a typed, revision-bound source
snapshot within the same synchronous worker operation. Any such refactor must
verify the source bytes/identity again at the copy/commit boundaries, retain
same-mode backups, candidate validation/readback, credential failure behavior,
and the durable journal. Never reuse a pre-dialog snapshot for explicit Save.
Do not remove these checks merely because an earlier dump succeeded.
The time saved and correctness under external edits still need implementation
and negative-path regression evidence.

## Boundaries and further verification

A global persistent `rcd` or cached credentials/definitions are not a safe shortcut.
In the selected rclone version, configuration storage detects external changes
through modification time/size and can retain previous data after a reload error;
see the [versioned storage implementation](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/configfile/configfile.go).
That behavior does not replace btClone's stronger byte/identity and credential
checks. Keep separate controller contexts for original files and candidates.

The profile also attributes 12.12 cumulative seconds to the Windows primary-thread
resume adapter across 296 launches. It enumerates system threads to find each
suspended child's initial thread. Retaining the native thread handle from process
creation might avoid that work, but changes process ownership infrastructure.
This is a lower-priority experiment; never resume a child before Job assignment
or weaken owned-tree cancellation to save startup time.

Before reporting an optimization as complete, compare the same workflows before
and after on the same runtime, retain all six source/protection cases, and add
stale-result/external-edit/missing-credential/cancellation/cleanup regressions.
Exercise English/German native list/focus and draft Save/Cancel behavior. Use the
documented quick gate plus affected real/native tests; expand checks when the
actual implementation scope requires it.

This investigation changed documentation only. No production security,
accessibility, localization, dependency or phase behavior changed. Full quality/
coverage, audit, packaging, live-provider, physical-keyboard, NVDA/JAWS and
clean-machine acceptance were not rerun. Phase 5 remains **Implementation complete
— acceptance pending**; this work does not resolve the previously documented
runtime full-suite focus failure.
