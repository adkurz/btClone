# Phase 10 validation

## Current decision — Phase 10 accepted, 2026-11-04

The user accepted Phase 10 on 2026-11-04. The implementation phase is complete;
current work is general bug fixes and preparation for the first beta test.
Earlier pending-phase statements in this report are superseded by this decision.
The dated automated/package results below retain their original source versions,
artifact hashes and unrun scenarios. No new test or individual manual result is
claimed by this acceptance record, and no release is published.

Dependency installation, update, repair, rollback and elevation were removed from
product scope on 2026-10-27. Installer/maintenance results below are historical;
current workflows are detection, rechecking and explicit existing-rclone
selection. The build acceptance procedure below reflects this current scope.

## Historical candidate evidence — 2026-10-27

2026-10-27. Target: **1.0.0rc1**, a portable candidate, **not an accepted/published
1.0 release**. The user confirmed preceding acceptance and authorized Phase 10.
No commit/push/tag/release is created. [Design](adr/0010-scheduling-maintenance.md),
[usage and rollback](SCHEDULING.md).

The subsequent 2026-10-27 automatic-execution clarification supersedes the
additions-only scheduling behavior in the historical evidence below. Current
focused checks are recorded in [Testing](archive/TESTING_THROUGH_2026-11-04.md#unattended-schedule-execution).
The full quality gate and packaged artifacts recorded here predate that change;
they do not certify the revised scheduling behavior. The release procedure below
has been updated to the new explicit unattended COPY/MOVE/SYNC consent.

## Automated evidence

### Final unchanged quality gate — passed

`uv run --locked python scripts/check.py` completed successfully (exit 0),
recorded in `target/phase10-final-quality.log`:

- **3,412 passed, nine skipped, zero failures in 11,745.26 seconds (3:15:45).**
  Nine native file-symlink success paths remain unavailable in the current
  Windows permission context (one configuration case and eight storage-leaf
  cases); this does not establish privileged-symlink acceptance.
- **12,326/12,876 statements, 95.73% overall coverage**; every required non-UI
  module meets 95%. The unchanged coverage checker passed. The earlier preview
  catalog/report deficits are closed without lowering thresholds or exclusions.
- Ruff lint/format passed (482 files); strict Pyright reported zero errors and
  warnings. The compatibility policy passed with two recorded versions and 16
  verified capability groups.
- Babel validated and compiled **838 German messages**.
- Bandit passed with zero medium/high findings (15 low), zero skipped files and
  no `nosec` lines. `pip-audit --skip-editable` found no known vulnerabilities;
  only the editable application distribution was excluded from the external audit.

Source, tests and catalogs remained unchanged during this run. The failed
attempts below retain their original results; this fresh run closes their open
automated test/coverage gates. Package and physical acceptance remain separate.
Subsequent edits are release documentation and clarification of the
`--ignore-existing` comment; executable behavior remains unchanged.

### Final portable candidate — passed

`uv run --locked python scripts/package.py --smoke --output-dir
"dist/phase10-1.0.0rc1-final"` completed successfully, followed by the independent
`uv run --locked python scripts/package.py --check-only
"dist/phase10-1.0.0rc1-final/btClone"` (both exit 0).

- **1,991-file onedir**; no `build.incomplete` marker remains. Two EN/DE starts
  and three missing/damaged-catalog recovery starts passed.
- Configuration probes passed four plaintext/four encrypted starts, helper
  rejection/cross-identity protection, four remote metadata probes and four
  remote-identity restarts.
- Both-mode desktop login-launch/mount, hidden restoration, second instance,
  exact payload and safe Exit probes passed. These controlled login launches
  are not a physical Windows logoff/logon acceptance result.
- Four native reviewed transfers passed exact readback and durable history:
  plaintext EN copy/DE sync and encrypted EN move/DE sync.
- All **six source/protection scheduling pairs** passed real exact readback,
  restart without replay and native schedule/history inspection (plaintext EN,
  encrypted DE). The ordinary executable ran without a scheduler verification
  switch. `Europe/Berlin` also checks the packaged IANA time-zone resources.
- The manifest records CPython **3.15.2**, wxPython **4.3.2**, PyInstaller
  **6.22.3**, tzdata **2026.5**, version **1.0.0rc1**, Phase **10**, release
  acceptance **pending**, and no bundled rclone/WinFsp. SBOM, notices,
  compatibility policy, compiled catalog and upgrade guidance are included.

Final artifacts:

- `dist/phase10-1.0.0rc1-final/btClone/`
- `dist/phase10-1.0.0rc1-final/btClone-1.0.0rc1-windows-x64.zip`
  (**52,147,921 bytes**), with its `.sha256` sidecar.
- ZIP SHA-256:
  `26b452776c0ba19e60dd9283e8aa22c92176adafc9a2e8d9a95d39fe6e3e43f1`
- `dist/phase10-1.0.0rc1-final/package-evidence.json` links the detailed
  configuration, desktop, transfer and schedule evidence. Build/check logs are
  `target/phase10-package-final.log` and
  `target/phase10-package-final-check.log`.

`uv lock --check` passed (104 resolved package records), and
`uv build --no-sources --out-dir dist/phase10-source-final` successfully built
the final `btclone-1.0.0rc1.tar.gz` and `btclone-1.0.0rc1-py3-none-any.whl`.
Logs: `target/phase10-lock-final.log` and `target/phase10-source-final.log`.
The final `git diff --check` passed; changes remain uncommitted for user review.

At that checkpoint the implementation status was **Implementation complete —
acceptance pending**. The user subsequently accepted Phase 10 on 2026-11-04.
These historical automated results do not publish or certify a new 1.0 release.

### Complete-suite attempt before the final UI corrections

`uv run --locked python scripts/check.py` wrote
`target/phase10-release-gate.log`: **3,371 passed, nine failed, nine skipped in
3:08:36**. It exited 1 at pytest; this is not a successful full gate. Four old
mount-menu expectations omitted the new VFS action, four native failure-dialog
test owners omitted the notification settings dependency, and one encrypted
German schedule-dialog workflow timed out. No deadline or assertion was relaxed.

The separate `uv run --locked python scripts/check_coverage.py` passed on that
fresh full report: **12,240/12,820 statements (95.48%)**, every required non-UI
module at least 95%. This closes the earlier preview catalog/report coverage
gaps without exclusions or threshold changes; it does not erase pytest failures.
Independent current Bandit passed with zero medium/high findings (15 low), and
`pip-audit --skip-editable` reports no known vulnerabilities.

The first correction selection passed **138 tests in 61.89 seconds**, including
18 new EN/DE VFS menu write-state guards. A deterministic regression reproduced
automatic recovery entering before native dialog construction; the editor now
owns that construction window and releases it on every exit. The broader quick
follow-up passed **2,146 fast tests**, then **165 selected tests passed and the
encrypted German dialog reported a timeout again**. Captured state proved that
Save had already returned `ID_OK`, with no errors; a new background read made
the global idle bit false as the native loop exited. The test now waits for its
own completed save, worker result and rendered terminal state. Persisted readback,
exact bytes, labels and focus assertions remain, with unchanged 8/20/45-second
bounds. Three subsequent complete **166-case native selections passed** in
81.26/81.24/80.82 seconds. All 24 focused maintenance/notification/workflow unit
cases passed. The fresh successful full gate above follows this correction.
The same 166-case native selection also passed with separate coverage in 83.91
seconds (`target/phase10-ui-verified.log`); the focused 24-case unit selection
passed in 0.65 seconds (`target/phase10-ui-unit-final.log`). The current final
unchanged gate above writes `target/phase10-final-quality.log`; the current
catalog has 838 validated German messages.

### Selected upstream semantics

The selected 1.75.2 sources and a bounded real local copy confirm that
`--ignore-existing` is not atomic create-if-absent. In a private 2 MiB throttled
copy, the probe observed the partial upload, created an independent destination
file, and observed that file replaced at successful completion. Evidence:
`target/phase10-ignore-existing-race.json`; the temporary directory was removed.
The first scratch-directory setup was refused by the existing ownership check;
the actual observation used a new private owned child directory. No production
configuration, credential or cloud data was used.

The editor therefore exposes the immutable profile and exclusive-destination
condition before the opt-in, and no longer promises universal overwrite
prevention. Known previewed overwrites/MOVE/SYNC remain blocked from unattended
execution. [Versioned implementation and policy](adr/0010-scheduling-maintenance.md).

### Earlier development checks

Isolated/development checks do not replace the unchanged full gate.

- Initial selected regressions: 153 passed.
- Initial real scheduler matrix: 10 passed, one expectation failed because the
  test reused an already consumed injected deadline when re-enabling. It now
  re-enables at the later time; no production safety check was weakened.
- Real maintenance/VFS/source correction: 9 passed in 283.18 seconds. Both-mode
  reviewed 1.75.1 to 1.75.2 install/probe/selection/rollback/tamper rejection and
  all six source/protection VFS pending-write/queue/forget/exact-payload cases.
- Initial quick gate: 2,092 passed and five stale test-double/argument assertions
  failed after adding scheduling. The doubles/assertions were updated. This
  original command is not green evidence.
- Focused trigger/history/notification/transfer follow-up: 118 passed.
- Babel validated/compiled 833 messages before the later Schedule-column string.
- The next quick gate passed 2,099 tests (1,249 integration/native deselections),
  Ruff lint/format, strict Pyright, compatibility policy, 834-message Babel
  validation/compilation and Bandit (zero medium/high findings; 15 low).
- Further native/real protection conversion checks: 7 passed in 79.22 seconds.
  Native labels/focus were corrected before the successful rerun; the original
  two label-order failures remain separate historical development evidence.
- Initial 1,991-file onedir/ZIP passed two language starts, three damaged-catalog
  starts, config/helper/desktop/transfer probes and six source/protection scheduled
  copy/restart/native-history cases. This build predates the final recovery/logon
  refinements; a fresh final candidate is required below.
- Initial sdist/wheel build passed. The independent locked dependency audit reports
  no known vulnerabilities (editable application skipped).
- Final logon/recovery selection: 12 passed in 44.67 seconds, including measured
  real Windows boot/logon identity, same-LUID/different-boot deduplication faults,
  continued plaintext GUI startup without logon evidence and real EN/DE worker
  deactivation after the bound source disappears.
- The first full run was deliberately interrupted early to add the boot identity
  guard; it establishes no full-suite result. Its exact two isolated test-vault
  references were cleaned from its retained disposable repository. The replacement
  unchanged gate writes `target/phase10-full-final.log`.
- Further maintenance/journal hardening: 29 selected unit/real cases passed;
  profile lifecycle follow-up: 77 fast and eight real/native cases passed.
- A subsequent full attempt exposed four stale menu/mnemonic cases (English and
  German). The exact Tools menu expectation now includes all three new actions;
  unique native shortcuts were corrected, including German stock buttons. A
  focused rerun then exposed a schedule action discarded during background I/O.
  It now uses the established foreground queue, with explicit regressions. The
  combined guard/menu/desktop/schedule selection passed 21 tests in 36.02
  seconds. The same foreground-queue guard now also covers maintenance review
  and rollback. Deactivation also preserves saved rules when edited fields or a
  missing predecessor would fail validation, and the Schedule column reloads
  after a successful save without losing focus. The final expanded selection
  passed **25 tests in 36.57 seconds**.
  No assertion, wait bound or quality threshold was weakened.
- Independent focused coverage/fault selection passed **146 tests in 4.18
  seconds**, using a separate coverage data file without altering full-run data.
  It is development evidence, not a replacement for whole-project coverage.
- Superseded full attempts were stopped for corrections and do not establish a
  successful full gate. Exact isolated test credential references were cleaned;
  unrelated vault entries and repositories were not touched. The current
  unchanged `uv run --locked python scripts/check.py` writes
  `target/phase10-release-gate.log`. Final results are recorded below when complete.
- Source distribution/wheel build passed with
  `uv build --no-sources --out-dir dist/phase10-source-final`; `uv lock --check`
  passed (104 resolved application/external records). These artifacts contain
  the schedule queue correction and compiled German catalog; the final rebuild
  must also include the subsequent maintenance UI queue guard.

## Remaining release acceptance

Phase 10 is accepted. Use this procedure when verifying the actual beta or
release artifact: physical packaged NVDA, JAWS where available, keyboard recovery,
German expansion, scaling/high contrast, actual Windows login and disposable
clean-machine portable/dependency detection checks. Installer execution, UAC and
driver-maintenance tests are outside product scope. The user's phase acceptance
does not supply unreported scenario details or certify a later build.

Use the final verified package, disposable files/configurations and isolated test
credential references. Record the ZIP hash, Windows/scaling/contrast settings,
language, source/protection pair, reader/version, expected and observed result.
These steps are a procedure, not a report that they have passed:

1. Repeat the existing first-run, dependency, configuration/recovery, mount,
   desktop and transfer acceptance scripts on this package. Cover all three
   source modes and both protection modes without touching production data.
   Verify direct-use configuration bytes and ownership remain intact; plaintext
   must not ask for or create unlock credentials. Retained encrypted generations
   must still support the corresponding recovery backups.
2. In English and German, use only the keyboard with NVDA (and JAWS where
   available) to open Schedule through the main menu, Shift+F10 and Menu key.
   Check persistent names/roles/states/values, exact profile and destination
   conditions, trigger changes, error text, next due UTC, selectable history,
   cancellation without writes and focus restoration. Check text expansion at
   the required Windows scaling and high-contrast settings.
3. Using disposable data, enable **Run transfers automatically without
   confirmation** and observe COPY overwrites, MOVE source removal and SYNC
   destination deletion without another prompt, also while a mount runs.
   Check the brief risk note, saved authorization, deletion limits and exact
   readback. Open a dialog during preview and verify execution waits, then
   continues without manual review. With the option off, require manual review.
   Change/remove the bound profile/source or remove its test credential: observe
   a paused schedule, never another source or a plaintext fallback. Disable a
   saved schedule while its source is unavailable; restart and verify the saved
   disable. Interrupt a separate disposable run and verify no automatic replay.
4. Exercise daily time and successful-transfer events, including a deleted
   predecessor. Start from a real fresh Windows login with startup enabled;
   restarting the same package in that logon must not replay login work. Test a
   later fresh login and reboot in the disposable environment. Verify hiding
   keeps supervision alive and Exit ends in-process scheduling.
5. Read real VFS queue/capability details with a test mount, including pending,
   failed and unavailable evidence. Unknown/pending writes must block metadata
   forgetting. After closed-writer consent and fresh clear evidence, forget only
   directory metadata; verify cached file contents and remote data remain.
6. Compare errors/default, completion-and-errors and quiet notifications. Keep
   every result reviewable in status/history without stolen focus or repeated
   speech. Quiet must suppress automated dialogs/balloons while explicit user
   validation and consent remain accessible.
7. In a clean disposable Windows environment and on an existing-dependency
   machine, check missing rclone/WinFsp states, discovery, multiple candidates,
   explicit selection, native file-picker cancellation and saved-choice
   revalidation after restart. After externally managed setup, use Check again
   and verify actual discovery. Missing WinFsp must block mounting only.
   Replaced/missing executables must not silently select another candidate.
   Verify old binaries, journals and staging remain unchanged and no installer,
   update, repair, rollback or elevation action is exposed.
8. Extract the upgrade into a new folder. Verify preserved bindings, profiles,
   notification migration backup, credential references and retained caches;
   encrypted and plaintext sources both remain usable. Explicitly refresh login
   registration for the new location. Keep the old folder and consistent backups
   until acceptance; do not overwrite independently newer config/cloud state.

Any security/data-loss or critical accessibility defect blocks release acceptance.
No commit, publishing or destructive cleanup is part of this procedure.

On the final candidate, apply the complete plan script and these added workflows:

1. Both languages: keyboard context menu > Schedule, all labels/values, cancel
   edited drafts, save/reopen, selectable history and focus during completion.
2. Interval/daily/login/event behavior, tray/quiet, missing source/credential and
   profile edits, explicit pause/re-enable, both protection conversions without
   a plaintext vault prompt.
3. Actual pending VFS upload, blocked forgetting, exact backend readback, then
   metadata forgetting. Verify queue names stay out of Activity and unknown/no-RC/
   cache-off observations remain honest.
4. Explicit existing-rclone selection, cancelled file browsing, failed
   validation, rediscovery after external setup and retained old binaries,
   journals, source bindings, profiles and credentials.
5. Side-by-side portable upgrade, explicit login re-registration and actual
   logoff/login. Fresh-user encrypted recovery and plaintext with unavailable vault.
6. Applicable build-specific release scenarios on disposable Windows with final
   artifact hashes and externally managed dependencies. Record exact accepted
   results before promotion to first 1.0. The generated candidate manifest's
   pending release status is separate from the accepted implementation phase.
