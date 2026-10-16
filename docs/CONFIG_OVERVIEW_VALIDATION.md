# Shared configuration and remote-list verification

Date: 2026-10-16. Scope: implement recommendation 1 from the
[performance investigation](RCLONE_PERFORMANCE_ANALYSIS.md). HTTP client ownership
and draft-preparation reads (recommendations 2 and 3) are unchanged.

## Implementation and boundaries

Ready active `ConfigView` results now include immutable, revision-bound
`remote_rows`. `ConfigBindingService.with_remote_rows()` reconciles their UUIDs
from the same public name/backend metadata returned by the fresh rclone read.
It runs after binding adoption on the worker, retains `verified_active()` checks
for pending recovery, default-source discovery, approved location context, exact
file observation and executable validation, and checks the file again after UUID
reconciliation. Neither definitions nor passwords are stored in the view.

Reload, acceptance, committed configuration changes and reconciliation return
these combined results. Inspection/non-ready results carry `None`; a verified
empty configuration carries `()`. The remote UI enables actions only for a ready
view with verified rows and never submits a second list read during rendering.
Export results do not claim to represent the active source's remote identities.

Remote publication returns its committed view in `RemoteResult`. Completion
renders both views from that result once, then restores the selected/new row
using its stable UUID. There is no extra reload after an ordinary successful
remote Save. Default-source commit retains its existing rediscovery/reload; that
result also supplies both views directly. Explicit refresh, startup, source
switching and failed/cancelled setup still use their normal fresh validation.

No long-lived controller or configuration/credential cache was added. A delivered
view records one checked revision; it does not authorize later operations. Edit,
Next, explicit Save and all transaction/credential/readback checks remain fresh.
Independent writers retain the previously documented coordination limits.

## Regression verification

The new `tests/test_config_overview.py` exercises all three sources and both
protection modes against real rclone. It counts exactly one readiness request and
one dump for reload, checks same-read UUID/revision rows and source preservation,
and verifies deferred preparation and explicit Save. A separate real controller
changes the file; old selections must fail both before and after explicit reload.
Encrypted cases delete their disposable credential and require a locked result;
plaintext cases prohibit keyring and reject changed location context.

Additional injected races change the file after readback or UUID reconciliation;
neither may deliver a ready row set. Identity-store failure, mismatched bindings,
cancellation and non-ready states also refuse usable rows. Existing native
English/German workflows in both protection modes prohibit the former implicit
list call, count one RC read per reload and no post-create/edit reload, and check
worker threads, empty-list creation, selected UUID, revision, context actions and
focus restoration.

