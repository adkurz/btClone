# Controller-owned HTTP client verification

Date: 2026-10-16. Scope: implement recommendation 2 from the
[performance analysis](RCLONE_PERFORMANCE_ANALYSIS.md), on top of the completed
[shared-view change](CONFIG_OVERVIEW_VALIDATION.md). Recommendation 3 and
configuration/credential/controller lifetimes are unchanged.

## Implementation

`ConfigController.running()` owns one `httpx.Client`, created before the readiness
request and closed before native process/auth-file cleanup on every exit. The
single-use controller drops its client, URL and authentication state even when
cleanup fails. Calls before/after its active lifetime and nested/repeated starts
are rejected. A later controller creates a fresh client and random authentication.

The pool permits one connection and one keepalive connection. Requests retain
the exact discovered loopback endpoint and per-controller Basic authentication,
`trust_env=False`, normal TLS verification defaults, disabled redirects, existing
connect/read deadlines, streamed response bounds, cancellation and safe error
classification. There is no automatic mutation retry or unauthenticated fallback.
Response cookies are cleared before and after requests, including errors: only
the transport is reused, not server-provided session state.

HTTP clients never cross original/candidate configuration contexts or dialog
waits. Controllers still close after the same synchronous setup steps, except for
the existing owned OAuth job lifetime. Source/default discovery, held executable
validation, credentials, file observations, candidate readback and durable
publication/recovery are unchanged. No configuration definitions, provider tokens
or unlock passwords are cached by this change.

## Regression coverage

`tests/test_config_rc_client.py` adds thirteen fast cases and two real-rclone
cases. They cover readiness plus repeated requests on the same client; fresh
clients/authentication for subsequent controllers; rejection outside the owned
lifetime; nested/repeated entry; constructor/readiness/stream/cancellation/caller/
client-close/auth-cleanup failures; response closure before transport closure;
transport closure before native cleanup; and dropping state before failed cleanup.
They also preserve error classification, refuse redirects/retries, prevent cookie
replay, and assert the existing timeout/trust and new pool bounds.

The real cases exercise repeated dumps through one production client in both
protection modes, cleanup of the real owned process/auth file, and plaintext
operation without keyring. Existing malformed-response, cancellation and
backend/OAuth rejection tests now inject an explicitly owned mock client rather
than expecting construction inside every request. Their assertions remain in
place. The first quick run exposed six older fixtures that bypassed controller
initialization; they were updated to use the real initializer and an injected
test transport. No production fallback for an absent client was added.