Executed final development gate (exit 0):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_overview.py tests/test_configurations.py tests/test_config_boundaries.py tests/test_config_discovery.py tests/test_config_credentials.py tests/test_config_recovery.py tests/test_remote_native.py tests/test_config_native.py tests/test_remote_setup_native.py tests/test_phase5_native.py tests/test_remotes.py tests/test_remote_drafts.py
```

Ruff lint/format (240 Python files), strict Pyright, compatibility policy and all
422 German messages validated/compiled successfully. The fast layer passed
**606 tests in 6.24s**; the explicit selection passed **129 cases in 883.20s**.
Counts overlap and must not be added as distinct cases. Bandit reported zero
medium/high findings and nine low findings. Full coverage and dependency audit
were not rerun. Evidence: `target/overview-quick-focused.log`.

The first development selection exposed two errors in the new test harness: an
external `config/create` fixture omitted its required empty `parameters` object,
and a thread assertion incorrectly included deliberate direct service calls made
by the test itself. Both were corrected; the final native test verifies worker
threads for every actual UI menu operation and the initial reload. The complete
selection above passed after the final source/test changes.

## Before/after measurement

The retained pre-change harness and the adapted combined-result harness use the
same locked Python 3.15.0 / wxPython 4.3.2 / HTTPX 0.28.1 environment and real
external rclone 1.75.2. Both runs cover all six source/protection cases with the
same disposable local definitions, byte-preservation assertions and explicit
draft Save. Runs were sequential, outside the other tests/build, with cProfile
enabled and no coverage. Both produced 108 measurements and exited 0.

```powershell
uv run --locked python target/performance_probe_20261016.py > target/performance-stages-2026-10-16.log
uv run --locked python target/prepare_overview_measurement.py
uv run --locked python target/overview_probe_20261016.py > target/overview-stages-2026-10-16.log
uv run --locked python target/summarize_overview_measurement.py
```

The first command was executed before implementation during the investigation;
the other commands were executed afterward. These scripts and their JSON/log
outputs are retained ignored local evidence, not maintained application commands.
The adaptation replaces only the old reload-then-list consumption with the
returned rows and the old post-Save reload with consumption of the committed
view. The HTTP-only experiment remains isolated harness code; production HTTP
client ownership was not changed. The test/native code above independently
proves that the real UI follows the new consumption path.

| Source / protection | Reload before | Reload after | Edit Save + final delivery before | Edit Save + final delivery after |
|---|---:|---:|---:|---:|
| Default / plaintext | 1.489s | 1.101s | 2.680s | 1.529s |
| Default / encrypted | 2.081s | 1.379s | 4.296s | 2.430s |
| Explicit / plaintext | 0.763s | 0.475s | 1.524s | 0.714s |
| Explicit / encrypted | 1.508s | 0.785s | 2.839s | 1.379s |
| Private / plaintext | 1.307s | 0.996s | 1.517s | 0.728s |
| Private / encrypted | 1.467s | 0.790s | 2.856s | 1.401s |

Each row is one observation per version. Reload is **24-48% faster** across these
cases; edit Save plus its final worker-result delivery is **43-53% faster**.
The Save comparison sums the two consecutive Save/post-Save stages; it excludes
Next/draft preparation, user think time and wx widget-rendering/timer time.
Afterward the post-Save stage only consumes the returned public rows and takes
under 0.1ms, with no RC calls. The individual Save call can perform more source
validation than before; the stated gain is for Save including its former reload.
Single measurements with small local configurations are not a statistical or
live-provider latency guarantee. The private plaintext reload had extra latency
in both runs; all raw observations remain available.

Every ordinary reload dropped from two controllers/two dumps to one of each.
Save plus final delivery dropped from four controllers to two for explicit/private
sources and from five to three for default sources. Original-file and candidate
readbacks remain separate. Raw data: `target/performance-stages-2026-10-16.json`,
`target/overview-stages-2026-10-16.json` and
`target/overview-performance-comparison.json`.

## Standalone verification

All commands passed (exit 0), with packaging against a fresh destination:

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/config-overview-2026-10-16
uv run --locked python scripts/package.py --check-only dist/config-overview-2026-10-16/btClone
git diff --check
```

The locked Python 3.15.0 / PyInstaller 6.22.3 Onedir contains **1,982 files**,
including its complete `_internal` tree and the Python 3.15/wx ABI resources.
Structural checks reject bundled rclone/WinFsp payloads. Real external rclone
1.75.2 passed two language starts, three damaged-catalog recovery starts, four
plaintext and four encrypted configuration starts, password-helper rejection and
cross-identity delivery, four metadata probes and four remote-identity restarts.
The final structural check also passed with 1,982 files.

Evidence: `target/overview-package.log`,
`dist/config-overview-2026-10-16/package-evidence.json` and its referenced
`target/phase3-package-23b89ca2-2346-4715-a5bd-34350037a1a7/package-config-evidence.json`.
This is development-machine standalone evidence, not clean-machine or manual
screen-reader acceptance.

## Acceptance boundary

The change introduces no widgets or application messages. Native labels, keyboard
actions, focus rules, English/German catalogs, secret redaction and password
editing are retained. Automated native tests do not establish fresh physical
keyboard, NVDA/JAWS, scaling/high contrast or clean-machine acceptance.
Live-provider acceptance, the full coverage gate and dependency audit were not
rerun for this bounded change.

Phase scope is unchanged. Phase 5 remains **Implementation complete — acceptance
pending**. This focused optimization does not resolve the separate full-suite
focus finding from the Python 3.15 runtime update.