Final development gate (exit 0):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_rc_client.py tests/test_rc_failures.py tests/test_config_rc_validation.py tests/test_config_overview.py tests/test_remotes.py tests/test_remote_drafts.py tests/test_remote_setup_cancel.py tests/test_phase5_oauth.py tests/test_phase5_remotes.py::test_crypt_over_real_writable_webdav tests/test_remote_native.py
```

Ruff lint/format (242 Python files), strict Pyright (zero errors/warnings), rclone
compatibility policy and validation/compilation of all 422 German messages passed.
The fast layer passed **619 tests in 5.71s**; the explicit selection passed
**98 cases in 756.62s**. Counts overlap and must not be added as distinct cases.
Bandit reported zero medium/high findings and the nine existing low findings.
Evidence: `target/http-client-quick-focused.log`.

The selection includes all six real CRUD, shared-view and draft source/protection
cases, external edits, missing credentials, actual OAuth completion/reauthorization
and cancellation/expiry/denial, real writable-WebDAV Crypt content round trips in
both protection modes, and the English/German native remote workflows in both
modes. These use real controllers/adapters against disposable local peers; they
do not establish live-provider or manual screen-reader acceptance.

The initial quick run stopped on the six pre-existing mock-client fixtures noted
above (613 passed, six failed); no integration selection ran in that attempt.
After correcting those fixtures, the complete final command above passed.

## Paired performance measurement

The same retained shared-view harness was adapted only to remove its former
test-only client-pooling substitution, add a before/after output selector, and
measure twenty ordinary production `core/version` calls per batch. No production
behavior is replaced in either run. All six source/protection combinations use
disposable local configurations and uniquely named test credentials, which are
deleted afterward. Plaintext guards reject keyring access. Assertions preserve
read-only/original bytes, explicit draft Save, expected stored values and cleared
journals.

```powershell
uv run --locked python target/prepare_http_client_measurement.py
uv run --locked python target/http_client_probe_20261016.py before > target/http-client-before-2026-10-16.log
uv run --locked python target/http_client_probe_20261016.py after > target/http-client-after-2026-10-16.log
uv run --locked python target/summarize_http_client_measurement.py
```

The preparation/before commands preceded the production edit; the after command
used the final production implementation. Both measurement runs exited 0 using
locked CPython 3.15.0, HTTPX 0.28.1 and real external rclone 1.75.2. Each produced
102 profiled stages without coverage. No other integration suite or package run
overlapped these measurements. The scripts, test directories and JSON/log outputs
are ignored local investigation artifacts, not maintained application commands.
The initial sandbox launch failed in uv's interpreter cache before the harness
started; both successful runs used the same unsandboxed execution context.

The summary asserts identical ordered source/mode/stage keys, RC route counts and
controller counts for every observation. Separating actual workflow steps from
the HTTP-only batches gives:

| Measured workflow steps | Before | After |
|---|---:|---:|
| Total measured time, excluding HTTP-only batches | 94.772s | 91.128s |
| Client constructions | 320 | 160 |
| RC requests | 320 | 320 |
| RC controllers | 160 | 160 |

The workflow sum improved by approximately **3.8%**, with half as many clients
and no removed rclone/configuration checks. This sums the same measured steps,
including repeated read observations; it is not the complete script's wall time.
Small local fixtures and one run per version do not establish a statistical or
live-provider latency guarantee. Some individual stages were slightly slower;
not every operation is measurably improved by this small transport saving.

Illustrative stage times, in seconds. Read/editor values are medians of three
observations per case; create/edit Next values are single observations:

| Source / protection | List before/after | Editor before/after | Create Next before/after | Edit Next before/after |
|---|---:|---:|---:|---:|
| Default / plaintext | 0.651 / 0.605 | 0.641 / 0.611 | 2.132 / 2.038 | 2.156 / 2.091 |
| Default / encrypted | 0.948 / 0.938 | 0.984 / 0.893 | 3.765 / 3.664 | 3.797 / 3.581 |
| Explicit / plaintext | 0.403 / 0.378 | 0.402 / 0.377 | 1.704 / 1.651 | 1.723 / 1.642 |
| Explicit / encrypted | 0.696 / 0.693 | 0.718 / 0.701 | 3.403 / 3.143 | 3.329 / 3.211 |
| Private / plaintext | 0.399 / 0.366 | 0.405 / 0.375 | 1.701 / 1.695 | 1.795 / 1.579 |
| Private / encrypted | 0.695 / 0.693 | 0.739 / 0.691 | 3.366 / 3.165 | 3.322 / 3.267 |

The separate twenty-request batches against an already-ready real controller
had medians **0.351s to 0.020s** (plaintext) and **0.352s to 0.019s** (encrypted),
three batches per mode. The production client is created during readiness, outside
this batch; full workflow measurements above include its construction. This
approximately 94-95% microbenchmark reduction is not a creation/editing speedup.

Evidence: `target/http-client-before-2026-10-16.json`,
`target/http-client-after-2026-10-16.json`, corresponding logs, and
`target/http-client-performance-comparison.json`. Files contain counters/timings,
not configuration dumps, token values or credentials. User think time and wx
widget/timer latency are excluded.

## Acceptance boundary

Final standalone and diff checks (all exit 0):

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/http-client-2026-10-16
uv run --locked python scripts/package.py --check-only dist/http-client-2026-10-16/btClone
git diff --check
```

The new **1,982-file** PyInstaller Onedir includes its complete `_internal` tree,
the Python 3.15/wxPython 4.3.2 runtime and catalogs, with no bundled rclone or
WinFsp. Automatic smoke verification passed two language starts, three catalog
recovery starts, both configuration protection modes, helper rejection/delivery,
remote metadata and identity restart probes against external rclone 1.75.2.
The final structural/manifest check passed; the successful build has no incomplete
marker. Evidence: `target/http-client-package.log`,
`dist/http-client-2026-10-16/package-evidence.json`, and its referenced
`target/phase3-package-09d9801b-7778-4b4f-8a6c-0490c34ad9e1/package-config-evidence.json`.
This is development-machine standalone integration, not clean-machine acceptance.

No widgets, labels, focus rules or translated messages changed; existing
English/German catalog and relevant native checks remain applicable. No dependency
version, configuration/credential storage or phase scope changed. Phase 5 remains
**Implementation complete — acceptance pending**. Full coverage/dependency audit,
fresh manual physical-keyboard/NVDA/JAWS/high-contrast/scaling, live-provider and
clean-machine acceptance are separate and were not rerun. The previously reported
runtime full-suite focus failure is not resolved by this change.
