# Phase status — archive through 2026-11-04

This frozen record preserves the project notes and verification reports
available when the documentation was reorganized on 2026-11-04. Commands,
tool versions, counts, acceptance statements and artifact paths describe
their recorded scope; they are not current instructions or proof for a
later build. No historical result has been rerun or relabelled by archiving.

Use [current project status](../PHASE_STATUS.md) and
[current verification instructions](../TESTING.md) for ongoing work.

## Current status — Phase 10 accepted, 2026-11-04

The user accepted Phase 10 on 2026-11-04. The ten-phase implementation is complete;
current work is limited to general bug fixes and preparation for the first beta
test. No further feature phase is authorized by this status update.

This decision supersedes earlier statements below that Phase 10 acceptance is
pending. Dated entries retain the checks, failures, unrun scenarios and artifact
identities actually recorded at the time; no individual manual result is inferred.
Phase acceptance does not publish a release or certify later builds. Verify and
record the actual beta artifact using the documented checks and procedures.

This documentation update changes no application behavior, security policy,
accessibility or English/German runtime resources. See the current
[implementation plan](../IMPLEMENTATION_PLAN.md), [limitations](../KNOWN_LIMITATIONS.md)
and [Phase 10 evidence](../PHASE10_VALIDATION.md).

The documentation correction passed the quick gate (2,556 tests and
static/catalog/security checks), local Markdown file-reference checks and
`git diff --check`. No new package/manual acceptance is claimed; see
[verification](TESTING_THROUGH_2026-11-04.md#current-project-status--2026-11-04).

## Active configuration location — 2026-11-04

Show the adopted configuration filename in the main title and its full absolute
path in a keyboard-focusable read-only field in Configuration. Copy path copies
only that path; Open folder performs parent-folder checks and its Explorer request
on the established worker. Missing/locked/changed sources retain their confirmed
location; previews and cancelled/failed selection do not claim a new active
source. Errors remain selectable and localized. No configuration contents,
credential policy or persistence schema are changed. English/German messages,
catalog resources, documentation and regression tests are updated.

The first local quick gate passed 2,556 tests and 38 focused native/integration
cases, plus Ruff, strict mypy, policy, catalog validation/compilation and Bandit.
The final repeat passed 2,556 quick tests and 15 serial native cases with stronger
modal-focus, path-selection and source-conflict checks; static/catalog/security
checks passed again.
See [verification and scope](TESTING_THROUGH_2026-11-04.md#active-configuration-location--2026-11-04).
Full release/package, physical screen-reader and live Explorer/clipboard checks
remain separate. Phase 10 was subsequently accepted by the user on 2026-11-04.

## Behavior-focused text assertions — 2026-11-03

Eight test files remove remaining wording-only constraints: obsolete phrase bans,
fixed line/whitespace rules, duplicated recovery phrases, static native captions
and preview status paragraphs. Menu action IDs, availability, accelerator hints,
context-menu parity, nonempty native labels, state changes, cancellation,
identifier suppression and functional localized output remain checked.
Production code, security policy, accessibility and catalogs are unchanged.
The quick gate passed **2,551 tests** and **17 serial native cases**, plus Ruff,
strict mypy, policy, catalog validation/compilation and Bandit checks. Verification
is recorded in [Testing](TESTING_THROUGH_2026-11-04.md#behavior-focused-text-assertions--2026-11-03).
Phase 10 remains **Implementation complete — acceptance pending**; this focused
cleanup does not establish full release/package or manual screen-reader acceptance.

## Independent compiled plural expectations — 2026-11-03

Compiled plural tests now use fixed count/form expectations for all four fixture
locales instead of deriving expectations from the runtime rule under test. Every
form and relevant boundaries remain covered. The focused catalog/localization
selection passed **59 tests**; a deliberately wrong Arabic runtime rule passes
the old assertion and fails the corrected one. The quick gate passed **2,551
tests**, Ruff lint/format, strict mypy, policy, catalog validation/compilation
and Bandit. An initial sandbox hardlink failure in an unchanged fixture did not
recur in the complete local rerun outside the sandbox. See
[verification](TESTING_THROUGH_2026-11-04.md#independent-compiled-plural-expectations--2026-11-03).
Application code/catalogs, security and accessibility are unchanged. Phase 10
remains **Implementation complete — acceptance pending**; full release,
native/package and physical accessibility acceptance are not established here.

## Behavior-focused mount guidance tests — 2026-11-03

Mount guidance tests no longer enforce a minimum text length or copy an entire
recovery paragraph. They retain nonempty localized output, placeholder checks
and distinct conflict guidance for a live/stopped process in the same fault
state. Application wording, security and accessibility behavior are unchanged.
See [verification](TESTING_THROUGH_2026-11-04.md#behavior-focused-mount-guidance-tests--2026-11-03).
The quick gate passed **2,551 tests**, Ruff lint/format, strict mypy, policy,
catalog validation/compilation and Bandit. The initial sandbox attempt stopped
at an unchanged hardlink fixture; the complete local rerun passed. Full release,
native/package and physical accessibility checks were not rerun. Phase 10
remains **Implementation complete — acceptance pending**.

## Developer-owned wording — 2026-11-03

Remove the two catalog-wide English/German terminology tests. Record that pure
wording changes need tests only for concrete functional, security or accessibility
value; technical localization coverage remains intact. Application text and
behavior are unchanged. The quick gate passed **2,551 tests**, Ruff lint/format,
strict mypy, policy, catalog validation/compilation and Bandit. The initial
sandbox run hit Windows access denied in an unchanged hardlink fixture; the
complete local rerun passed. Full release, native/package and physical
accessibility checks were not rerun. See
[verification](TESTING_THROUGH_2026-11-04.md#developer-owned-wording--2026-11-03).
Phase 10 remains **Implementation complete — acceptance pending**.

## Focused type-checker regressions — 2026-11-03

Remove three redundant upstream mypy diagnostic cases; keep both project-specific
real checker tests and quality-gate failure propagation. Strict production type
checking, security, accessibility and localization are unchanged. See
[verification](TESTING_THROUGH_2026-11-04.md#focused-type-checker-regressions--2026-11-03).
The quick gate passed 2,553 tests and both remaining checker integration tests;
Ruff, strict mypy, policy, catalog and Bandit checks passed. Full release,
native/package and physical accessibility acceptance were not rerun.
Phase 10 remains **Implementation complete — acceptance pending**.

## Representative native UI matrices — 2026-11-03

Six source-independent UI workflows retain their assertions with representative
plaintext/encrypted configurations (42 cases reduced to 14). Native collection
is 513 cases; baseline native mount/transfer and configuration-specific safety
tests retain all six source/protection pairs. Production behavior, accessibility
assertions, runtime translations and security policy are unchanged. See
[scope and verification](TESTING_THROUGH_2026-11-04.md#representative-native-ui-matrices--2026-11-03).
Verification passed 2,553 quick tests, 12 real non-native integration cases and
a separate complete serial selection of 27 cases (26 native plus the matrix
policy check). Ruff, strict mypy, policy, catalog and Bandit checks passed.
The first combined selection encountered a focus failure that did not recur in
the unchanged serial rerun; its trigger remains unknown. No uninterrupted pass
of that first command or full release gate is claimed. Phase 10 remains
**Implementation complete — acceptance pending**; packaging and physical
screen-reader acceptance remain separate.

## Automatic catalog test discovery — 2026-11-03

All PO catalogs automatically join validation/update/compilation and the
non-native localized text/formatting matrices alongside English source checks.
Plural validation follows each locale's rule. Disposable Japanese, Polish,
Canadian French and Arabic catalogs cover discovery, compilation and negative
paths. Existing native/package workflows remain English-only, with targeted
German terminology, runtime fallback and preference checks retained. See
[verification](TESTING_THROUGH_2026-11-04.md#automatic-catalog-test-discovery--2026-11-03).
The quick gate passed **2,553 tests**, Ruff lint/format, strict mypy, policy,
catalog validation/compilation and Bandit checks. The disposable multi-locale
regression file passed all **42 cases** in a focused run.
Runtime behavior, shipped translations, security and accessibility are unchanged.
Phase 10 remains **Implementation complete — acceptance pending**; this focused
test change does not establish release, package or physical screen-reader
acceptance.

## English-only native test scope — 2026-11-03

Native UI and packaged workflow tests now run in English only. German catalog,
translation/fallback and locale-formatting checks remain. All source/protection
pairs and language-independent behavioral cases remain covered in English.
The native collection contains 541 cases, down from 889. Earlier EN/DE results
below remain historical evidence. See
[verification](TESTING_THROUGH_2026-11-04.md#english-only-native-tests--2026-11-03).
The quick gate passed 2,513 tests and static, policy, catalog and Bandit checks.
Every current native case has passed across focused selections, but the combined
selections exposed four intermittent assertions/timeouts that passed separately.
Their triggers remain unresolved; no uninterrupted green native suite is claimed.
No production behavior, runtime translations or security policy changes.
Phase 10 remains **Implementation complete — acceptance pending**; full release,
fresh package and physical accessibility acceptance are not implied by this
test-scope change.

## Bisync profile context action — 2026-11-03

Initialize / resync Bisync appears only for Bisync profiles, immediately after
Review and start in their context menu. The quick gate passed **2,513 quick
tests** and **40 native EN/DE cases** across all four transfer kinds and five
availability states; static, policy, catalog and Bandit checks passed. Existing
keyboard/mouse parity, focus and availability checks remain covered. No runtime
translations or security policy changes. See [verification](TESTING_THROUGH_2026-11-04.md#bisync-profile-context-action--2026-11-03).
Full release coverage, dependency audit, packaging and physical NVDA/JAWS were
not rerun. Phase 10 remains **Implementation complete — acceptance pending**.

## Preferences native driver lifecycle correction — 2026-11-03

The subsequent appearance timeout was reproduced once during investigation.
Its exact wait was not retained by the old generic error. Deterministic EN/DE
regressions identify two driver defects: steps could run before the modal dialog
was visible, and timeouts left suspended keyboard-modifier scopes open until
generator collection. The driver now waits for modal visibility, closes its
generator on every exit and reports the wait location plus value-free native
state. Deadlines and exact keyboard assertions remain unchanged. This does not
establish which wait caused the original sporadic timeout; see
[verification](TESTING_THROUGH_2026-11-04.md#preferences-native-driver-lifecycle--2026-11-03).
The quick gate passed **2,513 quick tests** and **57 selected native tests**,
including all four new EN/DE lifecycle regressions. Ruff, strict mypy, policy,
catalog and Bandit checks passed. The original serial prefix plus appearance
and driver regressions passed **50 coverage-backed tests**.
No production behavior, security policy, accessibility or runtime translations
change. Full release coverage, dependency audit, packaging and physical NVDA/JAWS
acceptance remain separate; Phase 10 is still **Implementation complete — acceptance pending**.

## Appearance keyboard test synchronization — 2026-11-03

The retained failure report shows that the German appearance test inspected
focus before Tab had moved it from the notebook to the native RadioButton.
The test now waits for observable focus/selection transitions under its original
deadline, with immediate and deliberately delayed EN/DE key delivery coverage.
Exact keyboard, translated-label, persistence and cancel/reopen checks remain.
No production code, configuration/credential policy, native UI or translations
change. See [verification](TESTING_THROUGH_2026-11-04.md#appearance-keyboard-test-synchronization--2026-11-03).
Verification passed **2,513 quick tests**, **51 selected native tests** and
**46 coverage-backed tests** covering the original preceding serial order and
appearance cases. Static, policy, catalog and Bandit checks passed. Full release
coverage, dependency audit, packaging and physical NVDA/JAWS were not rerun.
Phase 10 remains **Implementation complete — acceptance pending**.

## Localized shortcut test correction — 2026-11-03

Corrected two stale draft assertions in the EN/DE native shortcut test: the
last preference is now appearance, while production save already handles the
shortcut correctly. The quick gate passed **2,513 quick tests** and **36 selected
native tests**, including registration, persistence, reopen and focus checks.
Static, policy, catalog and Bandit checks passed; no production/security/UI or
runtime translation changes. Documented the quiet interactive desktop requirement
for native tests. See [verification](TESTING_THROUGH_2026-11-04.md#localized-shortcut-test-correction--2026-11-03).
Full coverage, dependency audit, packaging and physical NVDA/JAWS acceptance were
not rerun. Phase 10 remains **Implementation complete — acceptance pending**.

## Strict mypy migration — 2026-11-03

The user-requested mypy migration supersedes the Node.js provisioning change
below. Both quick and full local gates now invoke mypy 2.4.1 in strict mode,
covering the same domain/application/infrastructure directories, targeting
Python 3.15 on Windows and retaining the local pywin32 stubs. Pyright and the
Node.js wheel are removed from the development dependency graph.

The migration corrects variable-name collisions, unnecessary casts, positional
method-decorator contracts, direct type imports, SQLite count annotations and
the existing explicit lazy Windows credential factory boundary. Retry delays
now explicitly honor their float return annotation. No safety checks or mypy
error classes are disabled. See [verification](TESTING_THROUGH_2026-11-04.md#mypy-migration--2026-11-03).

Verification passed **2,513 quick tests** and **25 selected real/native tests**,
including all six source/protection pairs, real Windows credentials, type-checker
negative cases and EN/DE plaintext startup without keyring. Ruff lint/format,
strict mypy (104 files), policy checks, catalog validation/compilation (869 German
messages), Bandit (no medium/high findings), lock consistency and dependency
audit passed. No runtime messages or native accessibility behavior changed.
Full release coverage, packaging, live-provider and physical NVDA/JAWS acceptance
were not rerun. Phase 10 remains **Implementation complete — acceptance pending**.

## Reproducible Pyright Node.js provisioning — 2026-11-03

The development dependency now uses `pyright[nodejs]`; `uv.lock` adds
`nodejs-wheel-binaries==24.19.0` without upgrading existing packages. Pyright
uses the installed wheel instead of nodeenv's runtime version discovery, which
failed to parse an alpha version suffix. `uv sync --locked` provisions the tool.

With global Node.js use disabled, Pyright confirmed the wheel strategy and zero
errors/warnings. The quick gate passed **2,511 tests**, Ruff lint/format, strict
Pyright, policy/catalog checks (869 German messages), and Bandit with no
medium/high findings. Lock consistency and the separate dependency audit passed.
See [verification](TESTING_THROUGH_2026-11-04.md#pyright-nodejs-provisioning--2026-11-03).
No production code, security policy, native accessibility or runtime translation
changes. Phase 10 remains **Implementation complete — acceptance pending**;
full coverage, native/manual acceptance and fresh packaging were not rerun.

## Local test acceleration — 2026-11-03

The local runner expands reviewed isolated integration/directory-mount coverage
from 111 to 367 parallel cases and uses six bounded workers, timing-based small
batches, early failure termination and batched history setup. Native desktop,
OAuth, login and automatic drive-letter cases remain serial. Fresh collection,
exact completion and combined current coverage requirements remain unchanged.
No production service, credential policy, native UI or gettext messages change.
Verification passed **2,511 quick cases** and **423 selected coverage cases**
(367 parallel real integrations and 56 serial cases, including 42 native EN/DE),
without failures or skips. The paired 18-case coverage comparison took
606.711 seconds serially and 177.396 seconds with six workers (70.76% less
time), with identical measured line records. Ruff lint/format, strict Pyright,
catalog validation/compilation (869 German messages), Bandit and lock checks
passed. Fresh collection retains all previously collected cases; no full-suite
runtime or release coverage acceptance is claimed.
Commands, measured comparisons and verification limits are recorded in
[Testing](TESTING_THROUGH_2026-11-04.md#slow-serial-test-acceleration--2026-11-03) and
[test performance](../TEST_PERFORMANCE.md). Phase 10 remains
**Implementation complete — acceptance pending**; this developer-tooling change
does not establish release, package or physical screen-reader acceptance.

## Native appearance — 2026-11-02

The user-requested darkmode follows btText's native wxPython implementation:
Preferences > Design offers System setting (default), Light and Dark; the saved
choice is applied with SetAppearance before any windows are created at the next
user-controlled start. The existing worker, OK/Cancel/Apply, focus restoration
and failure handling include this preference. Schema v6 upgrades retain a
protected original backup and every existing value. EN/DE labels and restart
instructions are translated and compiled; native controls and wx-owned system
colours remain in use. No configuration, credential, cloud or dependency changes.

Verification passed **2,488 quick tests** and all **77 selected native/real
cases**, including real pre-window wx appearance requests in EN/DE, plus Ruff
lint/format, strict Pyright, policy/catalog checks (869 German messages) and
Bandit with zero medium/high findings. `git diff --check` passed. Commands and
evidence are recorded in [Testing](TESTING_THROUGH_2026-11-04.md#native-appearance). Phase 10
remains **Implementation complete — acceptance pending**; physical NVDA/JAWS,
high-contrast/scaling and fresh packaged-build acceptance remain separate.

## Global Add remote focus restoration — 2026-11-02

The global Ctrl+N remote-type picker and subsequent setup assistant restore the
previously focused visible, enabled control instead of unconditionally focusing
the Remotes list on a hidden notebook page. Both dialogs use the main window as
their native owner. The selected page remains unchanged; unavailable or destroyed
focus targets are skipped. No service, configuration, credential or user-message
policy changes. English/German catalogs retain their existing translations,
with refreshed references and compiled resources.

Verification passed **2,478 quick tests** and all **127 selected native/real
cases**, including 40 new EN/DE focus regressions, plus Ruff lint/format, strict
Pyright, policy/catalog checks and Bandit with zero medium/high findings.

Focused verification and remaining manual checks are recorded in
[Testing](TESTING_THROUGH_2026-11-04.md#global-add-remote-focus-restoration). Phase 10 remains
**Implementation complete — acceptance pending**; physical NVDA/JAWS and fresh
packaged-build acceptance are not established by this focused correction.

## Concrete Bisync choice defaults — 2026-11-02

The profile's conflict winner, conflict loser and final listing check now show
concrete defaults queried afresh from the selected executable's Bisync flag
help. The bounded/cancellable worker probe uses the held executable identity and
needs no configuration or credentials. Unsupported/missing/ambiguous defaults
cannot produce guessed selections. Saved overrides and inherited omitted
arguments retain their behavior. Native controls and EN/DE labels remain in use;
catalogs are refreshed and compiled without new messages. Other empty inputs
and one-time resync retain their existing UI. Verification is recorded in
[Testing](TESTING_THROUGH_2026-11-04.md#bisync-choice-defaults).

Verification passed **2,478 quick tests**, all **51 selected real/native cases**,
Ruff lint/format, strict Pyright, policy/catalog checks (863 German messages) and
Bandit with zero medium/high findings. `git diff --check` passed.

Phase 10 and Bisync remain **Implementation complete — acceptance pending**;
this focused change does not establish fresh package or physical NVDA/JAWS,
scaling/high-contrast, live-provider or clean-machine release acceptance.

## Orchestration complexity — 2026-11-01

Code-review problem 5 is corrected by separating mount validation, owned launch,
readiness and live/exited recovery; scheduling event capture/identity;
per-preparation endpoint evidence; bounded transport/report parsing; and GUI
result classification/presentation. All 18 original production C901 diagnostics
above 15 are resolved, and the normal Ruff gate enforces that budget without
production suppressions. The existing resource-owner size exceptions remain;
no worker, schema, credential, dependency-lock or reachable UI policy changes.
English/German messages and translations are unchanged; source references are
refreshed and compiled. The current setup assistant and fixes for problems 1–4
remain in place. See [ADR 0012](../adr/0012-orchestration-complexity.md) and
[verification](TESTING_THROUGH_2026-11-04.md#orchestration-complexity).

Verification completed on 2026-11-02: the unchanged full gate passed **3,949
tests**, with nine native symlink cases skipped for Windows error 1314. Overall
coverage is **96.03%**, with every non-UI production module at least 95%.
The concluding final-tree quick gate passed **2,466 tests**. Both runs passed
Ruff lint/format, strict Pyright, policy/catalog checks and Bandit with zero
medium/high findings; the full dependency audit found no known vulnerabilities.

Phase 10 remains **Implementation complete — acceptance pending**; this focused
refactor does not establish fresh packaging, physical screen-reader,
scaling/high-contrast, live-provider or clean-machine release acceptance.

## Obsolete remote workflow cleanup — 2026-11-01

Code-review problem 4 is corrected: the unused standalone OAuth dialog,
superseded Phase 4 independence/setup helpers and unreachable remote-workflow
handler are removed with their exclusive tests and three active catalog entries.
The shared native setup assistant and RemoteGraph retain authorization and
dependency safety. Current assistant failure cases now cover EN/DE, with explicit
tests that publication waits for its outcome without accepting cancellation.
Developer dependency-verification utilities and read-only legacy installation
discovery remain in use under ADR 0002. No schema, credential, dependency or
reachable UI workflow changes are introduced.
Verification passed **2,444 quick tests**, all **59 selected real/native cases**,
Ruff lint/format, strict Pyright, policy checks, validation/compilation of **863
German messages** and Bandit with zero medium/high findings. The test-count
reduction retires five unit cases exclusive to the removed helpers; active
assistant coverage is expanded. See [Testing](TESTING_THROUGH_2026-11-04.md#obsolete-remote-workflow-cleanup).
Phase 10 remains **Implementation complete — acceptance pending**; this focused
cleanup does not establish full release, fresh package or physical screen-reader
acceptance.

## Visible Bisync preview files — 2026-11-01

The initially focused Summary now includes the same bounded report as the
Dry-run report tab, with identical truncation guidance. Recognized structured
dry-run operations retain full relative file/directory paths, including long
and quoted names, under the existing preview-path validation. Free-form
diagnostics remain redacted; unsafe path framing cannot authorize Start.
Report paths remain session-only. No new gettext messages or credential,
configuration, baseline or synchronization behavior changes are introduced.
Verification is recorded in [Testing](TESTING_THROUGH_2026-11-04.md#visible-bisync-preview-files).
The final quick gate passed **2,449 tests**, the six new real cases and all
static/catalog/security checks. An earlier selection passed **24 real/native
cases**, and two existing real backup cases passed separately. The initial
new integration test's incorrect cancellation-cleanup expectation was corrected
to preserve readable dismissed reports while verifying Start revocation and
explicit disposal; production behavior required no additional change.
Phase 10 and Bisync remain **Implementation complete — acceptance pending**;
fresh packaging and physical NVDA/JAWS acceptance remain separate.

## Bisync access-check guidance — 2026-11-01

The native profile editor now explains that existing matching visible test files
are required on both sides, including for initialization/resync. Failed-run
details add actionable English/German guidance, including for retained history,
while preserving the original redacted rclone messages and the enabled safety
check. No automatic marker creation, configuration edits or resync are added.

Verification passed **2,411 quick tests**, **six real rclone cases** covering all
source/protection pairs, and **nine native cases**, plus Ruff, strict Pyright,
policy checks, validation/compilation of **866 German messages** and Bandit with
zero medium/high findings. See [Testing](TESTING_THROUGH_2026-11-04.md#bisync-access-check-guidance).
Phase 10 and Bisync remain **Implementation complete — acceptance pending**;
fresh packaging and physical NVDA/JAWS acceptance remain unrun for this change.

## Explicit rclone rediscovery — 2026-11-01

Check again in Installations now reruns PATH/legacy-location discovery alongside
revalidation of the saved choice, even when that executable moved or disappeared.
New alternatives are validated and require explicit Use selected rclone; startup
still checks only the saved executable. Selector rechecks take precedence over
the underlying tab and preserve initiating keyboard focus. Native EN/DE guidance
explains the selection step. Configuration, credentials and live processes are
not redirected by discovery. See [Testing](TESTING_THROUGH_2026-11-04.md#explicit-rclone-rediscovery).
Verification passed **2,392 quick tests**, **55 selected tests**, Ruff, strict
Pyright, policy/catalog checks and Bandit with no medium/high findings. The
selection includes eight real-rclone relocation cases across EN/DE and four tabs.
Phase 10 remains **Implementation complete — acceptance pending**; this focused
fix does not establish fresh packaging or physical screen-reader acceptance.

## Order-independent workload guards — 2026-11-01

Code-review problem 3 is corrected: configuration safeguards combine fixed typed
mount/transfer owners instead of overwriting or chaining shared callbacks.
Either construction order retains activity, saved endpoint references, real
running-mount consent and retained-mount recovery checks. Mount starts use the
same transfer owner without separate main-entry-point wiring. Replacing an active
owner fails before database recovery/cleanup; check failures never imply absence.
Replaced idle instances cannot start work outside the current owner's observation.
The fair-supervision and foreground-queue corrections for problems 1–2 remain.
Verification passed **2,388 quick tests**, **34 selected real/native cases**,
Ruff, strict Pyright, policy checks, validation/compilation of **864 German
messages** and Bandit (zero medium/high findings). The new guard module's focused
coverage measured **25/25 statements (100%)**.
All **12 new real matrix cases** also passed a final repeat after the stale-owner
checks; this overlaps the selected cases above.
Verification is recorded in [Testing](TESTING_THROUGH_2026-11-04.md#order-independent-workload-guards).
No schema, dependency, credential or UI/gettext changes. Phase 10 remains
**Implementation complete — acceptance pending**; full release, fresh package and
physical accessibility acceptance remain separate.

## Foreground action queue — 2026-11-01

Code-review problem 2 is corrected: foreground actions waiting behind a
background check use a bounded eight-entry FIFO. A later request cannot replace
an accepted action. Completion/failure callbacks remain associated with their
own work; completion follow-ups and nested modal result delivery retain
ownership before the next queued action. Overflow invokes the rejected action's
failure cleanup and presents selectable English/German recovery guidance.
Closing releases queued callbacks without executing them. The single worker,
fair supervisor rotation from problem 1 and configuration/credential guards are
preserved. Verification passed **2,365 quick tests** and all **46 selected
real/native cases**, Ruff, strict Pyright, policy checks, validation/compilation
of **864 German messages** and Bandit (zero medium/high findings). See
[Testing](TESTING_THROUGH_2026-11-04.md#foreground-action-queue).

Phase 10 remains **Implementation complete — acceptance pending**; this focused
fix does not establish fresh package, full release or physical screen-reader
acceptance.

## Fair mount and transfer supervision — 2026-11-01

Code-review problem 1 is corrected: ready mount and transfer supervisors
alternate access to the existing serialized worker. A slow batch that is already
due again at completion cannot continually preempt the other supervisor.
Transfer completion/cancellation and idle schedule dispatch remain reachable;
failed polls also yield, while absent/not-due supervisors waste no worker slot.
Queued foreground operations and existing shutdown/modal guards remain intact.

Verification passed **2,354 quick tests**, **12 new real/native cases** and
**24 existing native cases**, Ruff, strict Pyright, policy/catalog checks
(863 German messages) and Bandit. Initial fixture-preparation timeouts and their
correction are recorded in [Testing](TESTING_THROUGH_2026-11-04.md#fair-mount-and-transfer-supervision).
No new gettext text,
credentials, configuration/schema changes or additional workers are introduced.
Phase 10 remains **Implementation complete — acceptance pending**; fresh package,
full release and physical screen-reader acceptance are separate.

## Free drive-letter selection — 2026-11-01

Manual mount targets now use a native list of free D:–Z: letters instead of text
entry. A bounded background query checks logical-drive and DOS-device mappings;
entering manual mode or pressing Refresh updates the snapshot. Still-free saved
selections are retained; occupied saved letters require a new explicit choice.
Folder path controls remain separate. Mount-time collision checks/reservations,
configuration identity, credential policy and persistence formats are unchanged.
New labels/status/errors are localized in English and German.

Verification passed **2,346 quick tests**, **103 selected cases**, a separate
**seven-case real/native rerun**, Ruff, strict Pyright, policy/catalog checks
(863 German messages) and Bandit. Initial test-synchronization failures and the
existing focus assertion's successful rerun are recorded in
[Testing](TESTING_THROUGH_2026-11-04.md#free-drive-letter-selection).
Phase 10 remains **Implementation complete — acceptance pending**; this focused
change does not establish full release, fresh package or physical screen-reader,
scaling/high-contrast acceptance for the new native control.

## Bisync check-only preview isolation — 2026-11-01

Audit problem 3 is corrected: `check_sync=only` previews use private disposable
copies, keeping rclone's error-induced listing renames off retained comparison
and recovery state. Review/Start remain bound to the original revision. Copying
is private, exclusive, cancellable and verified against pinned hashes; normal
recovery behavior remains unchanged. Copies are retired after exit or failed
preparation, and abandoned copies are cleaned at startup without recursive
deletion or link traversal.

Verification passed **2,342 quick tests** and **22 selected real/native cases**,
Ruff, strict Pyright, policy/catalog checks (855 German messages) and Bandit.
Focused coverage measured 56/57 statements in bisync_preview_files.py and
112/113 in bisync_runtime.py. See
[Testing](TESTING_THROUGH_2026-11-04.md#bisync-check-only-preview-isolation). No UI/gettext,
credential, schema or dependency changes. Phase 10 remains
**Implementation complete — acceptance pending**; full release, fresh package
and physical screen-reader acceptance are separate.

## Bisync recovery preview correction — 2026-11-01

Audit problem 2 is corrected: explicitly enabled Bisync recovery previews receive
private disposable `.lst-dry-old` copies of retained `.lst-old` backups, matching
the selected rclone's dry-run lookup. Actual recovery remains a separately
reviewed execution, never an automatic resync. Retained backups are fingerprinted
before copying and checked again before launch and Start. Chunked copying is
cancellable and holds each source against writes/replacement; missing/corrupt
backup pairs cannot grant a review. Existing lock handling remains unchanged.

Verification passed **2,331 quick tests** and **33 selected real/native cases**,
Ruff, strict Pyright, policy/catalog checks (855 German messages) and Bandit.
See [Testing](TESTING_THROUGH_2026-11-04.md#bisync-recovery-preview-correction).
No configuration migration, credential/backend changes or new gettext messages.
Phase 10 remains **Implementation complete — acceptance pending**; fresh package
and physical screen-reader/release acceptance are separate.

## Activation deadline correction — 2026-11-01

Audit problem 1 is corrected: second-instance activation uses a bounded
overlapped request/reply instead of CallNamedPipe's availability-only timeout.
The listener also handles pywin32's returned already-connected status, including
the deterministic early-client race that could strand the old listener.
Pending client I/O is cancelled in its issuing thread; at most one delayed
cancellation retains its native buffers, with further allocation blocked until
completion. Same-user/session ACLs and existing accessible EN/DE errors remain.

Verification passed 2,326 quick tests and all 37 selected pipe/desktop/real-start
tests, including native EN/DE. A separate 33-test focused coverage run measured
79/80 statements in activation_pipe.py and 100/101 in instance.py. See
[verification](TESTING_THROUGH_2026-11-04.md#activation-deadline-correction). No new gettext text,
configuration migration, credential policy or external dependency changes.
Phase 10 remains **Implementation complete — acceptance pending**; full-gate,
fresh package and physical screen-reader/release acceptance were not rerun.

## Bisync transfer-profile extension — 2026-11-01

User-authorized Bisync is implemented beyond the original ten-phase scope.
Profiles and ordinary schedules use real rclone defaults, with separate one-time
resync, native dry-run review, conflict/deletion/recovery overrides and optional
backups on both sides. Private comparison state survives restart/cancellation;
stale dry listings and changed reviewed baselines cannot silently authorize work.
Plaintext/keyring and encrypted scoped-helper policies remain intact.

The final quick gate passed 2,316 tests and static/catalog/security checks;
855 German messages validate/compile. The selected gate passed 74 real/native
cases; subsequent local-root identity verification passed 83 Bisync cases and
83 overlapping alias/configuration/namespace cases. Real source/protection,
the final five-test native EN/DE rerun and existing transfer/schedule verification is detailed in
[Testing](TESTING_THROUGH_2026-11-04.md#bisync). See [usage/safety](../BISYNC.md) and
[ADR 0011](../adr/0011-bisync.md). **Implementation complete — acceptance pending**:
fresh package, physical screen-reader/scaling/high-contrast, live-account and
clean-machine checks are unrun. Phase 10 release acceptance is unchanged.

## Local test performance — 2026-10-29

The local gate now supports bounded reviewed integration workers, serial fallback,
exact selection/completion evidence, fresh combined coverage and per-step timing.
Mocked mount unit harnesses avoid real dependency/vault setup; history tests batch
only filler and preserve real boundary/recovery assertions. No production UI,
configuration/credential policy or gettext messages change. See
[test performance](../TEST_PERFORMANCE.md) and [verification](TESTING_THROUGH_2026-11-04.md#test-runner-performance).
Verification passed 2,246 quick tests, all 110 reviewed real parallel cases under
coverage, 20 subsequent serial runner/native EN/DE cases, and an additional real
worker-crash regression. Static/catalog/security and dependency audit checks passed.
Phase 10 remains **Implementation complete — acceptance pending**; tooling
verification does not itself establish release, package or screen-reader acceptance.

## Transfer help for automatic schedules — 2026-10-28

Audit problem 5 is corrected: the reachable English/German transfer help now
describes automatic copy/move/sync authority and its destructive effects,
including execution alongside mounts. Manual confirmation, scheduled review,
background safety checks and pause/recovery requirements are distinguished.
The native selectable dialog and execution/credential policies are unchanged.
Verification: [Testing](TESTING_THROUGH_2026-11-04.md#transfer-help-for-automatic-schedules).
The quick gate passed **2,186 fast tests** and all **18 selected native EN/DE
cases**, including static/catalog/security checks. Direct native inspection of
the production help-menu route passed in both languages with selection/focus
checks. No execution, persistence or configuration migration is introduced.
Phase 10 remains **Implementation complete — acceptance pending**; this text
correction does not establish full release, package or screen-reader acceptance.

## Consumed schedule deadline recovery — 2026-10-28

Audit problem 4 is corrected: interval/daily plans skip an already-used UTC
deadline after a backwards clock correction and re-enablement, then persist the
next future occurrence without replaying a preview or transfer. The existing
claim transaction preserves history, rules and remote approval; busy/stale rows
and login/event deduplication retain their guards. The corrections for problems
1–3 are preserved; stale transfer-help text (problem 5) is outside this change.
Verification: [Testing](TESTING_THROUGH_2026-11-04.md#consumed-schedule-deadline-recovery).
The quick gate passed **2,186 fast tests** plus static/catalog/security checks;
all **12 new real source/protection cases** and **19 existing Windows-clock,
native EN/DE and atomic-completion cases** passed. No UI/gettext messages,
configuration/credential policy or schedule-schema changes are introduced.
Phase 10 remains **Implementation complete — acceptance pending**; this focused
correction does not establish full release, package or physical accessibility
acceptance.

## Manual review release — 2026-10-28

Audit problem 3 is corrected: discarded manual authority is revoked for the
matching run on the serialized worker, including native Cancel/Escape/close and
declined or failed start checks. Idle dispatch releases expired manual authority;
fresh reviews and deferred automatic previews retain their existing guards.
Readable catalogs/history and EN/DE controls remain intact. The atomic
completion correction for problem 2 is preserved; clock cursor handling and the
stale transfer-help text (problems 4–5) are outside this focused fix.
Verification: [Testing](TESTING_THROUGH_2026-11-04.md#manual-review-release).
The final quick gate passed **2,149 fast tests** plus static/catalog/security
checks; the new native cancellation matrix passed all six source/protection
cases, including focus restoration. The broader selection passed 50/51 cases;
one live-mount focus failure also occurs with the prior review workflow. The
isolated current-workflow rerun passed; root cause remains open, with evidence
and privacy-safe diagnostics recorded in Testing. All six atomic-completion
regressions for problem 2 passed.
Phase 10 remains **Implementation complete — acceptance pending**; this change
does not establish full release, package or physical accessibility acceptance.

## Atomic schedule completion — 2026-10-28

Audit problem 2 is corrected: terminal occurrence history and the required pause
commit together before releasing the active claim. Rollback preserves unfinished
intent for startup recovery; an unpersistable failure suspends dispatch while
retaining process ownership. Current remote approval, trigger rules and the
existing EN/DE messages remain intact, without a schema migration.
Verification: [Testing](TESTING_THROUGH_2026-11-04.md#atomic-schedule-completion).
The quick gate passed **2,132 fast tests** plus static/catalog/security checks;
all **92 selected real/native/guard cases** passed, including the six new
source/protection pairs and the existing remote-authority regression selection.
The manual-review and clock blockades and stale transfer-help text (audit
problems 3–5) remain outside this fix. Phase 10 remains **Implementation complete
— acceptance pending**; this focused correction does not establish full release,
package or physical accessibility acceptance.

## Scheduled remote authority — 2026-10-28

The focused correction binds automatic consent to the complete selected remote
dependency chains. Changed nested targets/grants/settings pause before automatic
writes. Only an approved file revision persists; session evidence permits verified
token renewals, unrelated edits and explicit protection conversions. Restart with
an unverified changed revision requires reapproval. Existing automatic schedules
need one explicit enable/Save; rules and history remain. EN/DE recovery is selectable.
Verification: [Testing](TESTING_THROUGH_2026-11-04.md#scheduled-remote-authority).
The final quick gate passed 2,108 fast tests and static/catalog/security checks.
All 82 selected real scheduling/native cases passed; the final focused Save/
renewal/EN-DE selection passed 13 cases after the additional Save guard.

This addresses audit problem 1 only. The separately reported terminal-result/pause
atomicity defect still blocks release acceptance; the manual-review and clock
blockades and stale transfer-help text are outside this focused correction.
No full release/package or physical accessibility acceptance is inferred.

## Conditional overview guidance — 2026-10-28

The overview setup hint now appears only for unselected/missing rclone or missing
WinFsp, updating after discovery and selection. Initial checks and a working
installation omit it; other dependency failures retain their specific status.
Verification: [Testing](TESTING_THROUGH_2026-11-04.md#conditional-overview-guidance).
Phase 10 remains **Implementation complete — acceptance pending**.

## Selectable overview information — 2026-10-28

Overview information now uses a labelled native read-only multiline field,
including dependency and configuration updates without moving focus. Detected
WinFsp is shown as Installed/Installiert without the mounting-not-tested notice;
actual mount readiness and dependency failures remain separately checked.
Verification: [Testing](TESTING_THROUGH_2026-11-04.md#selectable-overview-information).
Phase 10 remains **Implementation complete — acceptance pending**.

## Contextual schedule information — 2026-10-27

The native schedule editor now explains only the selected trigger and execution
mode, updating on selection and checkbox changes without moving focus. The text
remains labelled, read-only and selectable in English/German; scheduling authority,
persistence and execution behavior are unchanged. Verification is recorded in
[Testing](TESTING_THROUGH_2026-11-04.md#contextual-schedule-information).
Phase 10 remains **Implementation complete — acceptance pending**.

## Local Windows schedule time — 2026-10-27

Daily schedules now use Windows local time with native yearly/DST rules. The
zone field is removed; legacy schedules retain HH:MM and authority while their
next deadline is recalculated. Changed Windows settings rebase on idle dispatch
without replaying stale deadlines. Verification: [Testing](TESTING_THROUGH_2026-11-04.md#local-windows-schedule-time).
The final quick gate passed 2,077 fast tests and static/catalog/security checks;
all 23 selected Windows-clock, native EN/DE and real daily-transfer cases passed.
Package rebuilding and physical screen-reader acceptance were not rerun.
Phase 10 remains **Implementation complete — acceptance pending**.

## Neutral German schedule wording — 2026-10-27

The German schedule information and validation messages now use neutral wording
without direct address. Execution, security and native control behavior are
unchanged. Verification is recorded in
[Testing](TESTING_THROUGH_2026-11-04.md#neutral-german-schedule-wording).
Phase 10 remains **Implementation complete — acceptance pending**.

## Desktop and recovery help removal — 2026-10-27

Removed the separate Help entry, dialog and associated English/German resources
at the user's request. The remaining native Help commands are unchanged.
Focused verification is recorded in [Testing](TESTING_THROUGH_2026-11-04.md#desktop-and-recovery-help-removal).
Phase 10 remains **Implementation complete — acceptance pending**.

## Dependency detection only — 2026-10-27

At the user's request, dependency installation and maintenance are removed.
Only rclone/WinFsp detection, existing-rclone selection, native file browsing and
rechecks remain. Installation/download/progress, MSI/UAC helpers and maintenance/
rollback services are removed. Existing binaries, configurations, credentials,
caches and installer evidence remain; legacy records are read-only discovery
hints and old installer operations are never resumed. Phase 2 now covers detection
and selection; later phase numbers and application features are unchanged.
Historical installer/UAC/driver/reboot evidence below is retained but is no longer
an acceptance requirement. Current portable clean-machine discovery, actual login,
mount readiness and packaged accessibility remain required. Phase 10 remains
**Implementation complete — acceptance pending**. Current verification is recorded
in [Testing](TESTING_THROUGH_2026-11-04.md#dependency-detection-only); earlier full-gate/package passes
do not certify this revision. The focused gate passed **2,051 fast tests and
57 selected dependency/native/configuration cases**, Ruff/Pyright/policy/catalog checks and
Bandit (zero medium/high). A fresh 1,990-file onedir/verified ZIP passed independent
structure/module checks, targeted EN/DE startup/discovery and the unchanged
both-protection-mode configuration/password-helper package probes. Physical packaged
accessibility and the unchanged final full gate remain separate.

## Unattended schedule execution — 2026-10-27

The user's focused clarification replaces additions-only automation with explicit
automatic execution of the saved COPY/MOVE/SYNC profile, including overwrites,
deletions and execution alongside mounts. A short native EN/DE checkbox and note
explain the effects. Fresh previews and validation remain in the background;
successful runs need no review. Errors, interruptions and invalidated settings
pause the schedule. Legacy additions-only consent never enables broader authority.
Verification is recorded in [Testing](TESTING_THROUGH_2026-11-04.md#unattended-schedule-execution).
The final quick gate passed 2,162 fast tests, static/catalog/security checks;
the selected real integration/native/manual-mount regressions passed all 41 cases.
Phase 10 remains **Implementation complete — acceptance pending**; historical
full-gate/package results below predate this change and do not certify it.

## Phase 10 implementation complete — acceptance pending — 2026-10-27

The user confirmed preceding acceptance and authorized the next phase. Phase 9
is accepted under that confirmation; individual previously deferred release
scenarios are not inferred to have passed. Phase 10 implements persistent
in-process schedules, fresh-preview automation, VFS queue/capability diagnostics,
safe directory-metadata forgetting, notifications/quiet mode, explicit side-by-side
app-assisted rclone maintenance/rollback and portable upgrade preservation.
The candidate is **1.0.0rc1**, not an accepted/published 1.0 release. Current checks
and remaining release gates: [Phase 10 validation](../PHASE10_VALIDATION.md).
The final unchanged full quality gate passed: **3,412 tests passed, nine native
file-symlink cases skipped, 95.73% overall coverage**, and every required non-UI
module at least 95%. Static, 838-message catalog, security and dependency-audit
checks passed. The fresh **1,991-file onedir and portable ZIP** passed all
language/catalog/configuration/helper/desktop/transfer/scheduling probes and the
independent structure check. Earlier recorded full-suite failures and coverage
deficits are closed by this current successful evidence, without weaker gates.
Final packaged physical NVDA/JAWS, scaling/high contrast, actual Windows login
and clean-machine dependency/UAC/driver/reboot acceptance remain separate.
[ADR 0010](../adr/0010-scheduling-maintenance.md), [usage](../SCHEDULING.md).
This supersedes historical “Phase 10 not started” statements; historical evidence
retains its original dates and boundaries.

## Stable dependency refresh — 2026-10-26

The authorized dependency refresh pins CPython 3.15.2 x64 and Hatchling 1.32.4,
updates 22 external lock records and refreshes the reviewed missing-dependency
rclone offer to 1.75.2. All 103 external lock records match the current stable
PyPI releases. wxPython 4.3.2 and PyInstaller 6.22.3 remain current. The existing
external rclone 1.75.2 and WinFsp 2.1.25156.0 installations already match upstream
stable releases and were not modified. Historical 1.75.1 mount-upgrade fixtures
remain independent of the current offer, preserving real version/hash changes.
See [versions, setup, provenance and verification](TESTING_THROUGH_2026-11-04.md#stable-dependency-refresh).

Lock consistency, installed compatibility, the isolated sdist/wheel build and
the independent audit passed (100 audited external distributions, zero known
vulnerabilities; the editable application is skipped). The separate five-package
isolated Hatchling backend audit also reports zero known vulnerabilities. Both
reviewed external downloads passed hash/size checks; GPG verified rclone's signed
checksum and the existing native trust policy verified the WinFsp MSI. No
installer was executed.
A real cross-process file-lock contention/reacquisition check and offline
virtualenv creation with Python 3.15.2/seeded pip 26.2.2 also passed.
All 14 selected manifest/current-installation/real retained-write upgrade cases
passed. The initial 1,990-file standalone build/check-only and portable ZIP
passed; that build records zero GUI smoke runs, separately from native tests.
Six additional real SFTP/TLS cases passed in both protection modes. Independent
Bandit reported zero medium/high findings (15 low).

The full run completed **3,179 passed, nine failed and nine native-symlink skips
(Windows privilege 1314), in 3:07:50**. Three native driver/worker timeouts passed
unchanged in an isolated three-case coverage run. Six stale WebDAV expectations
were corrected to verify the existing durable safe failure history and immutable
review guard without allowing a child; all 23 overlap/failure-history cases then
passed. The final quick gate passed all 1,980 fast tests and static/catalog/
security stages. These checks do not turn the original full run green.
Independent full-report coverage is 95.64% overall, but preview_catalog (89.01%)
and preview_report (93.02%) miss the 95% per-module requirement. Those production
modules are unchanged. Full-run timing failures, coverage gaps and a fresh
successful full gate remain open acceptance evidence; thresholds are unchanged.

The final fresh Onedir/portable ZIP and independent check-only gate passed
(1,990 files), including EN/DE starts/catalog recovery, both-mode configuration/
helper checks, desktop/mount workflows and four packaged transfers with native
review, exact readback and durable history. Runtime, lock hash and embedded
dependency-offer bytes match the current source; no incomplete marker remains.
Package success does not close the full-suite timing or coverage items above.
The closing check also refreshed the development-only jsonpointer record from
3.5 to the newly available 3.6. Direct pointer/schema-format probes and the
renewed audit passed; final package evidence uses the final 3.6 lock. Earlier
full-run evidence retains its actual 3.5 environment.
The first 3.6-lock package attempt exposed an invalid native sibling handle in
the transfer smoke driver. The driver now observes the complete label/table
pair with the unchanged bounded wait, retries only absent/expired handles and
retains wrong-association/other-error refusal. All twelve driver regressions
passed, including six new negative/readiness cases. The incomplete attempt is
retained; current verified package evidence uses a fresh output root.

Application logic, configuration/credential handling, native UI and all 782
English/German messages remain unchanged. Fresh physical NVDA/JAWS, scaling/high
contrast, fresh-login, clean-machine installation and live-cloud acceptance are
not established by automated checks. Phase 9 remains Implementation complete —
acceptance pending; Phase 10 is not started.

## Development/build dependency security updates — 2026-10-26

Review problem 6 updates only filelock (4.2.1), setuptools (84.1.0) and
virtualenv (21.14.10), with explicit resolver security floors. Every other
locked package record remains unchanged. There are no application service,
configuration/credential, persistence, native UI or catalog changes. The package
smoke driver now waits for review-control construction and observed Start
readiness before clicking. Six new regressions cover translated captions,
delayed construction/readiness and missing/disabled-control timeouts without a
click. It preserves the existing production preview guards and test deadline.

The locked sync and lock consistency check passed. The current dependency
audit checked 101 installed distributions with zero known vulnerabilities.
The combined quick gate passed Ruff lint/format, strict Pyright, rclone policy,
782-message catalog validation/compilation, 1,974 fast tests and all eight
selected native production-entry-point cases. Bandit reported zero medium/high
findings (15 low). A real native file-lock contention/reacquisition check and
offline virtualenv creation with a usable seeded pip also passed.
The final fresh Onedir package and portable ZIP passed the complete package
smoke and independent check-only gate (1,985 files). Evidence includes two
EN/DE starts, three catalog recovery cases, both-mode configuration/helper
probes, packaged desktop/mount workflows and four packaged transfer cases.
The build manifest matches the current lock hash and all three patched versions.
Two earlier failed package attempts retain their incomplete markers; their
driver readiness failures and corrections are recorded in the testing notes.
See [commands and acceptance limits](TESTING_THROUGH_2026-11-04.md#developmentbuild-dependency-security-updates).

Actual runtime is CPython 3.15.1 x64/wxPython 4.3.2; the repository's 3.15.0
pin is unchanged. uv's attempted automatic 3.15.0 discovery/download failed
with a missing minor-version-link target; verification explicitly selected the
existing project interpreter and disabled additional Python downloads. No fresh
full gate/coverage, physical NVDA/JAWS, fresh-login, clean-machine or live-cloud
acceptance is claimed. Phase 9 remains Implementation complete — acceptance
pending; Phase 10 is not started.

## Last transfer result per saved profile — 2026-10-26

Profile status, counters and details now use an independent indexed lookup,
retaining each saved profile's last run beyond the newest 200 global records.
Paging, profile rename and size-unit changes preserve those results. Startup
also revokes old retained reviews outside the newest page. A backed-up additive
schema-v1 to v2 upgrade preserves all run/profile payloads; failed migrations
retain readable v1 data and backups. English/German No recorded run wording
avoids implying that already pruned historical runs never happened.
See [the verification selection](TESTING_THROUGH_2026-11-04.md#last-result-per-transfer-profile).
The final documented combined quick gate passed Ruff lint/format, strict
Pyright, rclone policy, 782-message catalog validation/compilation, 1,968 fast
tests and all 23 selected integration/native cases. The fast set includes 21
new regressions; the selection includes six new real source/protection pairs
and two new native EN/DE cases. Bandit reported zero medium/high findings
(15 low), and `git diff --check` passed. The initial combined run passed both
test stages but failed Bandit on constant-part SQL construction; fully static
SQL corrected that finding and the complete same selection passed again.
Actual runtime was CPython 3.15.1 x64/wxPython 4.3.2; the 3.15.0 pin remains.
No fresh full gate/coverage, dependency audit, package, physical NVDA/JAWS,
fresh-login or live-cloud acceptance is claimed. Phase 9 remains Implementation
complete — acceptance pending; other review findings and Phase 10 are outside
this focused correction.

## File properties in transfer previews — 2026-10-26

File modification-time and metadata dry-run events now appear as destination
Update properties rows even for equal-content comparisons. Property rows use
their own structured size evidence, independent of copied content and old
backups; unknown/conflicting sizes stay unknown. Bidirectional evidence/row
validation refuses omitted file-property rows or the wrong side/type before
Start. English/German captions cover both files and directories, with explicit
item-specific selectable explanations. No durable history schema/counters,
configuration/credential policy or automatic execution changes are introduced.
See [the exact command and evidence](TESTING_THROUGH_2026-11-04.md#file-property-changes-in-transfer-previews).

The documented combined quick gate passed Ruff lint/format, strict Pyright,
rclone policy, 782-message catalog validation/compilation, 1,947 fast tests and
all 23 selected integration/native cases. These include six new real timestamp
pairs (copy and sync in each), the existing six preview pairs, new EN/DE property
rows/details and existing native review/list checks. Bandit reported zero
medium/high findings (15 low), and `git diff --check` passed. Thirty new fast
regressions cover evidence, sizes, ordering and invalid paths. Both original
empty-list regressions failed before the correction. Actual runtime was CPython
3.15.1 x64/wxPython 4.3.2; the 3.15.0 pin remains unchanged. No fresh full gate,
coverage, dependency audit, package, physical NVDA/JAWS or live-cloud acceptance
is claimed. Phase 9 remains Implementation complete — acceptance pending;
other review findings and Phase 10 remain outside this focused correction.

## Configuration journal capacity — 2026-10-26

SQLite now enforces the existing 16-MiB configuration database bound during
writes, preventing a successful growing transaction from poisoning subsequent
reads/startup. Completion and explicit abandonment move exact pending journal
bytes into history in one transaction, reusing payload pages. Actual capacity
and archival failures retain readable bindings, pending intent, full history,
remote identities and required credential generations. No history pruning,
schema migration, credential/UI/catalog change or automatic oversized-state
repair is introduced. See [the exact command and evidence](TESTING_THROUGH_2026-11-04.md#configuration-journal-capacity).

The combined quick gate passed Ruff lint/format, strict Pyright, rclone policy,
781-message catalog validation/compilation, 1,917 fast tests and all 32 selected
cases. These include 17 new SQLite regressions, six real source/protection
capacity/reconciliation pairs, metadata/interruption/migration integration and
seven native error cases with EN/DE delivery. Bandit reported zero medium/high
findings (15 low); `git diff --check` passed. The original overflow regression
failed before the correction. The initial artificial zero-headroom matrix
assumption and its corrected/negative coverage are recorded in the evidence.
Actual runtime was CPython 3.15.1 x64, SQLite 3.53.4 and wxPython 4.3.2; the
3.15.0 pin remains. No fresh full gate/coverage, dependency audit, package,
physical NVDA/JAWS, fresh-login or live-cloud acceptance is claimed. Phase 9
remains Implementation complete — acceptance pending. Other review findings
and Phase 10 remain outside this focused correction.

## Source password-helper import isolation — 2026-10-26

Source password helpers now use the installed interpreter's isolated mode.
Configuration working directories, user-site packages and Python import/runtime
overrides cannot supply helper code. Rclone keeps the approved cwd, while
private-pipe secret delivery, immutable old/new generations and packaged helper
dispatch retain their existing policy. Plaintext still invokes neither helper
nor keyring. There are no UI/catalog strings, schema changes or dependency updates.
See [the exact verification command and scope](TESTING_THROUGH_2026-11-04.md#password-helper-import-isolation).
The combined quick gate passed Ruff lint/format, strict Pyright, rclone policy,
781-message catalog validation/compilation, 1,900 fast tests and all 48 selected
cases, including the 13 isolation regressions, real credential/rotation/copy
operations, six transfer pairs and six native mount pairs with EN/DE delivery.
Bandit reported zero medium/high findings (15 low), and `git diff --check` passed.
Before the correction, three cwd shadow regressions failed as expected by
executing harmless marker code. Actual runtime was CPython 3.15.1 x64/wxPython
4.3.2; the repository still pins 3.15.0. No fresh full gate/coverage, dependency
audit, package, physical NVDA/JAWS, fresh-login or live-cloud acceptance is claimed.
Phase 9 remains Implementation complete — acceptance pending. Other separately
reported review findings and Phase 10 are outside this focused correction.

## Wrapped transfer namespace protection — 2026-10-26

Effective local transfer roots now reject extended/device/UNC namespaces through
direct and configured wrapper paths before filesystem inspection. The existing
local-drive/component policy applies before and after resolution and again in
the final process scan. Configuration/state containment, descendant-link guards,
source identity, protection and explicit review/start remain. No external file,
credential, UI string or database schema is changed by this validation.
The final documented quick command passed Ruff lint/format, strict Pyright,
rclone policy, 781-message catalog validation/compilation, 1,899 fast tests,
seven selected real cases and Bandit (zero medium/high findings). It repeats all
six source/protection pairs and a linked default/plaintext configuration case
after the final pre-join check. Earlier wider checks passed 18 linked-config/
descendant-link cases and seven native error cases; see
[exact commands and evidence](TESTING_THROUGH_2026-11-04.md#wrapped-transfer-namespace-protection).
The initial linked-config failure was an obsolete no-history expectation,
reproduced with the unchanged 4dd089a modules. Updated tests require retained
failures and revoked stale review without weakening child/file protection.
The new alias regression also fails as expected against those baseline modules.
Tests ran on actual CPython 3.15.1 x64/wxPython 4.3.2, while the repository still
pins 3.15.0. No fresh full gate/coverage, dependency audit, package, physical
NVDA/JAWS or live-cloud acceptance is claimed. `git diff --check` passed.
Phase 9 remains Implementation complete — acceptance pending. This correction
does not resolve the other separately reported review findings.

## Transfer history access-key collision — 2026-10-25

English Newest runs now uses Alt+W, leaving Alt+N for the Transfer menu.
German labels and access keys remain unchanged. The existing native
whole-window/menu mnemonic test now passes in both languages.
`uv run --locked python scripts/check.py --quick --tests
tests/test_mnemonics_native.py
tests/test_transfers_native.py::test_native_transfer_context_parity_and_empty_space`
passed Ruff, Pyright, rclone policy, 781-message catalog validation/compilation,
1,851 fast tests, 20 selected native cases and Bandit (zero medium/high findings).
Physical screen-reader and package checks were not run. Phase 9 remains
Implementation complete — acceptance pending.

## Transfer menu captions — 2026-10-25

Transfer main/context menus now reuse Edit and Remove from Mounts in English
and German. Only captions and catalogs changed; action/confirmation guards remain.
Quick checks passed Ruff, Pyright, rclone policy, 781-message catalog validation/
compilation and 1,851 fast tests. Ten EN/DE context-menu cases, exact native
caption/menu mnemonic checks and Bandit passed. The broader native window
mnemonic test has a pre-existing English Alt+N collision between Transfer and
Newest runs, reproduced with the original captions; the combined quick gate
therefore did not pass. Physical screen-reader and package checks were not run.
Phase 9 remains Implementation complete — acceptance pending.

## Transfer configuration renewal — 2026-10-25

Successful previews and explicitly confirmed starts accept same-source revisions
only after verifying that every transfer dependency remains equivalent. Ordinary
access-token/expiry renewal under the same refresh grant and unrelated remote
edits do not fail a preview. Changed transfer semantics revoke review and record
New preview required. Actual rclone completion and btClone validation errors are
distinguished in English/German details. Local-path, source/protection/credential,
executable, cancellation and explicit start safeguards remain.

The final documented quick gate passed **1,851 fast tests** and **2 selected real
changed-grant cases**, plus Ruff lint/format, strict Pyright, rclone policy,
783-message catalog validation/compilation and Bandit (zero medium/high findings).
The corrected configuration-update matrix, representative native cases and EN/DE
details passed **48 cases**; the initial complete native matrix passed all **12
cases**. Existing real transfer cases and corrected test-only expectations are
reported separately in [focused evidence](../TRANSFER_CONFIG_RENEWAL_VALIDATION.md).
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is not
started. No fresh full gate, package, physical screen-reader or live-account
acceptance is claimed.

## Transfer preview access keys — 2026-10-25

English/German search, filter/sort choices, the planned-change list and displayed
count now have distinct native label mnemonics. German Refresh preview uses
Alt+V, avoiding Cancel's Alt+A. Preceding labels and Ctrl+F remain in place.
The combined quick gate passed 1,813 fast and 9 selected native tests, including
all six source/protection review cases. Ruff, Pyright, rclone policy, 782-message
catalog validation/compilation, Bandit and `git diff --check` passed. See
[preview validation](../PREVIEW_LIST_VALIDATION.md) for commands and unrun physical
keyboard/screen-reader, packaged and full release checks.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started.

## Mount recovery menu visibility — 2026-10-24

Resolve problem now appears in the main and context menus only when the selected
mount observation reports a non-NONE issue, matching the existing warning.
It disappears after recovery or deselection and returns in its original position
when a problem appears. Busy/loading/shutdown states still disable the visible
action; stale/direct calls recheck current evidence. No strings, credentials,
cache state, retry policy or confirmation guards change. See
[verification command and coverage](TESTING_THROUGH_2026-11-04.md#reported-issue-visibility-for-mount-recovery).
The initial native attempt exposed an automatic menu-ID lifetime error and a
teardown access violation. Keeping the original detached MenuItem alive corrected
the ownership error; a targeted rerun of menu/dialog/no-service composition tests
passed all 149 cases. The final documented combined quick command passed: Ruff
lint/format, Pyright, rclone policy, 779-message catalog validation/compilation,
1,813 fast tests, 156 selected native/integration tests and Bandit. All six
real source/protection mount pairs passed. `git diff --check` passed. Physical NVDA/JAWS,
scaling/high contrast, packaging and the full release gate remain unrun for this
change. Phase 9 remains **Implementation complete — acceptance pending**;
Phase 10 is not started.

## Selection-aware context menus — 2026-10-24

Transfer-profile context menus put Review and start first. Remotes, Mounts and
Transfers omit row actions without a selection, including keyboard invocation
with a remaining native focused row. General Add actions and Remote Reload keep
their shared captions and availability checks; main-menu order is preserved.
No strings, credentials, persistence or execution safety guards change.
See [focused verification command and coverage](TESTING_THROUGH_2026-11-04.md#selection-aware-list-context-menus).
Ruff lint/format, Pyright, rclone policy, catalog validation/compilation (779
messages) and 1,813 fast tests passed. The selected run passed 166 tests and
failed one existing native mount focus assertion before context-menu invocation
(`rclone_default-plaintext-en`, `tests/test_mount_native.py:129`): FindFocus
returned None (`active_handle=0`). The combined quick command exited 1 and
was not rerun in full. Separate `uv run --locked bandit -r src -ll` passed.
The unchanged failing case passed on a targeted rerun:
`uv run --locked pytest -q --no-cov "tests/test_mount_native.py::test_native_mount_profile_worker_and_exit[rclone_default-plaintext-en]"`
(one passed). No assertion, focus behavior or retry policy was weakened.
Physical NVDA/JAWS, scaling/high contrast, packaging and the full release gate
remain unrun for this change. Phase 9 remains **Implementation complete —
acceptance pending**; Phase 10 is not started.

## Preview preparation without a stationary gauge — 2026-10-24

Removed the indeterminate gauge and its animation timer. Unknown comparison
totals use persistent native English/German status and selectable observed counts.
Cancellation still waits for completion; fresh review and explicit start remain
mandatory. Focused checks and unrun acceptance are recorded in
[Phase 9 verification](../PHASE9_VALIDATION.md): 1,813 fast tests and 26 selected
cases passed; six new wrapped-label assertions failed, were corrected for native
line wrapping and passed on targeted rerun. Static/catalog checks and separate
Bandit passed; the initial combined quick command was not rerun in full.
Phase 9 remains **Implementation
complete — acceptance pending**; Phase 10 is not started.

## Simplified transfer preview review — 2026-10-24

Removed the Preview status input and redundant ready/loading guidance from the
English/German review dialog. Invalid/expired previews retain a conditional text
warning; explicit Start, default Cancel and all loading/validity/execution guards
remain. See [Phase 9 verification](../PHASE9_VALIDATION.md) for focused checks and
unrun manual/package acceptance. Quick checks passed 1,813 fast and 33 selected
tests, with static/catalog checks and Bandit. Phase 9 remains **Implementation complete —
acceptance pending**; Phase 10 is not started.

## Retained transfer errors and native dialogs — 2026-10-24

Failed previews/transfers now open one selectable native error dialog; safe
preparation/start failures and completed results survive later readback failures.
Error/uncertain records are excluded from automatic history pruning, with native
English/German paging in batches of 200. Redaction and diagnostic limits remain
in force. See [Phase 9 verification](../PHASE9_VALIDATION.md) for executed checks and
unrun manual/package acceptance. Phase 9 remains **Implementation complete —
acceptance pending**; Phase 10 is not started.

The final quick run passed 1,813 fast tests and 100 of 101 focused tests. One
native successful-transfer case lost focus (None instead of the list); it had
passed in the earlier 40-test native/integration selection. Its exact assertion
and failing gate remain recorded. Static/catalog checks and separate Bandit pass;
this does not establish a green combined gate or resolve the focus trigger.
The isolated unchanged failing node passed on countercheck (22.01 seconds).

## Remaining-time investigation — 2026-10-24

The reported short-transfer behavior was not reproduced with an isolated
bandwidth-limited copy: rclone reports positive, decreasing ETA before completion
and the existing column supports it. Retain the column and Unknown when upstream
cannot estimate; no production or localization change is needed. New real
source/protection regressions and expanded native EN/DE checks are tracked in
[Phase 9 evidence](../PHASE9_VALIDATION.md). The quick gate passed **1,799 fast**
and **177 selected tests**, static/catalog checks and Bandit with zero medium/high
findings. Original live-workload reproduction,
screen-reader/package/full-gate acceptance remain unverified. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## File sizes in preview rows — 2026-10-24

Planned changes now includes Size / Größe using the saved Standard, Bytes, KB,
MB or GB display and selected language. Structured byte observations remain in
the bounded private preview catalog. Incoming content sizes stay separate from
old destination/backup sizes. Missing/conflicting sizes remain Unknown and
directory cells stay empty. Native labels, focus/selection, worker-only I/O and
fresh review/start authority are retained. No durable schema migration is needed.

The broader quick selection passed **1,797 fast tests** and **184 selected
tests**, including the EN/DE native list and six real source/protection pairs.
The additional real-backup regression exposed ambiguous rclone `move` events;
copy/sync backup moves are now excluded from incoming-size observations. Move
backup conflicts remain Unknown. Final corrected checks and unrun acceptance
are recorded in [preview verification](../PREVIEW_LIST_VALIDATION.md). The final
quick gate passed **1,799 fast tests** and **62 selected tests**, with Ruff,
Pyright, policy, **779** validated/compiled German messages and Bandit
(zero medium/high findings). Final `git diff --check` passed.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started.

## Saved size display unit — 2026-10-24

General preferences now offers Standard (automatic), Bytes, KB, MB and GB.
Successful OK/Apply immediately updates transfer rows and subsequent review and
history details; fixed units retain two-place decimal rounding. Settings schema
v4 backs up original v1/v2/v3 databases before upgrading and preserves existing
preferences, revisions and selection. Cancel/errors preserve the last applied
display and editable drafts. EN/DE labels, native keyboard/focus behavior and
precise saved bandwidth limits remain supported.

Ruff, Pyright, rclone policy, **778** checked/compiled German messages and
**1,781 fast tests passed**. The broad selected run had **207 passed / 1 native
Ctrl+, delivery timeout**, including successful new size-unit tests and all six
real-transfer source/protection pairs. The complete affected native preferences/
hotkey group subsequently passed **40 tests**. Bandit (zero medium/high findings)
and final `git diff --check` passed. This is not a clean broad quick-gate result;
initial test corrections and transient failures remain in
[Phase 9 verification](../PHASE9_VALIDATION.md). Full/package/physical screen-reader
and live acceptance remain unrun. Phase 9 remains **Implementation complete —
acceptance pending**; Phase 10 is not started.

## Adaptive transfer size units — 2026-10-24

Transfer rows, previews and history details automatically choose decimal
KB/MB/GB with exactly two localized decimal places and half-up rounding. Units
follow each value; column captions are unit-free. Rates use the same format per
second. Rounded 1,000 KB/MB advances to the next unit. Unknowns, stored byte
counters, precise saved bandwidth limits and native selection/focus are preserved.

Quick verification passed **1,743 fast tests** and **106 selected tests**, including
native EN/DE cases and real transfers across all six source/protection pairs.
Ruff, Pyright, rclone policy, **775** checked/compiled German messages and Bandit
(zero medium/high findings) passed. Commands and unrun full/package/manual/live
acceptance are recorded in [Phase 9 verification](../PHASE9_VALIDATION.md).
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started.

## Searchable transfer preview items — 2026-10-24

Transfer review now includes a native virtual file/directory list with Name first
and an explicit affected Source/Destination side on every row. Worker-backed
search/filter/sort, selectable item details, keyboard/context actions, bounded
private session storage and EN/DE help are implemented. File rows require matching
structured rclone operation evidence; incomplete/unreadable catalogs block start.
Directory groups do not claim creation/deletion. Expired lists remain readable;
explicit refresh requires another dry-run and review. Existing final configuration
validation/recovery, single-use consent and execution revalidation are retained.

The final quick command passed **1,697 fast tests** and **48 selected tests**,
with Ruff/Pyright/policy, **774** validated/compiled German messages and Bandit
(zero medium/high findings). Native and broader development results, corrected
regressions and unrun acceptance are recorded in
[preview validation](../PREVIEW_LIST_VALIDATION.md).
The final native rerun passed **13 tests**, including all six final configuration
change/retry cases and the 100,000-row list. Final focused selections total **61**.
Full coverage/dependency audit, packaging, physical NVDA/JAWS, scaling/high-contrast
and live-provider acceptance remain separate. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Omit process exit codes from transfer review — 2026-10-23

The transfer review window now omits the exit-code line in EN/DE. Typed errors,
redacted diagnostics and diagnostic-limit notices remain visible. History details,
stored codes, failure detection, explicit start consent, native selection and
focus behavior are unchanged.

Quick verification passed **1,660 fast tests** and **87 selected tests**, including
native review/error dialogs and zero/unknown/nonzero code cases. Ruff lint/format,
strict Pyright, rclone policy, **727** checked/compiled German messages, Bandit
(zero medium/high findings) and `git diff --check` passed. See
[Phase 9 verification](../PHASE9_VALIDATION.md) for commands and scope.
Full regression/coverage, dependency audit, packaging, the real-transfer matrix,
physical NVDA/JAWS and live-provider acceptance were not rerun. Phase 9 remains
**Implementation complete — acceptance pending**.

## Describe preview work as planned transfers — 2026-10-23

Preview details/review now show planned size and file count with To transfer /
Zu übertragen wording, and describe source removals as future changes. New plus
differing comparison records determine the planned file count; measured checks
and errors remain visible. Runtime speed, ETA, transferred bytes and completed
transfer counts are omitted from previews. Actual-run metrics, stored counters,
deletion placement, native selection/focus and explicit start consent are unchanged.

Quick verification passed **1,654 fast tests** and **62 selected tests**. Ruff
lint/format, strict Pyright, rclone policy, **726** checked/compiled German
messages, Bandit (zero medium/high findings) and `git diff --check` passed.
An isolated real-rclone preview reported the 23-byte payload as total size and
created no destination file. Commands and scope are recorded in
[Phase 9 verification](../PHASE9_VALIDATION.md).
Full regression/coverage, dependency audit, the full source/protection transfer
matrix, packaging, physical NVDA/JAWS and live-provider acceptance were not rerun.
Phase 9 remains **Implementation complete — acceptance pending**.

## Refine transfer readiness and deletion placement — 2026-10-23

Deletion counters now close the corresponding file-count section: estimated
changes for previews and completed-file metrics for actual runs. Validated
previews display Ready to transfer / Bereit zur Übertragung. This changes display
text only; explicit start confirmation, review expiry, persisted states, counters,
native selection and focus behavior remain intact.

The documented quick gate passed **1,648 fast tests** and **56 selected tests**,
including native EN/DE review, saved-limit and context-menu cases. Ruff lint/
format, strict Pyright, rclone policy, **725** checked/compiled German messages,
Bandit (zero medium/high findings) and `git diff --check` passed. Commands and
evidence are in [Phase 9 verification](../PHASE9_VALIDATION.md).
Full regression/coverage, dependency audit, new real-transfer matrix, packaging,
physical NVDA/JAWS and live-provider acceptance were not rerun. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Readable transfer review and history — 2026-10-23

Transfer summaries now omit internal UUIDs and prioritize actual deletions and
clearly marked preview estimates. Compact EN/DE wording retains paths, saved
settings, limits, backups, measured counters and redacted diagnostics. Dates and
decimal MB/s bandwidth use the selected language. Formatting lives in the focused
`ui/transfer_text.py` module; native selection, labels, Cancel default and focus
restoration remain intact. Persisted identities and execution authority are
unchanged.

Final documented quick verification passed **1,648 fast tests** and **97 selected
tests**. Ruff lint/format, strict Pyright, rclone policy, **725** checked/compiled
German messages, Bandit (zero medium/high findings) and `git diff --check` passed.
The preceding wider selection passed 137 cases, including the real six-source/
protection workflow, and failed four English display assertions. Replacing the
ambiguous empty-filter text with No exclusions fixed those four unchanged tests;
they are included in the final 97. Initial terminology failures and exact commands
are recorded in [Phase 9 evidence](../PHASE9_VALIDATION.md).

Full regression/coverage, dependency audit, fresh packaging, physical NVDA/JAWS,
scaling/high contrast and live-provider acceptance were not rerun. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Reject linked storage files and SQLite sidecars (R4) — 2026-10-23

Application storage now uses one non-following metadata observation per main
file and `-wal`, `-shm`, `-journal` sidecar. Reparse points (including dangling
links), nonregular files, hardlinks and access/metadata failures are rejected with
the existing safe storage issue. Mount/transfer stores check before initial
private-file creation; current/rotated Activity logs reuse the guard. Targets,
ACLs, approved external configuration links and R1-R3 safeguards are preserved.
No migration, credential/dependency policy, new UI string or focus change is
introduced. The check is not an atomic namespace lock.

The documented quick gate passed **1,628 fast tests** and **139 selected tests**,
with **8 explicit Windows-error-1314 file-symlink skips**. Real junction/hardlink
tests cover all five stores, four leaf names and rotated logs; actual configuration,
credential/helper, six-source/protection R2 and R3 regressions passed. Final Ruff
lint/format, strict Pyright, rclone policy, **715** checked/compiled German messages,
Bandit (zero medium/high findings) and `git diff --check` passed. The final native
error-dialog selection passed **5 cases**, including real EN/DE junction failures.
Commands, initial failed attempts and limits are in
[R4 verification](../STORAGE_LEAF_VALIDATION.md).

The file-symlink success paths remain unverified without the Windows creation
privilege. Full regression/coverage, dependency audit, fresh packaging, physical
NVDA/JAWS and live-provider acceptance were not rerun. Other outstanding findings
and historical native focus/cleanup failures remain separate work. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Preserve operation results when Activity cannot be saved (R3) — 2026-10-23

Successful operations now deliver their actual result even if subsequent Activity
persistence fails; genuine failures retain their original issue and exact
configuration-before-continuation delivery. A logging fault cannot roll back a
committed Preferences hotkey or replay the operation. Safe events retain original
times in a bounded worker retry queue (200 events, 20 writes per turn, five seconds
after faults). Reload includes pending entries; overflow and potential log loss
on exit remain explicit. The separate EN/DE warning uses the existing selectable
Activity control without focus changes or repeated modal errors.

Final quick verification passed **1,561 fast tests** and **49 selected tests**.
The wider native selection passed **47 tests**, and the final eight new EN/DE/
source/protection regressions passed **8 tests** after the final guards. Ruff
lint/format, strict Pyright, rclone policy, **715** checked/compiled German messages,
Bandit (zero medium/high findings) and `git diff --check` passed. Commands, actual
evidence and initial environment failures are in
[R3 verification](../OPERATION_ACTIVITY_VALIDATION.md).

No configuration, credential, source, process/cache policy, dependency or
persistence migration is changed; R1/R2 safeguards remain intact. R4/R5 and the
historical native focus failures remain separate work. Full regression/coverage,
dependency audit, fresh package, physical NVDA/JAWS and live-provider acceptance
were not rerun. Phase 9 remains **Implementation complete — acceptance pending**;
Phase 10 is not started.

## Protect physical targets of linked configurations (R2) — 2026-10-23

Local transfer preflight now protects the approved configuration path and its
already-verified physical target. Source, destination and backup roots cannot
contain that file through direct paths or wrappers; existing saved profiles are
rechecked before preview and final execution. Linked configurations stay in place
and safe sibling transfers remain usable. Existing configuration observations
continue to reject changed junction targets. No credential/ACL change, migration,
new UI string or focus change is introduced; R1 safeguards remain intact.

Verification passed **1,545 fast tests** and **50 selected safety tests**, then
**24 focused tests** including the new real six-source/protection junction matrix.
The native save/error selection passed **12 tests**, including EN/DE correction,
cancellation and focus. Ruff lint/format, strict Pyright, rclone policy, **715**
checked/compiled German messages and Bandit (zero medium/high findings) passed.
Final `git diff --check` passed. The current host required explicitly locating
existing uv/rclone installations and running outside the sandbox; initial PATH,
temporary-directory and DLL-loader failures are recorded separately.

Commands, evidence and limitations are recorded in
[Phase 9 evidence](../PHASE9_VALIDATION.md). R3-R5 and the historical native focus
failures remain separate work; the passing native selection does not explain
those failures. Full regression/coverage, dependency audit, fresh package,
physical NVDA/JAWS and live-provider acceptance were not rerun. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Reject descendant links in local transfer trees (R1) — 2026-10-23

Local transfer checks now inspect existing source/destination/backup descendants,
including dangling or excluded links, and refuse link-following/materializing
options on contacted local backends through wrappers. Save, preview/review and
final execution use bounded worker scans; the actual child launch rechecks local
roots under the executable lease before the final configuration observation.
Independent writers must remain stopped; this is not a namespace lock. No config,
profile/history migration, credential policy, ACL rewrite, new UI string or
automatic restart is introduced. Existing EN/DE selectable errors are reused.

The final documented quick selection passed **1,539 fast tests** and **50 selected
tests**, including all six source/protection pairs at the actual process boundary.
Ruff lint/format, strict Pyright, rclone policy, **715** checked/compiled German
messages and Bandit (zero medium/high findings) passed. The real copy/move/sync
matrix passed **6 source/protection cases** (246.74s), including exact old-byte
version backups and source removal for Move. The existing real sync/backup/
deletion-cap test passed **1 test** (10.28s). Commands and separate initial failed
evidence are recorded in [Phase 9 evidence](../PHASE9_VALIDATION.md).

The native save/correction selection completed with **11 passed, 1 failed**. The
failure was immediate focus restoration after the storage-error edit workflow
for `explicit_path-encrypted-de`: Windows SetFocus returned error 87 and
FindFocus was None. Its new real-junction rejection and draft-retention steps
had succeeded. The isolated identical node passed **1 test** with unchanged
assertions. The original failure remains evidence; no focus retries or weaker
assertions were added, and the earlier intermittent focus defect is not claimed
resolved. Sandbox uv-cache denial required authorized host checks.

The broader initial matrix also exposed a pre-existing matched-destination Move
dry-run report defect (R5), reproduced with the unchanged HEAD argument builder.
It remains separate work; no report-error guard was weakened. See the retained
failed evidence and independent overwrite/backup cases in the Phase 9 report.

Review findings R2-R5, full coverage/regression, dependency audit, fresh packaging,
physical keyboard/NVDA/JAWS, scaling/high-contrast and live-provider acceptance
remain separate work. Phase 9 remains **Implementation complete — acceptance
pending**; Phase 10 is not started.

## Reject overlapping backend roots — 2026-10-23

The Phase 9 review reproduced a sync preview that treated WebDAV `/parent/`
and `/parent/child/` as separate storage because their complete configuration
hashes differed. Collision validation now compares effective WebDAV URL roots
and profile paths, independent of credentials/vendor defaults, on Save, preview
and final execution. Backups and existing saved profiles use the same validation.
Alias/Crypt/chunker and local-path safeguards remain. Unknown same-backend root
mappings are conservatively refused rather than assumed separate; documented
server-side alias/redirect boundaries remain explicit.

The documented quick overlap selection passed **1,501 fast tests** and **121
selected tests** (363.75s), including all six source/protection pairs for the new
real WebDAV regression and existing copy/move/direction matrix. The native
save/correction/cancellation selection passed **12 tests** (197.00s), covering
EN/DE, all source/protection pairs, editable drafts and selectable errors/focus.
No skips or setup/teardown errors were reported. Ruff lint/format, strict Pyright,
rclone policy, **715** checked/compiled German messages and Bandit (zero
medium/high findings) passed. The sandbox uv-cache failure required authorized
host execution. Commands/logs and limitations are in [Phase 9 evidence](../PHASE9_VALIDATION.md).

No new UI strings, widgets, credential policy, configuration writes, persistence
migration or automatic execution were introduced. Full regression/coverage,
dependency audit, fresh packaging, physical keyboard/NVDA/JAWS and live-provider
acceptance were not rerun. The earlier intermittent post-transfer focus failure
remains unexplained; these native save tests do not resolve it. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Display transfer sizes in MB — 2026-10-23

The native transfer list, review and history details now display measured sizes
in decimal MB (1 MB = 1,000,000 bytes) and throughput in MB/s. Babel applies the
selected English/German separators and up to six fractional digits, preserving
one-byte file-size precision. Unknown values remain unknown. Stored counters,
bandwidth settings, configuration/credential policy, execution safeguards and
native focus/selection behavior are preserved. The catalogs were extracted,
updated, checked and compiled, including all **715** German messages.

`uv run --locked python scripts/check.py --quick --tests
tests/test_transfer_metrics.py tests/test_transfer_metrics_native.py
tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history`
passed **1,466 fast tests** and **28 selected tests**. The selection includes
decimal conversion/limits, English/German native display, unknown/zero values,
selection/focus preservation and real 1,234,567-byte transfers in all six
source/protection pairs with controller detail readback. Ruff lint/format,
Pyright, rclone policy and Bandit (zero medium/high findings) passed. uv cache
access required running checks outside the sandbox. Final `git diff --check`
passed.

Physical NVDA/JAWS, fresh packaging and the full release gate remain unrun for
this focused change. Phase 9 remains **Implementation complete — acceptance
pending**; Phase 10 is not started.

## Check transfer configuration automatically — 2026-10-23

Check configuration has been removed from the Transfer menu, context menus and
the native page button. Blocked configuration on the visible Transfers page and
related preparation/editor failures now request the existing same-source worker
readback automatically. Checks wait for startup discovery, idle work and dismissed
modal inputs; hidden/minimized windows, other pages and an open Configuration
dialog defer them. Each blocked episode gets one automatic attempt; readback
failure cannot retry itself. Unresolved prerequisites open existing recovery once,
and F5/Ctrl+R retains deliberate retry. Profiles/history, source/protection policy,
credential handling, cache/process ownership and explicit fresh review/start
authority remain intact. English/German status/help describes automatic checking.

Catalog extraction/update/check/compilation validated all **715** German messages.
`uv run --locked python scripts/check.py --quick --tests
tests/test_config_discovery.py` passed **1,446 fast tests** and **12 configuration
integration tests**. Ruff lint/format, Pyright, rclone policy and Bandit (zero
medium/high findings) passed. The initial gate stopped at an unformatted changed
test; formatting was corrected before this completed run. uv cache access required
running checks outside the sandbox.

`uv run --locked pytest -q --no-cov tests/test_transfer_restart_native.py` passed
all **10 native cases**, including automatic startup recovery in all six
source/protection pairs, unchanged bytes/UUID, focus and missing/changed-source
recovery. The additional command `uv run --locked pytest -q --no-cov
tests/test_transfer_completion_native.py tests/test_transfers_native.py
tests/test_transfer_save_native.py tests/test_mnemonics_native.py` finished with
**51 passed, 1 failed**. The failure was an immediate history-list focus assertion
in `test_native_real_transfer_profile_preview_confirm_cancel_and_history` for
`explicit_path-plaintext-en`: Windows SetFocus returned error 87 despite visible,
enabled native controls. The actual transfer had succeeded. Its isolated exact
node rerun passed **1 test** with unchanged assertions. The original command is
retained as failed evidence; no production focus retries or weakened tests were
introduced. The subsequent command `uv run --locked pytest -q --no-cov
tests/test_transfers_native.py::test_native_real_transfer_profile_preview_confirm_cancel_and_history`
passed all **6 source/protection cases** with unchanged assertions. The isolated
focus failure remains unexplained and is not claimed fixed by these reruns.
Final `git diff --check` passed.

Physical NVDA/JAWS, fresh packaging and the full release gate remain unrun for
this focused change. Phase 9
remains **Implementation complete — acceptance pending**; Phase 10 is not started.

## Clarify German Add connection caption — 2026-10-23

The German remote context-menu action now reads Verbindung Hinzufügen, also
used by the shared main-menu caption. Ctrl+N, the H mnemonic, native action
dispatch, availability guards and focus behavior are retained. English text and
configuration/credential/security policy are unchanged. The existing bilingual
native menu regression expects the updated caption.

Catalog extraction/update/check/compilation validated all 717 German messages.
`uv run --locked python scripts/check.py --quick --tests
tests/test_remote_menu_native.py tests/test_mnemonics_native.py` passed **1,424
fast tests** and **38 selected native tests**. Ruff lint/format, Pyright, rclone
policy and Bandit (zero medium/high findings) passed. Final `git diff --check`
passed.
Physical NVDA/JAWS, fresh packaging and the full release gate remain unrun for
this caption change. Phase 9 remains **Implementation complete — acceptance
pending**; Phase 10 is not started.

## Keep Add connection visible in context menus — 2026-10-23

Remote context menus now retain Add with or without a selected connection. This
supersedes the remote-specific Add visibility rule from 2026-10-17. Existing
English/German captions, Ctrl+N, creation workflow and main-menu availability
guards remain: read-only/unavailable configurations, busy work and shutdown
disable creation. Native mouse/keyboard targeting and focus restoration remain
intact. No new UI strings or configuration/credential/security policy changes.

Regression coverage includes menu visibility, dispatch and availability in both
languages, plus selected-row creation/cancellation through the real catalog
worker in both protection modes with unchanged configuration bytes and selection.
`uv run --locked python scripts/check.py --quick --tests
tests/test_remote_menu_native.py tests/test_remote_native.py` passed **1,424 fast
tests** and **34 selected native tests**. Ruff lint/format, Pyright, rclone policy,
717-message German catalog validation/compilation and Bandit (zero medium/high
findings) passed. Final `git diff --check` passed. The sandbox could not access
uv's interpreter cache; completed checks ran outside the sandbox. Physical
NVDA/JAWS, fresh packaging and the full release gate are not claimed. Phase 9
remains **Implementation complete — acceptance pending**; Phase 10 is not started.

## Restore Add mount in context menus — 2026-10-22

Add mount now stays visible in the native context menu, including when a mount
profile is selected. This supersedes the mount-specific Add visibility rule in
the 2026-10-17 selection-aware refinement; remote menus retain their behavior.
The action reuses the main-menu ID, English/German caption, Ctrl+M shortcut,
availability checks and existing new-profile workflow. Unavailable creation is
shown disabled. Runtime-action ordering, row targeting and focus restoration
remain intact; no configuration, credential, process or cache policy changes.

Native regressions cover selected/empty lists, missing configuration, loading,
busy/shutdown states, creation without WinFsp, and mouse/keyboard dispatch in
both languages. `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_menu_native.py tests/test_mount_native.py` passed **1,424 fast
tests** and **97 selected tests**, including all six real source/protection
mount cases. Ruff lint/format, Pyright, rclone policy, validation/compilation of
717 German messages and Bandit (zero medium/high findings) passed. Final
`git diff --check` passed. No new UI strings are introduced. Physical NVDA/JAWS,
fresh packaging and the full release gate are not claimed. Phase 9 remains
**Implementation complete — acceptance pending**; Phase 10 is not started.

## Confirm transfers with running mounts — 2026-10-22

Transfer profiles and dry-runs no longer require stopping mounts. After explicit
review, a worker checks actual owned process liveness. Only a running mount
triggers an additional native Yes/No warning; No is the default and Yes applies
only to this launch. A dead process or stopped/retained profile does not warn.
Execution rechecks liveness, and the warning describes pending uploads, open
files, data-loss risks and delayed mount visibility in English/German.
Mount process/cache ownership, source/protection guards, fresh reviewed previews,
single-transfer policy and new-mount/recovery guards remain enforced.

The initial quick gate passed **1,422 fast + 110 selected tests**, including real
transfer integrations. The final quick gate, including cancellation of the new
mount-check stage, passed **1,424 fast + 14 selected tests**. The new native
WinFsp matrix passed all **6 source/protection cases** with upload/download,
decline/repeated consent, stopped mounts and focus restoration. Ruff/Pyright,
policy, **717-message** catalog validation/compilation and Bandit (zero
medium/high) passed. The existing native transfer/preview/completion selection
also passed **38 tests**, without skips or setup/teardown errors; final
`git diff --check` passed. No fresh full gate, package, physical screen-reader
or live-cloud acceptance is claimed. Verification and remaining acceptance are recorded in
[Phase 9 evidence](../PHASE9_VALIDATION.md). Phase 9 remains **Implementation
complete — acceptance pending**; Phase 10 is not started.

## Combine transfer preview and review — 2026-10-22

Review and start now creates a fresh dry-run with a cancellable native progress
dialog and automatically opens the review after successful validation/readback.
The separate Preview / retry main/context action is removed. Start still needs
explicit confirmation; cancellation, expiry, single-use review and all execution
checks remain enforced. English/German progress shows observed comparisons and
an indeterminate gauge for the unknown total, with keyboard cancellation and
focus restoration. The packaged probe follows the combined action.

The quick gate passed **1,418 fast tests** and **96 selected tests**;
Ruff/Pyright/policy, **714-message** catalog validation/compilation and Bandit
(zero medium/high) passed. The native selection passed **58 tests** without skips
or setup/teardown failures, including all six source/protection pairs, both
languages, cancellation, focus, failed validation, restart and menu mnemonics.
Final lint/format and `git diff --check` also passed.
No fresh full gate, package/probe, physical screen-reader or live-provider
acceptance is claimed. See [Phase 9 evidence](../PHASE9_VALIDATION.md).
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10
is not started.

## Retain transfer error messages — 2026-10-22

Transfer/preview history now preserves up to 12 distinct redacted rclone error
messages (1,024 characters each). Native Details shows them after completion and
restart, with visible limits and honest fallback for older runs without text.
Failed status points to Details; upstream messages retain their original language
with English/German surrounding guidance. No repeated modal alert is introduced.
Redaction precedes persistence and does not read configuration secrets or keyring.
Existing counters, failure classification, history and review safeguards remain.

The final quick gate passed **1,418 fast tests** and **106 selected tests**;
the earlier broader selection passed **160 tests**. All six real source/protection
Crypt/WebDAV failure cases retained HTTP 503 details after reopening SQLite.
Both native EN/DE details cases passed again on the final code, with selectable
text and focus restoration. Ruff/Pyright/policy, 709-message catalog validation
and compilation, Bandit (zero medium/high) and `git diff --check` passed.
No fresh full gate, package, physical screen-reader or live-provider acceptance
is claimed. Evidence and remaining acceptance are recorded in
[Phase 9 evidence](../PHASE9_VALIDATION.md). Phase 9 remains **Implementation
complete — acceptance pending**; Phase 10 is not started.

## Narrow first-release scope — 2026-10-22

The user removed management profiles for multiple managed installations,
including their import/export, and the btClone application installer from the
current plan. Phase 10 targets the portable onedir/ZIP first release; application
installer signing and lifecycle acceptance are no longer release prerequisites.
Mount/transfer profiles, one active configuration binding, and external
rclone/WinFsp dependency installation and maintenance remain in scope.

This is a documentation-only scope change. Phase 9 remains **Implementation
complete — acceptance pending**; Phase 10 is **Not started**. Earlier recorded
test results and the remaining portable/dependency release gates are unchanged.

## Recover blocked transfers after restart — 2026-10-22

Transfers now exposes Check configuration through a native button, main menu and
context menus without requiring a selected profile or a ready configuration.
F5/Ctrl+R rechecks blocked configuration readiness. Readback revokes old review
authority and publishes current same-source metadata before profile actions are
restored. Unresolved states open Configuration or Installations; default-source
and protection changes still require existing explicit acceptance.

Expired/interrupted previews, including old interrupted preview records, show
New preview required with TRANSFER_REVIEW. Counters and existing timestamps are
preserved. Actual interrupted transfers retain their unknown-outcome warning.
No automatic execution, configuration-byte edit, credential/cache cleanup or
silent source switch is introduced. English/German native controls, guidance,
catalogs and restart/recovery regressions are updated. Original reproduction and
actual validation are recorded in [Phase 9 evidence](../PHASE9_VALIDATION.md).

The documented quick gate passed **1,389 fast tests** and **72 selected tests**,
with no skips or setup/teardown errors. All six fresh-controller restart cases
and four missing-file/changed-default recovery cases passed. Ruff/Pyright/policy,
705-message catalog validation/compilation, Bandit (zero medium/high) and
`git diff --check` passed. Current transfer focus assertions passed; historical
failures remain unexplained.

Phase 9 remains **Implementation complete — acceptance pending**. No fresh full
gate, packaging, physical screen-reader or live-provider acceptance is claimed;
Phase 10 is not started.

## Preview completion after configuration changes — 2026-10-22

The reported dry-run finished in about 2.3 seconds; final configuration validation
then rejected a changed file. The old completion path left the native display on
Preparing preview despite having no running child, and persisted REVIEW before
validation. Typed final validation errors now become durable FAILED previews
with actual counters/timestamps/exit codes retained and no review authority.
Previews also publish same-source configuration readback before another action.
An explicit fresh preview and start confirmation remain mandatory.

Existing selectable English/German errors are reused. Ten new unit regressions
and all six real native source/protection cases passed, including visible failure,
configuration readback, old-review rejection and a fresh successful dry-run.
The documented quick gate passed **1,377 fast tests** and **61 selected real/native
tests**, with no skips or setup/teardown errors. Ruff/Pyright/policy, all 702 German
catalog messages, Bandit (zero medium/high) and `git diff --check` passed. Current
native transfer focus assertions passed; historical failures remain unexplained.
Detailed commands/results and the original failing counterchecks are recorded in
[Phase 9 evidence](../PHASE9_VALIDATION.md).

No new full gate, package, manual screen-reader or live-provider acceptance is
claimed. Phase 9 remains **Implementation complete — acceptance pending**;
Phase 10 is not started.

## Transfer directory validation and separate error dialogs — 2026-10-22

The profile editor accepts `/test` and `/` as paths relative to the selected
remote, storing `test` and an empty root path. Empty backup input remains disabled
regardless of its location selection. Strict domain paths, collision/preflight
checks, saved identities, mandatory preview and start confirmation are preserved.
Local input errors use separate selectable native dialogs; the validation text
field is removed. Directory/non-numeric errors and backup-location mismatch
restore correction focus. Worker error dialogs and draft retention are preserved.
English/German text, catalogs, documentation and native regressions are updated.

Ruff/Pyright/policy, 702-message catalog checks and **1,367 fast tests** passed.
The final broader native selection had **53 passes and one existing real-transfer
focus assertion failure**, with no setup/teardown errors. All six source/protection
slash-path save/reopen cases and all affected dialog/draft regressions passed.
The first run exposed an overly batched new fixture setup; operations now use
separate existing bounded worker waits. No assertions or limits were weakened.
Separate Bandit passed. The quick gate is not green: the post-transfer focus
failure remains unexplained, as do earlier similar failures. Full logs and
counterchecks are recorded in [Phase 9 evidence](../PHASE9_VALIDATION.md).

No fresh full gate, packaging, manual screen-reader or live-cloud acceptance is
claimed. Phase 9 remains **Implementation complete — acceptance pending**;
Phase 10 is not started.

## Transfer profile save-error correction — 2026-10-22

The profile editor now stays modal until worker validation and persistence
succeed. Dismissing a save error returns to all existing inputs with editable
focus; correction/retry and cancellation preserve the intended saved state.
Pending saves block duplicate submissions and dismissal. Draft identities stay
stable across retries. Existing English/German messages and safety checks are
reused. Focused checks are recorded in [Phase 9 evidence](../PHASE9_VALIDATION.md).
All six new source/protection cases passed repeatedly. Static/catalog checks,
1,367 fast tests and separate Bandit passed; the final broader native selection
had 43 passes and three unresolved post-transfer focus failures. An isolated
six-case countercheck passed, without explaining those failures. The quick gate
is not green; the evidence retains both failed runs and native focus metadata.
Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 is
not started. Fresh package and manual accessibility acceptance remain separate.

## Rclone transfer tuning defaults — 2026-10-22

The user's clarification supersedes empty inputs. New profile fields are filled
with numeric/checksum defaults freshly read from the selected executable through
authenticated `options/info`, off the GUI thread. Save stores those values; future
upstream changes affect new profiles. Saved values and history stay authoritative.
Legacy unset fields are filled only when editing/saving; blank numeric input and
unsupported metadata are rejected without guessed defaults. Connection/idle
timeouts, backlog, low-level retries and deletion timing also use rclone defaults.
Mandatory review, single-attempt jobs and observable move reports remain safety
requirements. English/German labels and default/explicit persistence are covered.
Focused validation is recorded in [Phase 9 evidence](../PHASE9_VALIDATION.md).
The dynamic-default quick gate passed 1,365 fast and 168 selected cases
(overlapping, no skips). Ruff/Pyright/policy, validation/compilation of 699 German
messages and Bandit passed. The final saved-checksum correction passed 97 affected
unit tests and six real source/protection snapshot/copy cases; `git diff --check`
passed. Details are recorded in the linked evidence; earlier empty-field results remain
historical.
Phase 9 remains **Implementation complete — acceptance pending**; no new package,
physical screen-reader or release acceptance is inferred.

## Transfer folder picker visibility — 2026-10-22

The transfer editor shows each source/destination/backup folder picker only for
Local folder. Remote selections hide the local picker, including saved remote
profiles; switching back restores it without changing directory text. Remote
picker calls are guarded. Native labels and editable path fields remain available,
and hidden buttons leave keyboard traversal. Existing English/German messages
are reused; no configuration, credential, transfer execution or persistence
policy changes are introduced. Usage, testing guidance and regressions are updated.

The documented picker quick selection in `docs/TESTING.md` passed **1,324 fast
tests (47.04s) and 27 selected native/real-transfer tests (115.65s)**. Ruff lint
and format, strict Pyright, rclone policy, validation/compilation of 696 German
messages and Bandit passed (15 low, zero medium/high findings). `git diff --check`
passed. Evidence: `target/transfer-picker-check-host.log`. The initial sandbox
uv-cache permission failure was resolved by the authorized host-side locked run.
Full regression/coverage, dependency audit, packaging and manual NVDA/JAWS,
keyboard/scaling/high-contrast/live-account acceptance were not rerun. Phase 9
remains **Implementation complete — acceptance pending**; Phase 10 remains
not started.

## Unlimited sync deletion limit — 2026-10-22

New transfer profiles default to -1 (unlimited destination deletions), as requested
by the user. The domain validator and preview-review guard accept this rclone
sentinel; zero and positive saved limits retain their meaning and are not migrated.
English/German native labels and help explain -1/zero. Mandatory real preview,
explicit confirmation, endpoint/workload guards and delete-after behavior remain
in place. No configuration, credential or cache policy changes are introduced.
Usage, plan, ADR, portable guidance and focused regressions are updated.

The documented Phase 9 quick selection in `docs/TESTING.md` passed **1,324 fast
tests (45.85s) and 95 selected transfer tests (382.11s)**, with overlapping
selections. Ruff lint/format, strict Pyright, rclone policy, validation/compilation
of **696 German messages** and Bandit passed (15 low, zero medium/high findings).
The six real unlimited-sync cases cover every source/protection pair and files
added at the destination after preview. Native EN/DE cases check the new default,
label, saved limits and invalid negative input. `git diff --check` passed.
Evidence: `target/sync-unlimited-check-host.log`. The initial sandbox uv-cache
permission failure was resolved through the authorized host-side locked command.
Full regression/coverage, dependency audit, packaging and manual keyboard/
NVDA/JAWS/scaling/high-contrast/live-account acceptance were not rerun.

Phase 9 remains **Implementation complete — acceptance pending**; Phase 10 remains
not started. Validation of this focused change is recorded separately from the
historical full regression/package evidence below.

## Phase 9 implementation complete — acceptance pending — 2026-10-22

Phase 9 implements real directory copy/move/one-way sync through the external
rclone, UUID-bound profiles, mandatory dry-run/review, measured progress,
cancellation, fresh retry, limits/filters, version backups and durable history.
The native Transfers tab/menu and English/German workflows are connected to the
production services. Workload guards preserve existing configuration, mount,
credential and retained-cache safety. Scheduling remains unstarted Phase 10.

The full regression passed **2,254 tests with one Windows privileged-link skip**
in 7,225.96s, with **95.19% overall coverage** and every required non-UI module
at least 95%. Static/catalog/coverage/Bandit stages passed. The full command
exited 1 at its dependency audit: development-only virtualenv 21.14.7 was newly
reported vulnerable. The narrow 21.14.9 constraint/lock correction passed the
audit (no known vulnerabilities), a real disposable-tool smoke and the locked
quick gate: **1,318 fast + 79 selected transfer tests**, overlapping selections.
The two-hour regression was not repeated for that development-tool-only patch;
the original command is not relabelled as an all-green full gate.

Fresh **1,985-file** Onedir/verified ZIP packaging passed language/catalog,
configuration/helper, desktop and all four actual EN/DE copy/move/sync probes.
There are **696 validated/compiled German messages**. Details and exact evidence:
[Phase 9 validation](../PHASE9_VALIDATION.md). Physical NVDA/JAWS, keyboard/scaling/
high-contrast and live-account acceptance remain unrun. This is a development
milestone, not release acceptance; Phase 10 remains not started.

## Phase 8 accepted; first release after Phase 10 — 2026-10-21

The user explicitly accepted the current Phase 8. Its status is **Accepted by
the user on 2026-10-21**, superseding historical acceptance-pending statements
below. No additional manual scenario, NVDA result or package run is inferred
from that confirmation. Phase 9 was not started at that historical checkpoint;
its subsequent implementation and evidence are recorded above.

The user moved the first release to completion and release acceptance of
Phase 10 as **version 1.0**, including all ten phases. Phase 8/9 builds remain
development artifacts; the former Phase 8 1.0 and Phase 10 1.5 release split is
superseded. The historical SFTP cleanup failure remains visible in its original
report; current regression/package evidence is recorded under Phase 9 above.
The native cleanup trigger is still unexplained. Unrecorded manual/real-login/
clean-machine and final first-release gates remain Phase 10 obligations. User
phase acceptance does not relabel historical results as passed.

The preceding implementation audit passed the locked quick gate with **1,257
fast tests** (46.81s) and **215 selected desktop/login/mount/hotkey/preferences
tests** (231.08s), overlapping selections, plus Ruff lint/format, strict Pyright,
rclone policy, validation/compilation of **615 German messages** and Bandit
(13 low, zero medium/high). The unchanged isolated SFTP countercheck passed in
18.84s; it does not replace the failed historical full run. That audit changed
no source files. This release-plan/status update changes documentation only;
runtime, security, accessibility and localization behavior remain unchanged.

## Localized shortcut key names — 2026-10-21

Preferences displays shortcut modifiers and supported special-key names using
the running English/German interface translation, including Strg/Umschalt,
Bild auf/Bild ab and Entf. Opening saved settings, recording and resetting share
the formatter. The editable field accepts displayed and portable names and
normalizes valid input before validation/registration/persistence. Stored
identities remain locale-independent. Formatting alone does not enable Apply;
language changes still apply after a user-controlled restart. Existing native
labels/focus, ownership, registration transactions and source/protection/cache
safeguards are preserved. Deliver Babel POT/PO/MO resources and regressions.

The focused formatter/preferences/hotkey command passed **93 tests** (20.83s),
including real native English/German recording, localized special-key input,
registration and SQLite save/reopen. Evidence:
`target/hotkey-localization-focused-host.log`. The documented final quick command
in `docs/TESTING.md` passed **1,257 fast tests** (47.40s) and **129 selected tests**
(21.42s), Ruff lint/format, strict Pyright, rclone policy, validation/compilation
of **615 German messages**, and Bandit (13 low, zero medium/high).
`git diff --check` passed. Evidence: `target/hotkey-localization-check.log`.
The initial uv sandbox cache denial required authorized host-side locked runs.
Full regression/coverage, dependency audit, packaging, physical keyboard,
NVDA/JAWS and scaling/high-contrast acceptance were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Native preferences tab focus — 2026-10-21

Remove the forced first-input focus from page-change notifications. As in
btText, the native notebook owns focus during ordinary page changes: Left/Right
retains tab-header focus, Tab enters the page and Shift+Tab returns to headers.
Dialog-opening language focus, explicit shortcut-error focus, recording-button
focus after capture and recording cancellation on page changes remain intact.
No persistence, security, source/protection, credential or mount-policy change;
existing English/German text and labels are reused. This supersedes the forced
page-change focus described in the prior tab-delivery entry below.

The new native arrow-navigation regression failed against the original handler
in both languages, then 32 preferences/hotkey native tests passed (14.52s).
The bounded native tab-focus command in `docs/TESTING.md` passed **1,198 fast
tests** (45.05s) and **42 selected native tests** (15.33s), Ruff lint/format,
strict Pyright, rclone policy, validation/compilation of **592 German messages**
and Bandit (13 low, zero medium/high). `git diff --check` passed. Evidence:
`target/preferences-tab-focus-check.log`. The sandbox uv-cache access failure
required authorized host-side locked commands. Full regression/coverage,
dependency audit, packaging and physical keyboard/NVDA/JAWS/scaling/high-contrast
acceptance were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Keyboard shortcuts preferences tab — 2026-10-21

Preferences now has native General and Keyboard shortcuts pages (German:
Allgemein and Tastenkürzel). Shortcut editing, recording/default actions and
shortcut status belong to the dedicated page. General retains language, login
startup and close behavior. Both pages scroll and share OK/Cancel/Apply;
save status stays visible below the notebook. Ctrl+Tab focuses the destination
page's first input. Changing pages cancels recording without losing drafts;
successful capture still returns focus to Record shortcut. Shortcut validation
or registration errors reveal the page and focus its field.

No settings migration, source/protection, credential, process-ownership or cache
policy changes. German labels are delivered, reusing Tastenkürzel for the
existing keyboard-help heading too. Babel extraction/update/check/compile ran;
the fuzzy General carry-over was corrected. Native tests cover page captions,
keyboard navigation, hidden recording cancellation, shared drafts, actual SQLite
Apply/Cancel/reopen, page-independent save status, error-page selection and
both pages' mnemonics. The initial focused native run passed 40 tests (14.80s).

The documented Separate preferences dialog command in `docs/TESTING.md` passed
**1,198 fast tests** (45.39s) and **67 selected native/service tests** (33.90s),
Ruff lint/format, strict Pyright, rclone policy, validation/compilation of
**592 German messages** and Bandit (13 low, zero medium/high).
`git diff --check` passed. Evidence: `target/preferences-tabs-check.log`.
The sandbox uv-cache access failure required authorized host-side locked runs.
Full regression/coverage, dependency audit, packaging, physical keyboard,
NVDA/JAWS, scaling and high-contrast acceptance were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**; no later phase was started.

## Shortcut recording focus — 2026-10-21

Successful shortcut capture returns focus to Record shortcut rather than the
editable field, including capture of the active registration through WM_HOTKEY.
Tab then reaches Use default shortcut. The native English/German regression
checks both focus paths and navigation, retaining Escape/Tab cancellation.
It failed against the original field-focus behavior in both languages before
the correction. Existing translated messages and native labels are reused;
registration, persistence, source/protection and mount safety are unchanged.

`uv run --locked python scripts/check.py --quick --tests
tests/test_hotkeys_native.py tests/test_preferences_native.py` passed **1,198 fast
tests** (45.52s) and **28 native tests** (14.63s), Ruff lint/format, strict Pyright,
rclone policy, validation/compilation of **591 German messages** and Bandit
(13 low, zero medium/high). `git diff --check` passed. Evidence:
`target/hotkey-record-focus-host-check.log`. The initial sandbox uv-cache denial
required the authorized host-side run. Full regression/coverage, dependency
audit, packaging, physical keyboard and NVDA/JAWS checks were not rerun.
Phase 8 remains **Implementation complete — acceptance pending**.

## Global window shortcut — 2026-10-21

Implement the user-requested configurable global shortcut, default
Ctrl+Alt+Shift+C, using btText's portable key model and native recording/apply
pattern. Preferences offers a labeled editable field, Record shortcut and
Use default shortcut. OK/Apply activates a validated available combination;
Cancel discards the draft. English/German labels, help, errors and unique
mnemonics are delivered and the MO catalog is compiled.

The GUI-thread Win32 adapter reserves a replacement alongside the current
binding until the serialized settings/Run-value save succeeds. Conflicts and
failed saves retain the old binding. Startup failure stays reviewable in
Preferences and in-memory Activity; Apply retries the saved value. MOD_NOREPEAT
prevents repeated toggling while a key is held. Frame destruction releases
registrations. The native recording field also handles key-down events and
scroll-panel navigation, preserving Tab and Escape behavior without hooks.

Reuse the existing tray-backed hide/restore path, preserve selected page and
available child focus, restore minimized frames and refuse toggles during
shutdown. Open modal dialogs prevent hiding. Source bindings, credentials,
mount ownership, pending-write stop restrictions and recovery caches are not
consumed or modified by this feature. Schema v3 adds only the nonsecret shortcut
field; additive v1/v2 migration retains a protected original backup and preserves
saved language/startup/close preferences, executable selection and revisions.

The final focused selection in `docs/TESTING.md` passed **97 tests** (35.85s),
including actual Windows registrations/conflicts/release, native WM_HOTKEY and
recording/navigation delivery, modal/shutdown/focus guards, Apply/Cancel/reopen,
save failure/retry and original v1/v2 database preservation. The native modal
test driver now lets its own ten-second deadline close the dialog before the
outer twelve-second pump deadline; an absent event surfaces an assertion instead
of leaving a nested modal loop running. No assertions or native coverage were
removed. Evidence: `target/global-hotkey-focused-final.log`.

The final `uv run --locked python scripts/check.py --quick` passed **1,198 fast
tests** (45.31s), Ruff lint/format, strict Pyright, rclone policy,
validation/compilation of **591 German messages**, and Bandit (13 low,
zero medium/high). `git diff --check` passed. Evidence:
`target/global-hotkey-quick-final.log`. Earlier attempts exposed a legacy
migration-test fixture assumption and missing native key-down/navigation
delivery in recording; both were corrected before the successful focused run.
Sandbox uv-cache permission failures were resolved through authorized host-side
locked commands. These are development checks, not release acceptance.

Full regression/coverage, dependency audit, package builds, physical global-key
delivery/held-key/layout/foreground checks, NVDA/JAWS, scaling/high contrast and
real login acceptance were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**; no later phase was started.

## Separate preferences dialog — 2026-10-21

Move the existing interface-language, login-startup and close-to-tray settings
into a resizable native dialog inspired by btText. Tools > Preferences... / Ctrl+,
and the notification-area command open it; the main notebook now has Remotes,
Mounts, Overview and Activity. OK saves and closes after worker success; Apply
saves without closing; Cancel/Escape/window close discard changes since the last
successful save. A fresh dialog opens from authoritative saved values, focuses
the language choice and returns focus to the invoking control on dismissal.

Failed saves keep the draft editable and report a dialog-owned localized error.
Pending saves block dismissal and duplicate submission. Background observations
finish before a queued save; foreground work temporarily disables saving.
Explicit startup-registration mismatch repair and the existing compensating
service remain available. No settings/schema/configuration/credential/cache
migration or security-policy change is introduced. Visible native labels,
standard buttons, scrollable DPI-aware content and unique English/German
mnemonics preserve native access.

The documented command in `docs/TESTING.md` passed **1,168 fast tests** (43.39s)
and **57 selected native/integration tests** (25.37s), Ruff lint/format, strict
Pyright, rclone compatibility policy, validation/compilation of **583 German
messages**, and Bandit (13 low, zero medium/high). The new dialog cases cover
actual SQLite reopening and an isolated UUID-scoped Windows Run value, posted
Ctrl+,/Enter/Escape, modal focus, Apply/Cancel/OK, delayed saves and failure/retry.
Existing installation/startup/tray/menu regressions also passed. `git diff
--check` passed. Evidence: `target/preferences-check.log`.

The initial sandbox uv-cache permission error was resolved by executing the
locked commands on the authorized local host. Babel extraction/update/check/
compile completed; fuzzy carry-over was corrected. Full regression/coverage,
dependency audit, package builds and physical keyboard/NVDA/JAWS, scaling/high
contrast and real logout/login acceptance were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Unique menu and dialog mnemonics — 2026-10-21

Existing English/German `&` mnemonics are unique per native window/menu, including
stock dialog buttons and main-window menu-bar/page combinations. Configuration
actions keep German Alt+A; choosing a configuration file uses Alt+D. Remote and
mount menus continue to supply the same captions to their context menus; tray
submenus retain those captions as well. Command dispatch, fixed shortcuts,
focus order, configuration/credential persistence and mount safety are unchanged.
Only mnemonic placement changes; translated visible wording is preserved.

The focused command in `docs/TESTING.md` passed 1,168 fast tests and 198 selected
native/integration cases, Ruff lint/format, strict Pyright, rclone compatibility
policy, validation/compilation of 582 German messages and Bandit (13 low,
zero medium/high). Native collision tests use the entry point's wx locale for
stock English/German buttons. `git diff --check` passed. Evidence:
`target/mnemonics-check.log`. The uv-cache permission failure in the initial
sandbox attempt required running the gate on the authorized local host.
Full regression/coverage, dependency audit, packaging and physical keyboard/
NVDA/JAWS acceptance were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Generated configuration password display — 2026-10-21

The explicit Generate and show command fills both masked new-password fields and
opens a native, labeled, selectable read-only preview once per generation.
Secure-storage guidance is localized in English/German. Closing with OK/Escape
clears the preview before destruction and restores focus to the masked form.
Another generation shows its new value once; validation/submission never reopen
the preview. The shared dialog covers creation, encryption, rotation and encrypted
export. Configuration/credential persistence, existing-password entry and manual
recovery-password reveal retain their existing behavior. No clipboard writes,
new secret files or credential retrieval are introduced by the preview.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_password_native.py tests/test_config_native.py tests/test_configurations.py
```

Passed 1,168 fast tests in 43.34s and 25 selected native/integration cases in
67.61s, Ruff, strict Pyright, compatibility policy, validation/compilation of
582 German messages and Bandit (13 low, zero medium/high). Native cases cover
OK/Escape, two distinct generations, no repeated preview on validation/submission,
form cancellation, labels, selection, masking, focus and control clearing.
`git diff --check` passed. Evidence: `target/generated-password-check.log`.
The initial sandbox attempt was blocked by uv-cache permissions; completed
checks ran on the authorized local host. Full regression/coverage, dependency
audit, packaging and physical keyboard/NVDA/JAWS checks were not rerun.
Phase 8 remains **Implementation complete — acceptance pending**.

## Recovery-password wording — 2026-10-21

Remove the sentence about screen readers and other people from the recovery
password confirmation in English and German. Explicit confirmation, secure
storage guidance, native selectable display and worker-based credential retrieval
remain unchanged. No source, protection, mount or credential policy changes.
The catalogs were extracted, updated, checked and compiled with 579 messages;
the fuzzy carry-over was corrected before validation.

`uv run --locked python scripts/check.py --quick --tests tests/test_config_native.py`
passed 1,168 fast tests and four native English/German cases, Ruff, strict
Pyright, compatibility policy, catalog validation/compilation and Bandit
(13 low, zero medium/high). `git diff --check` passed. Evidence:
`target/recovery-password-wording-check.log`. After the sandbox uv-cache denial,
catalog update/validation and the quick gate ran on the authorized local host.
Full regression, dependency audit, package and manual NVDA/JAWS checks were not
rerun. Phase 8 remains **Implementation complete — acceptance pending**.

## Configuration password validation — 2026-10-21

The password dialog now validates OK while still modal. Empty passwords or a
mismatched confirmation report the existing localized error, then focus/select
the field needing correction. The dialog remains editable and supports another
submission or cancellation. Valid input alone closes it successfully; password
controls are still cleared before destruction. The shared dialog also covers
new configuration creation, password rotation/export and existing-password entry.
No credential, configuration transaction, source or mount policy changes.

The new native regression failed against the original close/reopen loop, then
all **16 English/German cases** passed with the correction. Cases exercise native
labels/masking, initial/error focus, repeated invalid submissions, correction,
cancel, generated passwords, Enter/Escape and control clearing. Error-box
acknowledgment is injected; the password dialog and native dispatch remain real.
No messages changed; existing English/German translations are reused.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_config_password_native.py tests/test_config_native.py tests/test_configurations.py
```

The final run passed **1,168 fast tests** in 43.48s and **23 selected cases** in
65.88s, Ruff, strict Pyright, compatibility policy, validation/compilation of
**579 German messages** and Bandit (13 low, zero medium/high). `git diff --check`
passed. Evidence: `target/config-password-validation-host-check-final.log`.
The first sandbox gate was blocked by uv cache permissions. The first host run
exposed premature Cancel in the new test driver; it now waits for the requested
native close or fails its deadline, preserving all focus/result assertions.
The final checks ran on the authorized local host. Full regression/coverage,
dependency audit, packaging and physical keyboard/NVDA/JAWS acceptance were not
rerun. Phase 8 remains **Implementation complete — acceptance pending**.

## Support-package removal — 2026-10-21

The user removed support-package export from the product scope. The Tools command,
ZIP exporter, dedicated issue/activity messages and technical report appended to
desktop guidance are removed. The implementation plan, ADR, usage instructions
and current test selection follow the revised scope. English/German catalogs no
longer contain the export messages. Native Activity, installation details and
recovery guidance remain available; no configuration, credential, mount or cache
operation is added or changed.

Rotated-history validation and arbitrary-field rejection remain covered in
`tests/test_activity.py`. English/German native regressions verify the remaining
Tools actions, recovery guidance and focus restoration.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_activity.py tests/test_desktop_native.py tests/test_ui_layout.py
```

Passed **1,168 fast tests** in 43.25s and **16 selected cases** in 11.08s
(overlapping selections), Ruff, strict Pyright, compatibility policy, validation/
compilation of **579 German messages** and Bandit (13 low, zero medium/high).
`git diff --check` passed. Evidence: `target/remove-support-package-host-check.log`.
The initial sandbox attempt failed on uv cache permissions; the completed checks
ran on the authorized local host. Full regression/coverage, dependency audit,
fresh packaging and manual keyboard/NVDA/JAWS checks were not rerun. Phase 8
remains **Implementation complete — acceptance pending**; earlier package/full
results retain their historical scope.

## Exit shortcut — 2026-10-21

Ctrl+Q is registered in the native accelerator table and shown in the
English/German File > Exit application item. It dispatches the existing safe Exit
workflow; close-to-tray does not turn this explicit command into Hide. No mount,
configuration or credential safety checks change. Native controls are retained.

`uv run --locked python scripts/check.py --quick --tests tests/test_desktop_native.py`
passed 1,172 fast tests and both native language cases, including keyboard
dispatch from a text input with close-to-tray enabled. Ruff, Pyright,
586-message catalog validation/compilation, compatibility policy and Bandit passed
(13 low findings, zero medium/high); `git diff --check` passed. Evidence:
`target/exit-shortcut-check-final.log`. Full regression, dependency audit, package
and manual physical-key/NVDA/JAWS checks were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Activity label wording — 2026-10-21

The English/German Activity field label now names recent activity and its entry
order without repeating that the native text control supports selection. The
persistent native label, read-only control and keyboard behavior are preserved;
no security, configuration or mount behavior changes.

`uv run --locked python scripts/check.py --quick --tests tests/test_ui_layout.py`
passed 1,172 fast tests and ten native cases, including English/German Activity
navigation and focus. Ruff, Pyright, 585-message catalog validation/compilation,
compatibility policy and Bandit passed (13 low findings, zero medium/high).
Evidence: `target/activity-label-check.log`. Full regression, dependency audit,
package and manual NVDA/JAWS checks were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Independent mount profile editing — 2026-10-21

The focused correction keeps Edit enabled for a stopped profile during background
mount observation. Its remote read queues behind the current worker; Save retains
the per-profile live-process and retained-run checks. Active/retained profiles,
foreground work and shutdown remain guarded. Another live mount keeps its PID,
filesystem readiness, launch record and configuration bytes while the stopped
profile's edited fields are saved and reread.

Before the fix, the new native menu regression reproduced the disabled Edit item
in both English and German (two failures, six passing negative cases). The final
documented quick command with `tests/test_mount_menu_native.py`,
`tests/test_mount_edit_native.py` and `tests/test_mount_actions_native.py` passed
1,172 fast tests and 104 selected native/integration cases. The real edit matrix
covers all six source/protection pairs and both languages. Ruff, strict Pyright,
585-message catalog validation/compilation, compatibility policy and Bandit passed
(13 low findings, zero medium/high); `git diff --check` passed. Evidence:
`target/mount-independent-edit-check.log`.

No UI strings, controls or source/protection rules changed. Keyboard/context menu
parity and focus are covered automatically; physical keyboard/NVDA/JAWS, package,
full regression and dependency audit were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Automount wording — 2026-10-21

The English/German profile checkbox and Details now say automatic mounting applies
when btClone starts with Windows. The implementation still requires a login launch
and saved startup consent; manually starting btClone does not trigger automount.
The quick gate with `--tests tests/test_desktop_native.py` passed 1,172 fast tests,
both native language cases, Ruff, Pyright, 585-message catalog validation/compilation
and Bandit (13 low findings, zero medium/high). Native controls and German keyboard
mnemonic remain; no settings, mount or security behavior changed. Full regression,
dependency audit, package and manual NVDA/JAWS checks were not rerun. Phase 8 remains
**Implementation complete — acceptance pending**.

## Tray default activation — 2026-10-21

The focused correction routes notification-icon default activation to Show
btClone, alongside the existing double-click and localized menu command.
The documented quick gate with `--tests tests/test_desktop_native.py` passed
1,172 fast tests and both English/German native cases, including hidden-window
restoration, page/focus preservation and shutdown rejection. Ruff, Pyright,
585-message catalog validation/compilation and Bandit passed (13 low findings,
zero medium/high). No strings, source/protection or mount safety behavior changed.
Physical notification-area Enter, NVDA/JAWS, package and full-gate checks were
not rerun. Phase 8 remains **Implementation complete — acceptance pending**.

## Phase 8 implementation — 2026-10-21

The user authorized the next complete phase. Desktop/login integration, selected
automount, native tray/main menu parity, safe explicit Exit, persisted close
behavior, rotated Activity and portable candidate assembly are implemented.
Preferences migration keeps a restricted v1 backup; old mount profiles remain
non-automounting. Interrupted launches always require review. Plaintext retains
its no-keyring/helper contract; sources never redirect at login.
The final quick gate passed 1,172 fast and 113 selected cases; 585 German messages
and static/security checks passed. The full regression returned 2,004 passed,
one SFTP temporary-directory cleanup failure and one native-link skip in 6,925.15s.
Its isolated counterchecks pass with and without coverage; the native cleanup
trigger remains unproven. Coverage validation passed at 95.09%, every required
non-UI module at least 95%. No deletion guard or assertion was relaxed.
The separate audit identified a newly published certifi advisory. A targeted
2026.10.19 lock update, real trust-store regression and HTTPS checks passed;
the corrected environment has no known audited vulnerabilities. The full run
predates that dependency correction; the final quick/package checks include it.
The fresh 1,985-file corrected candidate passed language/catalog/helper probes,
actual both-mode packaged login mounts, restoration, exact payload readback and
safe Exit. Its ZIP and shipped trust store were verified. A clean full gate and
the required packaged manual/real-login/clean-machine release gates remain open.
Status: **Implementation complete — acceptance pending**. No 1.0 acceptance or
Phase 9 start is claimed. See [Phase 8 evidence and checklist](../PHASE8_VALIDATION.md).

## Focused native mount matrix — 2026-10-20

The user-directed test-only change separates English/German form checks from
real mount lifecycles. All six source/protection pairs remain; the assigned
languages also cover every source/language and protection/language pair.
The quick gate passed **1,154 fast and nine selected cases** (one overlapping
selection-contract test); the selected layer took **183.16s**. All 49 lifecycle
assertions remain, including the focus check that failed once in the unchanged
twelve-case baseline and passed in the new selection. Its historical trigger
is unestablished. See [selection and measured evidence](TESTING_THROUGH_2026-11-04.md#focused-native-mount-matrix).
No production, security, accessibility or catalog behavior changed. Full coverage,
dependency audit, package and physical keyboard/NVDA/JAWS acceptance were not
rerun; existing phase acceptance limits remain and Phase 8 is not started.

## Automatic safe configuration refresh — 2026-10-20

The user-directed follow-up automatically attempts read-only reconciliation
before presenting mount configuration conflicts. Safe token renewal and unchanged
mounted semantics are validated through fresh rclone readback and the owned
process's authenticated config read. The launch context, cache, target and retry
budget are preserved. Ordinary starts have one same-source preflight retry;
retained-write review and configuration transactions are never replayed.
Changed authorization grants, mounted options/keys, source/context/protection,
permissions, unverified reads and actual health/write faults remain actionable.
The final-source quick gate passed **1,153 fast and 98 selected cases**
(overlapping counts), including real in-place restoration after a rejected
change without regranting automatic authority. The preceding broader quick gate
passed **1,151 fast and 177 selected cases**, including the full real native
source/protection/language matrix. Two earlier native focus failures passed
unchanged individually and in that repeated matrix; their cause remains
unestablished. Static, 558-message catalog and Bandit checks passed. See
[refresh evidence](../MOUNT_CONFIG_REFRESH_VALIDATION.md). Implementation is complete;
full-gate, package, live Dropbox and physical accessibility acceptance remain
separate and unrun for this focused change. Phase 7 acceptance limits remain;
Phase 8 is not started.

## Actionable mount problems — 2026-10-20

The focused correction adds Mount > Resolve problem, a persistent selected-profile
fault hint and native English/German instructions with routes to existing guarded
workflows. Live configuration changes now explain the safe-stop/review/remount
sequence, including possible ordinary OAuth token refresh. Upload failures explain
the separately confirmed force-stop/cache-retention path when authorization must
change but safe unmount is blocked. No recovery authority, cache safety or source
identity rule is changed. See [diagnosis and checks](../MOUNT_ACTIONS_VALIDATION.md).
The final-source quick gate passed **1,097 fast and 141 selected cases**
(overlapping counts), with static, 558-message catalog and Bandit checks green.
The prior broader selection also passed all 141 cases, including the real native
source/protection/language matrix and Phase 7 consent. The final follow-up covers
main/context focus routing, stale selection and two repeated real mount cases.
Full-gate, package/manual and physical screen-reader checks are separate and
unrun for this correction. Phase 7 retains its existing acceptance limits;
Phase 8 is not started.

## Saved automatic recovery preference — 2026-10-20

The user's approved revision makes automatic recovery a durable per-profile
setting, editable while unmounted and applied to regular mounts or confirmed
resumes. Current-run authority remains distinct; saving a preference never starts
a stopped mount or permits unreviewed replay after manager restart. Five-attempt
accounting, cache/process ownership and maintenance safeguards remain in place.
Native English/German controls and status explain both saved and effective state.
The final quick gate passed 989 fast cases and 234 selected cases (overlapping
counts), including all six real reviewed-restart cases, native partial-save
readback and checkbox save/reopen/cancel. Static, 535-message catalog and Bandit
checks passed. The unchanged full gate returned **1,757 passed, one SFTP cleanup
failure, one native-link skip in 6,601.69s**. All changed mount/recovery cases
passed. The SFTP case passes unchanged in isolation with and without coverage;
its native directory-cleanup trigger remains unproven and is not concealed by
weakened checks. Separate coverage validation passed (94.94% overall, every
required non-UI module >=95%) and dependency audit found no known vulnerabilities.
Implementation is complete; acceptance remains pending a clean full gate and
the separate new manual/package checks. No unconditional Phase 8 readiness is
claimed.
Current verification is recorded in the
[preference evidence](../MOUNT_RECOVERY_PREFERENCE_VALIDATION.md). The user's earlier
green NVDA/acceptance report remains historical; new manual/package acceptance of
this UI revision is separate. Phase 8 is not started.

## Phase 7 readiness recovery correction — 2026-10-20

The user reports green Phase 7 NVDA and acceptance tests. A subsequent code audit
found missing bounded health checks when RC responded but the filesystem was not
ready. The correction now reports the existing verification fault and clears
stored health faults only after verified readiness. It preserves the owned live
process, cache and retained launch; no automatic live restart is introduced.
All 15 new readiness cases passed, including six real source/protection cases
with exact retained-payload verification. The final quick gate passed 957 fast
cases and 70 focused recovery/workload cases (overlapping counts), plus static,
531-message catalog and security checks. The unchanged full gate passed with
**1,712 passed, one native-link skip in 6,197.69s (1:43:17)**; whole-source coverage
is **7,680/8,091 (94.92%)**, with every required non-UI module >=95%. Static,
catalog, Bandit (zero medium/high) and dependency-audit checks passed. See
[readiness evidence](../MOUNT_READINESS_VALIDATION.md). Phase 7 implementation is
complete and the audit's readiness blocker is corrected. The user's earlier
manual acceptance is retained; new package/manual checks of this correction were
not run. Historical dated acceptance statements below retain their original
scope. Phase 8 is not started.

## Mount status wording corrected — 2026-10-20

Inactive profiles without live counters, including retained profiles after a
manager restart, now explain that upload status is checked when mounting. Live
uncertainty uses plain English/German safe-unmount wording. Measured counters,
stop/recovery safeguards, retained data and native focus remain unchanged.

`uv run --locked python scripts/check.py --quick --tests tests/test_mount_status.py`
passed: 948 fast tests and 35 focused cases (overlapping counts), including real
native cache-handle checks and English/German table/Details/focus verification.
Ruff, Pyright, rclone policy, 531-message catalog validation/compilation and Bandit
(zero medium/high) passed. Catalog extract/update/check/compile also ran explicitly.
The full gate, package and manual NVDA/JAWS checks were not rerun for this focused
change. Phase 7 acceptance remains pending as recorded below; Phase 8 is not started.

## Phase 7 implementation complete; acceptance pending — 2026-10-19

The user reports that acceptance tests passed and authorizes the next phase.
Phase 6 is accepted under that user-confirmed scope; historical pending statements
and dated automated evidence below remain historical. Phase 7 implements desired/
actual supervision, persistent bounded retries, explicit enable/pause/reset,
conservative restart reconciliation, measured cache-space faults, executable
revalidation and coordinated protection/password changes with optional fresh-mode
restart. Phase 8 is not started. Current verification and remaining new manual
acceptance are tracked in [Phase 7 evidence](../PHASE7_VALIDATION.md) and
[ADR 0007](../adr/0007-mount-resilience.md).

The unchanged final full gate passed: **1,687 passed, one privileged-link skip in
6,463.05s**, whole-source coverage **7,678/8,089 (94.92%)**, all required non-UI
modules at least 95%. Static checks, 530-message German catalogs, Bandit (zero
medium/high) and dependency audit passed. The fresh final-source onedir package
passed normal/catalog-recovery starts and real plaintext/encrypted helper/config
probes. New manual screen-reader, packaged-mount, reboot/suspend and disposable
full-cache-volume acceptance remains pending; those checks are not implied by
the automated results.

## Full quality gate follow-up passed — 2026-10-18

Native F2 input/modal targeting, mount fixture readbacks and the shared
setup/reauthorization fixture have been corrected. Production code, dependencies
and UI strings are unchanged. Strict native focus, source/protection, cancellation,
external-write and explicit-Save assertions remain enabled. See the
[current run evidence](../FULL_GATE_VALIDATION_2026-10-18.md).

Targeted verification passed 32 mount/F2 cases, 58 shared-fixture cases and the
final quick gate (858 fast tests, both historical SFTP cleanup cases, Ruff,
Pyright, policy, 515-message catalogs and Bandit without medium/high findings).
Counts overlap. The final unchanged full gate passed with exit 0: **1,564 passed,
one privileged-link skip in 5,801.52s (1:36:41)**. Fresh full-source coverage is
**7,350/7,764 lines (94.67%)**, every required non-UI module at least 95%. Ruff,
Pyright, rclone policy, 515-message catalogs, Bandit (zero medium/high; 12 low)
and dependency audit (no known vulnerabilities) passed. The native-link skip is
Windows error 1314; its acceptance is not established. Both historical SFTP
cleanup cases passed; the original native cause remains unproven.

The failed full attempts remain historical evidence, superseded by this complete
fresh run. Phase 6 acceptance remains pending for dedicated SFTP mount proof,
fresh current package/Explorer and separately recorded manual/release evidence.
The user's green NVDA report remains recorded. No Phase 7 work is introduced.

## Historical exceptional mount-start UI correction — 2026-10-18

Audit A2, the third user-facing finding, is corrected: exceptions clear the start
flag, retain the original sanitized error and force an idle worker readback even
without an active process. Actions stay disabled until measured rows arrive;
retained recovery and still-owned processes get their appropriate actions.
Cache/run data, process ownership and exact configuration-before-error delivery
are preserved. See [focused verification](../MOUNT_START_FAILURE_VALIDATION.md).

The final native matrix passed 20 cases (194.06s): all 12 new start-failure cases
and eight Activity cases in both languages/protection modes. Two earlier broad
attempts each had one focus assertion failure; both drivers now verify initial
focus after native page-switch delivery and retain exact final focus assertions
with sanitized diagnostics. The exact historical Win32 trigger remains unproven.

The final bounded quick gate passed 858 fast tests (32.98s) and 85 selected
callback/launch/configuration/menu/Activity tests (20.70s), Ruff lint/format,
strict Pyright, rclone policy, 515-message German catalogs and Bandit (zero
medium/high). Counts overlap with other commands; the 20 real native cases above
were run separately after the last test-driver change.

All three reproduced Phase 6 audit defects now have focused corrections. Phase 6
acceptance remains pending for the current full gate and separately recorded
backend/package/manual gaps. This does not implement Phase 7.

## Historical background mount Activity correction — 2026-10-18

Audit A1, the second user-facing finding, is corrected: background process exit,
RC/readiness degradation and failed-upload observations persist sanitized Activity
entries once per profile/fault transition. Verified healthy checks after a fault
are recorded; unchanged polls preserve Activity selection without new entries.
Log-write failures retain measured rows and bounded retries, including after the
last process exits. Cache/run recovery data is preserved. See
[focused verification and limits](../MOUNT_ACTIVITY_VALIDATION.md).

Verification passed: 852 fast tests and 66 selected Activity/menu/configuration
delivery tests in the final quick gate; 16 dedicated fault/coalescing regressions,
including eight real native mount cases across protection modes/languages and
log-write failures. Counts overlap. Ruff lint/format, strict Pyright, rclone policy,
515-message German catalogs and Bandit (zero medium/high) passed. The initial
eight new recovery-test failures were diagnosed and corrected; their logs and
the 110 other passing selected tests are retained in the focused evidence.

Phase 6 remains **Implementation gaps found — acceptance pending** for A2
(exceptional-start GUI state) and the separately recorded full-gate/package/manual
gaps. This correction does not implement Phase 7.

## Historical user-directed rclone recovery/update policy — 2026-10-18

Remove the historical definition/token/executable fingerprint gate and the
missing-history gate for old launch records. Schema-v1/v2 profiles and runs use
the regular confirmed recovery flow. Rclone processes current backend settings;
a supported revalidated executable update does not invalidate recovery.
Actual cache locations, queued writes and native handles still govern safe stop.
Affected manager renames remain blocked while retained runs exist. See
[current verification](../MOUNT_RCLONE_UPDATE_VALIDATION.md).

Verification passed: 844 fast tests, 48 selected real/native restart/error/delivery
tests, Ruff lint/format, strict Pyright, policy, 512-message German catalogs and
Bandit (zero medium/high). Ten additional real recovery tests passed, including
four in-place rclone 1.75.1 -> 1.75.2 updates across schema-v1/v2 and both protection
modes with exact backend payload verification. Counts overlap across commands.

Phase 6 remains **Implementation gaps found — acceptance pending** for A1/A2
and the separate full-gate/package/manual gaps. This does not implement Phase 7
automatic retry/adoption/reboot reconciliation.

## Historical retained mount cache identity correction — 2026-10-18

The first user-facing audit finding (A3) is corrected: retained runs bind to the
original launch inputs and rclone-reported inner cache paths. Affected direct or
dependent renames are blocked until a clean recovery; changed or unverified
legacy identities preserve data and remain blocked. Schema-v1 profiles/runs are
preserved without fabricated history. See
[focused verification and conservative recovery limits](../MOUNT_RECOVERY_IDENTITY_VALIDATION.md).

Verification passed: final quick gate with 854 fast tests, Ruff lint/format,
strict Pyright, policy, 512-message German catalogs and Bandit (zero medium/high).
The broader quick gate passed 144 selected real/native tests (25:28), including
source/protection restart matrices, WebDAV/Crypt, VFS modes, English/German
recovery/error presentation and nested-wrapper compatibility. Dedicated recovery
and final boundary runs passed 48 and 43 tests respectively (overlapping counts).

Phase 6 remains **Implementation gaps found — acceptance pending** because A1
(background-failure Activity) and A2 (exceptional-start GUI state) remain open.
The earlier full-gate/package/manual gaps below are not closed by this focused fix.

## Historical Phase 6 audit and user-confirmed NVDA — 2026-10-18

The user reports that current NVDA tests are green. This supersedes earlier
pending-NVDA statements for the current workflow; separate JAWS, scaling/high
contrast, clean-machine and packaged-mount evidence is not inferred.

At audit time, Phase 6 was **Implementation gaps found — acceptance pending**. The audit
reproduced a data-safety blocker: renaming an interrupted remote can leave retained
writes in an old inner cache namespace while resume/stop incorrectly clear recovery.
It also reproduced missing durable Activity events for background mount failures
and stale start/row state after exceptional launches. The main real mount, VFS,
profile, source/protection, stop and manual-resume implementations are present.
The older Phase 6 table row is corrected below; Phase 7 remains unimplemented.
See [requirement mapping, findings and current verification](../PHASE6_AUDIT_2026-10-18.md).
Production behavior is unchanged by this audit.

The historical full gate recorded by the audit was **not green**: 1,483 passed, two failed, one skipped
(79:51). F2 native-key simulation times out again in isolation; a guarded focus
probe finds no owned foreground frame and a Button rather than list focus.
The SFTP snapshot-directory cleanup failure passed its isolated repeat, with
its original native cause unresolved. The audit's separately validated coverage is
94.56% overall and at least 95% per required non-UI module. Ruff, Pyright,
policy/511-message catalogs, Bandit (zero medium/high) and dependency audit passed.
The [full-gate follow-up](../FULL_GATE_VALIDATION_2026-10-18.md) records subsequent
test-driver corrections and verification; this audit snapshot is retained as history.

## Remote-list notes removal — 2026-10-17

Remove the repetitive Notes column from the English/German remote list and
update the translation catalogs. Native actions and service safeguards are
unchanged. See [focused layout evidence](../UI_LAYOUT.md#remote-list-without-repetitive-notes-2026-10-17)
for verification and unrun manual/package checks. Phase acceptance is unchanged.

## Omit completed advanced-round questions — 2026-10-17

The selected rclone receives its native ephemeral `config_fs_advanced=false`
answer when every visible/applicable advanced field has a submitted form value
or a successfully accepted continuation answer. This omits both an empty editing
round and its final repeat question. Missing private/required fields remain open;
hidden/inactive fields do not open a round. Provider selection and retry handling
remain conservative. No private answer-value cache is added. Existing form
answers, Crypt consent, candidate-only preparation, explicit Save, source/revision
and protection checks remain intact. Native controls and catalogs are unchanged.
This supersedes the explicit-reopening behavior recorded below. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification with CPython 3.15.0, wxPython 4.3.2 and external rclone 1.75.2:

- `uv run --locked pytest -x -vv --no-cov -o faulthandler_timeout=45
  tests/test_remote_advanced_completion.py
  'tests/test_remote_question_defaults_native.py::test_real_crypt_completed_advanced_fields_skip_the_round_question[False-explicit_path-plaintext]'`
  passed **17 focused cases** (10.06s).
- `uv run --locked python scripts/check.py --quick --tests
  tests/test_remote_question_defaults_native.py tests/test_remote_setup_native.py
  tests/test_phase5_password_steps.py
  tests/test_crypt_boolean_safety.py::test_real_crypt_continuation_accepts_confirmed_risky_options`
  passed Ruff lint/format, strict Pyright, rclone policy, validation/compilation
  of 513 German messages, **811 fast tests** (32.05s) and **42 selected
  native/integration tests** (430.22s). The run set
  `PYTEST_ADDOPTS='-vv -o faulthandler_timeout=45'` for progress/diagnostics.
  Cases cover all source/protection modes, unchanged/changed form settings,
  missing private inputs, Back/recollection, cancellation, explicit Save and
  unrelated definitions. Partial Crypt rounds finish without a repeat question
  in both protection modes; real OAuth and FTP password continuations remain
  functional. Persisted definitions exclude the ephemeral answer.
- Bandit found no medium/high issues. The two test files with added persistence
  assertions also passed final targeted Ruff lint/format checks.
- `git diff --check` passed. The sandbox refused uv interpreter-cache access;
  the completed checks ran on the host. Evidence:
  `target/advanced-completion-focused-host.log` and
  `target/advanced-completion-check-final-host.log`.

Full coverage/dependency audit, fresh packaging, manual keyboard/NVDA/JAWS,
scaling/high contrast and live-account acceptance were not rerun.

## Open advanced fields after an explicit Yes — 2026-10-17

Correct the form-default reuse regression below: `config_fs_advanced = true`
previously skipped every supplied advanced option and immediately returned to
the same question. Explicit Yes now releases those answer overrides using the
selected rclone's `Advanced` metadata, for the remaining draft lifetime. Rclone
opens the fields with current candidate defaults; continuation edits survive
subsequent questions and rounds. No finishes advanced editing. Basic form answers,
Crypt consent, candidate-only preparation, explicit Save, revision/source and
protection checks remain in place. Back/Cancel discard the draft state. Native
controls, labels and English/German catalogs are unchanged. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: the new real-rclone/native regression failed before the fix with
`Yes skipped every advanced field` (1 failed, 15 deselected, 8.39s).

`uv run --locked python scripts/check.py --quick --tests
tests/test_remote_question_defaults_native.py tests/test_remote_assistant.py
tests/test_remote_setup_native.py tests/test_phase5_password_steps.py
tests/test_crypt_boolean_safety.py` passed Ruff lint/format, strict Pyright,
rclone policy, validation/compilation of 513 German messages, all **795 fast
tests** (31.30s) and **70 selected native/integration tests** (850.37s).
The selected cases cover real Crypt Yes/No rounds, current defaults and persisted
continuation edits across all source/protection modes, English/German native
choice/Next dispatch, Back/recollection, mid-question cancellation, explicit Save,
unrelated-definition preservation, OAuth continuations and real FTP/Crypt password
behavior. Bandit found no medium/high issues; `git diff --check` passed. Sandbox
uv interpreter-cache access failed, so the completed run used the host. Evidence:
`target/crypt-advanced-before-host.log` and `target/crypt-advanced-check-host.log`.

Full coverage/dependency audit, fresh packaging, manual keyboard/NVDA/JAWS,
scaling/high contrast and live-account acceptance were not rerun.

## Reuse accepted form defaults in provider questions — 2026-10-17

New-remote forms with additional provider questions now pass applicable values,
including unchanged defaults and optional empty values, as rclone's native answer
overrides. Rclone reuses them across repeated advanced rounds without a Crypt or
option skip list. Use default resolves through metadata; deliberately cleared
text fields retain their meaning. Blank private/required inputs remain available
for questions. Hidden/inactive options are excluded. Ordinary creation and edits
retain their changed-values-only behavior. Accepted defaults may be explicitly
stored in new definitions; see ADR 0004. Candidate-only preparation, Crypt consent,
Back/Cancel, explicit Save, source/revision/protection checks and credential
delivery are retained. No native controls or messages changed. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification with CPython 3.15.0, wxPython 4.3.2 and external rclone 1.75.2:

- `uv run --locked python scripts/check.py --quick` passed Ruff lint/format,
  strict Pyright, rclone policy, validation/compilation of 513 German messages,
  **795 fast tests** (34.09s) and Bandit (no medium/high findings).
- `uv run --locked pytest -x -vv --no-cov -o faulthandler_timeout=45
  tests/test_remote_question_defaults_native.py` passed its initial **14 cases**
  (249.69s): generic English/German forms and real Crypt changed/default settings
  across every source/protection combination, repeated advanced rounds, Back,
  recollection, explicit Save and preservation of unrelated definitions.
- `uv run --locked pytest -x -vv --no-cov -o faulthandler_timeout=45
  tests/test_remote_question_defaults_native.py tests/test_remote_assistant.py
  tests/test_remote_setup_native.py -k
  'not test_real_crypt_questions_keep_form_values_without_repeating_them'`
  passed **38 cases** (173.08s), including added real local OAuth continuations
  with additional questions in both protection modes, navigation/focus,
  cancellation, external writes, expiry, retries and secret-safe errors.
- After distinguishing cleared text from Use default,
  `uv run --locked pytest -q --no-cov
  tests/test_remote_question_defaults_native.py -k collects` passed both final
  English/German regressions (0.70s); the final quick check above also passed.
- `uv run --locked pytest -q --no-cov tests/test_phase5_password_steps.py
  tests/test_crypt_boolean_safety.py` passed **16 real integration cases**
  (344.60s), including FTP authentication, Crypt content, imported Boolean
  spellings, risky settings/consent and failed password encoding.
- `git diff --check` passed. Sandbox uv-cache access failed; the complete checks
  above ran successfully on the host. Logs: `target/remote-question-defaults-quick-final.log`,
  `target/remote-question-defaults-native-host.log`,
  `target/remote-question-defaults-assistant.log`,
  `target/remote-question-defaults-cleared-inputs.log` and
  `target/remote-question-defaults-integration.log`.

Full coverage/dependency audit, fresh packaging, manual keyboard/NVDA/JAWS,
scaling/high contrast and live-account acceptance were not rerun.

## Unmount-first context menus — 2026-10-17

Active mount context menus now place Unmount before Edit and Remove, matching
the existing Mount-first order for stopped profiles. Native English/German
captions, action availability, mouse/keyboard targeting and focus restoration
are retained. No service, persistence, credential or safety-policy changes are
introduced. Phase 6 remains **Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_menu_native.py tests/test_mount_native.py` passed Ruff lint/format,
strict Pyright, rclone policy, validation/compilation of 513 German messages,
all **795 fast tests** (32.62s) and **52 native tests** (317.35s). Native cases
cover both languages, runtime availability, mouse/keyboard ordering and real
fixture mounts across source/protection modes. Bandit found no medium/high
issues; `git diff --check` passed. The initial sandbox attempt failed on uv's
interpreter cache; the complete rerun outside the sandbox passed. Evidence:
`target/mount-unmount-menu-order-check-host.log`. Manual NVDA/JAWS, scaling/high
contrast, fresh packaging, full coverage and dependency audit were not rerun.

## Selection-aware context-menu additions — 2026-10-17

Mount context menus place Mount before Edit and Remove whenever mounting is
available. Both mount and remote context menus omit Add while a profile or
remote is selected. Empty-space invocation clears selection and retains Add
under its existing availability rules. Main-menu Add entries and shortcuts
remain present regardless of selection. Existing native mouse/keyboard targeting,
focus restoration, action guards and English/German captions are retained;
no new catalog messages or service/security changes are needed. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_menu_native.py tests/test_remote_menu_native.py
tests/test_mount_native.py tests/test_remote_native.py` passed Ruff lint/format,
strict Pyright, rclone policy, validation/compilation of 513 German messages
and all 795 fast tests (33.47s). Its native stage produced no observable progress
and was interrupted; this is not a clean combined quick-gate pass. The verbose
native rerun, `uv run --locked pytest -vv --no-cov -o faulthandler_timeout=45
tests/test_mount_menu_native.py tests/test_remote_menu_native.py
tests/test_mount_native.py tests/test_remote_native.py`, passed all **78 tests
in 440.49s**, including both languages, mouse/keyboard invocation, main-menu
retention and real mount/remote workflows across the applicable source and
protection modes. `uv run --locked bandit -r src -ll` passed with no medium/high
findings; `git diff --check` passed. Sandbox uv-cache access failed, so these
checks required host execution. Logs: `target/context-menu-selection-check.log`,
`target/context-menu-selection-check-host.log`,
`target/context-menu-selection-native.log` and
`target/context-menu-selection-bandit-host.log`. Manual keyboard, NVDA/JAWS,
scaling/high contrast, fresh packaging, full coverage and dependency audit were
not rerun.

## Mounts-tab menu actions — 2026-10-17

The Mounts tab no longer contains the redundant Add mount, Mount, Unmount,
Details and Cancel start button row. The existing main menu and native context
menu retain these actions, shared handlers and availability checks. Removing the
buttons also removes their tab stops. Enter, Ctrl+M and keyboard-opened context
menus remain available. No service, persistence, credential or safety-policy
changes are introduced. Babel catalogs remove the unused button-only message;
the English/German menu labels are retained. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_menu_native.py tests/test_mount_native.py
tests/test_mount_restart_native.py` passed Ruff lint/format, strict Pyright,
rclone policy, 513-message German catalog validation/compilation and all 795 fast
tests (32.21s). The first native stage stopped making observable progress and was
interrupted; it is not counted as a clean combined quick-gate pass. An isolated
menu rerun found two focus assertions in the new main-menu cancellation test:
the fixture had not focused the Mounts list before dispatch. Explicitly focusing
the list corrects the test setup without changing production behavior.

The final repeat, `uv run --locked pytest -vv --no-cov
-o faulthandler_timeout=45 tests/test_mount_menu_native.py
tests/test_mount_native.py tests/test_mount_restart_native.py`, passed all
**54 native cases in 368.94s**, including menu cancellation in both languages,
real fixture mounts in all source/protection modes, selection/focus and explicit
resume of retained profiles. Separately,
`uv run --locked ruff check .`, `uv run --locked ruff format --check .`,
`uv run --locked bandit -r src -ll` (no medium/high issues) and `git diff --check`
passed. Sandbox uv-cache access failures required running the checks outside the
sandbox. Logs: `target/mount-tab-buttons-check.log`,
`target/mount-tab-buttons-menu.log`, `target/mount-tab-buttons-native.log` and
`target/mount-tab-buttons-bandit.log`. Manual keyboard, NVDA/JAWS, scaling/high
contrast, fresh packaging, full coverage and dependency audit were not rerun.

## Remote context-menu shortcut labels — 2026-10-17

Remote context menus now retain the full translated native menu captions,
including F2 for renaming and the existing Ctrl+N/Ctrl+E shortcuts. Right-click
and keyboard-opened menus show the same shortcuts as the main menu. The existing
English/German native menu regression now compares complete captions as well as
enabled states and action dispatch. No new messages, controls or service/security
changes are introduced. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_menu_native.py` passed Ruff lint/format, strict Pyright and
policy/catalog validation/compilation (514 German messages). The first run stopped
at an unrelated Hypothesis timing failure in `test_short_pe_rejected` (794 passed,
one failed); the unchanged repeat passed all 795 fast tests. Its native stage
passed 19 cases but timed out waiting for the simulated F2 keypress in
`test_f2_rename_respects_action_and_editor_state[writable-en]`. Repeating
`uv run --locked pytest -q --no-cov tests/test_remote_menu_native.py` reproduced
that same timeout (19 passed, one failed); it remains unresolved, and the combined
quick gate is not a clean pass. The directly affected six English/German menu
cases passed separately with `uv run --locked pytest -q --no-cov
tests/test_remote_menu_native.py::test_concise_remote_menus`. Separately,
`uv run --locked bandit -r src -ll` found no medium/high issues, and
`git diff --check` passed. Evidence: `target/remote-context-shortcuts-check.log`,
`target/remote-context-shortcuts-rerun.log`,
`target/remote-context-shortcuts-native-rerun.log`,
`target/remote-context-shortcuts-menus.log` and
`target/remote-context-shortcuts-bandit.log`. Manual NVDA/JAWS, scaling/high
contrast, fresh packaging, full coverage and dependency audit were not rerun.

## F2 remote renaming — 2026-10-17

F2 opens the existing prefilled rename dialog for the selected remote. The native
menu accelerator and Remotes keyboard handler share the guarded rename workflow;
read-only/unavailable configurations, missing selection and busy/closing state
remain blocked. Native text editors retain their keys. English/German menu
captions and context help include F2, with refreshed Babel catalogs and compiled
resources. No persistence, credential, dependency-review or transaction policy
changes are introduced. This is a focused keyboard enhancement; Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_menu_native.py tests/test_remote_native.py` passed Ruff
lint/format, strict Pyright, policy/catalog validation and compilation (514 German
messages), 795 fast tests and 26 selected native tests. The native tests include
English/German menu/context parity, a simulated native F2 keypress, action/editor
guards, cancelled renames without writes and real-rclone F2 renames preserving
UUID identity in both protection modes. Bandit found no medium/high issues;
`git diff --check` passed. Evidence: `target/remote-f2-check.log`. The initial
sandboxed API probe could not persist uv's interpreter cache; the repeated API
probe and the complete quick check passed outside that sandbox restriction.
Manual keyboard/NVDA/JAWS, scaling/high contrast, fresh packaging, full coverage
and dependency audit are not part of this focused run and remain unverified.

## Prefilled remote rename — 2026-10-17

The native rename dialog now starts with the selected remote's current name in
its editable text field. Accepting uses the edited value; cancelling after editing
performs no configuration write. Duplication still starts with an empty name.
Existing English/German labels, native controls, dependency review and write
safeguards are retained; no new translation strings are needed. Regression
coverage checks the real native field and committed rename in both languages and
both protection modes. This is a focused correction; Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_native.py` passed Ruff lint/format, strict Pyright, policy/catalog
validation and compilation (514 German messages), and 795 fast tests. Five of six
native cases passed; the encrypted English workflow confirmed the rename but
failed a later existing `wx.Window.FindFocus()` assertion after context-menu reload.
The unchanged case passed in isolation with `uv run --locked pytest -q --no-cov
'tests/test_remote_native.py::test_native_real_remote_workflows[encrypted-en]'`
(35.88 seconds). `uv run --locked bandit -r src -ll` found no medium/high issues;
`git diff --check` passed. The combined run is not recorded as a clean pass because
of that focus failure. Evidence: `target/remote-rename-prefill-check.log` and
`target/remote-rename-prefill-rerun.log`. An earlier test attempt incorrectly
skipped native value transfer in its injected OK response; the test now invokes
the same validator transfer as the real dialog. Production focus checks and
rename safeguards were not weakened. Manual keyboard/NVDA/JAWS, scaling/high
contrast, fresh packaging, full coverage and dependency audit were not rerun.

## Routine remote action confirmations — 2026-10-17

Duplicate and rename now update the selected configuration without the redundant
configuration-file confirmation, including after a dependent-graph rename review.
The unused remote consent forwarding method is removed. Name-dialog cancellation,
definition removal, Crypt duplication and dependent-graph confirmations remain
effective. The audit found no generic configuration-write prompt in mount actions;
their profile-removal, safe-stop/remount, recovery, force-stop and exit confirmations
remain. Source/remote identity, revisions, same-mode backups, writer-conflict and
recovery safeguards are unchanged. The obsolete English/German caption is removed
from active catalogs; native labels and keyboard behavior are retained. This is
a focused correction; Phase 6 remains
**Implementation complete — acceptance pending**.

Verification command: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_native.py tests/test_phase5_native.py tests/test_remotes.py
tests/test_remote_setup_native.py tests/test_remote_reauthorization_native.py`.
Passed Ruff lint/format, strict Pyright, policy/catalog validation and compilation
(514 German messages), 795 fast tests and 52 selected integration/native tests
(661.40 seconds). The native cases cover English/German, both protection modes,
ordinary duplicate/rename without generic consent, cancelled name/removal dialogs,
Crypt-duplication refusal/acceptance, dependent-rename refusal/acceptance and
dependency-blocked deletion. Real CRUD covers all six source/protection
combinations; shared-assistant regressions retain explicit Save and conflict
handling. Bandit reported no medium/high issues; `git diff --check` passed.
Evidence: `target/remote-action-confirmations-check.log`. The first sandboxed
attempt could not persist uv's interpreter cache; the repeated run passed in the
normal Windows test environment. Full coverage/dependency audit, fresh packaging
and manual keyboard/NVDA/JAWS/scaling/high-contrast acceptance were not rerun.

## Shared reauthorization assistant — 2026-10-17

Reauthorization now uses the native creation/editing assistant, without another
configuration-file confirmation or a separate continuation/browser dialog. The
explicit action answers rclone's initial non-retry boolean token-renewal question;
other provider choices and retries remain interactive. Next starts browser sign-in
according to the existing preference, and explicit Save publishes the validated
draft. Back and cancellation discard it. Source/config/remote identity, protection,
unknown fields, same-mode backups, external-writer checks and recovery journals
remain enforced. Unsupported providers fail before the form opens. English/German
native controls, labels and focus handling are reused; catalogs are regenerated
and compiled. This is a focused correction; Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_reauthorization_native.py tests/test_remote_setup_native.py
tests/test_phase5_native.py tests/test_phase5_oauth.py tests/test_remote_drafts.py
tests/test_remote_setup_cancel.py` passed Ruff lint/format, strict Pyright,
policy/catalog validation and compilation (515 German messages), 795 fast tests
and 74 selected integration/native tests (756.59 seconds), using CPython 3.15.0,
wxPython 4.3.2 and external rclone 1.75.2. Bandit found no medium/high issues;
`git diff --check` passed. New native cases exercise all six source/protection
combinations, both languages, actual token exchange, changed settings and UUID/
unknown-field preservation, plus browser/review cancellation, Back/retry,
unsupported providers and independent-write rejection with retained recovery.
The first targeted run had 19 passes and two failures because the new test
incorrectly expected the journal to be removed after a commit-time external
conflict. Corrected assertions require retained commit intent, candidate and
protection; production recovery checks were not changed. Full coverage/audit,
fresh packaging, live-provider and manual keyboard/NVDA/JAWS/scaling/high-contrast
acceptance were not rerun for this focused correction.

## Consistent removal terminology — 2026-10-17

Remote and mount actions now share Remove/Entfernen in their native main/context
menus. Definition/profile confirmations, remote keyboard help and dependency/
recovery guidance use the same terminology in English and German. Mnemonics,
shortcuts, confirmation behavior and all security/cache safeguards are retained.
Phase 6 remains **Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_menu_native.py tests/test_mount_menu_native.py
tests/test_remote_native.py` passed Ruff lint/format, strict Pyright, policy/
catalog validation and compilation (516 German messages), 787 fast tests and
44 selected native cases (131.61 seconds). Cases cover exact English/German
main/context captions, parity between remote/mount removal actions, enablement
and real remote workflows in both protection modes, including cancellation and
single confirmation. Bandit reported no medium/high findings;
`git diff --check` passed. Manual keyboard/NVDA/JAWS, scaling/high contrast,
packaging, full coverage and dependency audit were not rerun for this text change.

## Concise remote menu captions — 2026-10-17

Singular remote actions now use Add, Edit, Test, Authorize again, Duplicate,
Rename, Delete and Details in the shared native main/context menus, with
equivalent concise German translations. Plural dependent-remotes and reload
captions, mnemonics and shortcuts are retained. Only presentation changes;
handlers, enablement, confirmations and security boundaries are unchanged.
Phase 6 remains **Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_menu_native.py` passed Ruff lint/format, strict Pyright,
policy/catalog validation and compilation (517 German messages), 787 fast tests
and six native menu cases. The native cases assert exact English/German labels,
main/context parity, mouse/keyboard context targeting, enabled/read-only/unavailable
states and context action dispatch. Bandit reported no medium/high findings;
`git diff --check` passed. Manual keyboard/NVDA/JAWS, scaling/high contrast,
packaging, full coverage and dependency audit were not rerun for this text change.

## Consistent German mount action — 2026-10-17

The German mount action now reads Einhängen in the main menu, context menus
and mount button, with the existing native mnemonic. Related mounting guidance
uses the same verb. English source strings and mount behavior are unchanged.
Phase 6 remains **Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_menu_native.py tests/test_mount_native.py` passed Ruff lint/format,
strict Pyright, policy/catalog validation and compilation (518 German messages),
787 fast tests and 44 selected native cases (295.39 seconds), including the
twelve real mount/source/protection/language cases. Native assertions check the
exact English/German captions in the main menu, context menu and mount button.
Bandit reported no medium/high findings; `git diff --check` passed. Manual
keyboard/NVDA/JAWS, scaling/high contrast, packaging, full coverage and dependency
audit were not rerun for this translation change.

## Concise mount menu captions — 2026-10-17

Mount context and main menus share concise Edit/Remove captions, translated as
Bearbeiten/Entfernen in German. Native mnemonics and dialog ellipses are retained.
Only captions change; handlers, enablement, confirmations, source/protection and
cache-safety boundaries remain unchanged. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_menu_native.py` passed Ruff lint/format, strict Pyright,
policy/catalog validation and compilation (518 German messages), 787 fast tests,
32 native menu cases and Bandit (no medium/high findings). Native cases assert
the exact English/German captions in both menus across available and disabled
states. `git diff --check` passed. Manual keyboard/NVDA/JAWS, scaling/high contrast,
packaging, full coverage and dependency audit were not rerun for this text change.

## State-aware mount context menus — 2026-10-17

Mount context menus now omit unavailable runtime actions using the existing
menu/button enablement policy. Cancel start appears only during startup;
stop/remount/force require an owned process, while Explorer and directory refresh
retain their readiness/control requirements. Edit, Delete and Details stay
visible with unchanged restrictions, including disabled editing/deletion of
active or uncertain profiles. Mouse, Shift+F10 and Menu-key targeting share the
same native menu. No service, credential, source/protection or cache-safety
boundary changes; existing English/German captions are reused without new
catalog entries. Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_menu_native.py tests/test_mount_native.py
tests/test_mount_status.py tests/test_mount_boundaries.py` passed Ruff lint/format,
strict Pyright, policy/catalog checks and compilation (518 messages), 787 fast
tests and 117 selected tests (291.16 seconds), including 32 new native menu cases
and the twelve real mount/source/protection/language cases. Bandit reported no
medium/high findings; `git diff --check` passed. The first selected run had
105 passes and twelve failures because its new test expectation incorrectly
required directory refresh even when the measured RC flag was false. The final
run checks that prerequisite without changing production enablement rules.
Manual keyboard/NVDA/JAWS, scaling/high contrast, packaged-build, full coverage
and dependency-audit acceptance were not rerun.

## Plain-language stop confirmations — 2026-10-17

Simplify the English/German unmount, force-stop and exit confirmations. Ask users
to save changes and close affected files/programs, then explain the action and
why unfinished or uncertain uploads keep the mount/application active. Keep the
forced-stop data-loss warning and retained-cache recovery information. Native
dialogs and their default refusal, stop predicates and recovery behavior are
unchanged. Only presentation and localization change; Phase 6 remains
**Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_native.py tests/test_mount_status.py tests/test_mount_boundaries.py`
passed Ruff, strict Pyright, policy/catalog validation and compilation (518
messages), and all 787 fast tests. The additional selection had 83 passes and two
failures in `test_native_mount_profile_worker_and_exit`: the default/plaintext/en
case failed its focus assertion at line 206 after remote Details; the
default/encrypted/en case failed its focus assertion at line 144 after mount
startup, before the stop dialog. Their cause is unestablished; this run is not
green. No focus code or assertions were changed. Separately,
`uv run --locked bandit -r src -ll` passed with no medium/high findings, and
`git diff --check` passed. Manual keyboard/NVDA/JAWS, scaling/high contrast,
packaging, full coverage and dependency-audit checks were not rerun.

## General purpose full cache preset — 2026-10-17

The General purpose VFS preset and new mount forms now select full caching.
Conservative remains writes and Read-only remains off; all numeric settings
retain their previous values. Saved profiles retain their explicit cache modes,
including older General purpose profiles using writes, which now display Custom.
No migration or running-mount update is performed. Existing cache limits,
security boundaries, native labels and English/German messages are unchanged.
Phase 6 remains **Implementation complete — acceptance pending**.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_mount_presets_native.py tests/test_mount_boundaries.py` passed:
787 fast tests and 84 selected native/boundary cases. The native cases verify
full caching in new English/German forms, serialized rclone flags, preset
transitions and unchanged saved writes profiles through SQLite reconstruction,
Save and cancellation. Ruff, strict Pyright, policy/catalog validation and
compilation (518 messages), and Bandit (zero medium/high findings) passed.
Full coverage/audit, fresh packaging, live cloud performance and manual
keyboard/NVDA/JAWS acceptance were not rerun for this focused preset change.

## VFS preset editor correction — 2026-10-17

Existing mount profiles now display the preset matching their complete saved VFS
settings. Preset changes replace every visible VFS field through the same native
update path; manual custom values, validation, cancellation and keyboard focus
are retained. Existing profiles require no schema migration. Actual settings
remain the persisted authority and apply on the next launch. Native labels,
English/German messages and mount safety boundaries are unchanged.
See [cause, regression coverage and acceptance limits](../VFS_PRESET_VALIDATION.md).
This is a focused Phase 6 correction; Phase 6 remains
**Implementation complete — acceptance pending**.

The final locked quick gate passed **787 fast tests and 33 selected native
tests**, including all 32 new preset regressions and the unchanged repeat of
the failed mount case. Ruff, strict Pyright, policy/catalog validation and
compilation (518 messages), and Bandit (zero medium/high findings) passed.
The preceding broader selection passed 125 cases with one native focus failure
after unmount; its cause remains unestablished and that run is not green.
Full coverage/audit, fresh packaging and manual accessibility were not rerun.

## Remote Details after unmount correction — 2026-10-17

The last clean unmount now delivers its already-validated configuration view
with the worker result, before success or error continuations. Remote rows and
configuration status share the refreshed revision after rclone writes tokens;
same-UUID selection and focus survive. Locked/changed/unavailable readbacks and
unexpected reload exceptions revoke GUI readiness. Strict stale-editor rejection,
source/protection/credential checks and conservative stop/cache behavior remain.
This focused Phase 6 correction also covers remount and compound-operation errors;
it adds no Phase 7 scope or phase acceptance. Phase 6 remains
**Implementation complete — acceptance pending**. See
[focused checks and remaining acceptance](../MOUNT_CONFIGURATION_DELIVERY_VALIDATION.md).

The locked quick gate passed 787 fast and 72 selected integration/native tests,
including the twelve-case source/protection/language mount/unmount/Details/remount
matrix and four native restart cases. Ruff, strict Pyright, policy/catalog checks
(518 messages) and Bandit (zero medium/high findings) passed. Full coverage/audit,
a fresh package, live Dropbox refresh and manual accessibility remain separate.

## Mount-profile restart correction — 2026-10-16

Saved profiles retain their configuration/remote UUIDs across clean and interrupted
manager restarts. Configuration delivery now refreshes already-loaded mount names.
Explicit Mount after an interrupted run reviews the fresh configuration and asks
before resuming retained writes through the original target/cache. Native resource
reservations and handle checks refuse conflicting or unknown use; failures preserve
intent and all caches. Corrected native confirmation signatures restore regular
unmount/Exit handling. The last clean stop validates rclone's final config updates.

This is a focused user-requested manual recovery addition to Phase 6. Automated
restart/adoption, backoff, login automount and the remainder of Phase 7 remain
unimplemented. Phase 6 retains **Implementation complete — acceptance pending**;
manual packaged keyboard/NVDA/JAWS and release acceptance are separate. See
[actual checks and scope](../MOUNT_RESTART_VALIDATION.md).

The broad locked quick gate passed 771 fast and 172 selected real/native cases.
After the final stopped-state/read-failure correction, the quick gate passed
772 fast and nine selected cases, including both native workflows in both
languages/protection modes. Ruff, Pyright, policy/catalog checks (518 messages)
and Bandit passed; the broad run is documented separately from that final delta.
The final 1,982-file Onedir at `dist/mount-restart-checked-2026-10-16/btClone`
passed documented smoke and independent structural checks. Required manual
packaged-mount/reboot/screen-reader acceptance remains separate.

## Phase 6 — real mounts — 2026-10-16

Post-upload status follow-up: preserve upload counters during native cache-handle
use and distinguish waiting for handle release from unavailable inspection.
The live Dropbox mount returned to zero counters and no open cache handles during
read-only diagnosis. Clear native probes now require fresh RC counter readback
before reporting idle or allowing normal stop. See the focused
follow-up evidence in [Phase 6 verification](../PHASE6_VALIDATION.md).

**Implementation complete — acceptance pending.** Real fixed/network drive and
fixed-folder mounts, UUID-bound profiles, VFS settings, private caches,
authenticated loopback RC, measured readiness/write-back, native English/German
actions, guarded stop/force/remount and explicit Exit behavior are connected.
Configuration mutations/source switches are blocked while mounts may write tokens.
Uncertain launches retain their caches and block automatic reuse. Broader
retry/reboot reconciliation remains Phase 7; the explicit manual-resume follow-up
above is the focused exception. See [usage](../MOUNTS.md), [design](../adr/0006-real-mounts.md)
and [executed evidence and pending checks](../PHASE6_VALIDATION.md).

The unchanged full quality gate passed **1,250 tests with one native-link skip in
4,015.96s (66:56)**. Overall measured coverage is **93.39%**; every non-UI module
meets 95%. Ruff, Pyright, policy/catalog checks (515 German messages), Bandit
(zero medium/high findings) and dependency audit passed. All 219 recorded source,
test and tooling fingerprints stayed unchanged. The final standalone package
passed smoke and independent structural checks (1,982 files; no bundled external
dependencies). Packaged mount/Explorer, physical keyboard, NVDA/JAWS,
scaling/high contrast and clean-machine acceptance remain unverified. The broader
Phase 7 scope remains pending beyond the focused correction above. Earlier
"Phase 6 not started" statements below are historical.

## Native workflow test synchronization — 2026-10-16

The remote native test driver now keeps configuration/provider readbacks on the
worker and waits for deferred forms to return, including modal cleanup. Native
setup delivers pending messages before initial focus. Exact focus assertions
retain their original comparisons/deadlines; failure-only window-state metadata
excludes field values and titles. Application code and localization are unchanged.

The corrected tests passed the locked quick gate (649 fast tests) and 29 selected
native cases under coverage, including English/German and both protection modes.
A diagnostic full repeat of the prior collected test functions passed 1,128 tests
with one privileged-link skip; the exact intermittent Win32 error 87 trigger was
not reproduced or established. The unchanged full gate on the corrected sources
then passed **1,130 tests with one known link skip in 3,485.22s (58:05)**.
Coverage is **93.17%**, with every required non-UI module at least 95%;
Ruff/Pyright/policy/catalogs/Bandit/dependency audit passed. The tested Python
sources remained unchanged throughout that final run. See
[findings and executed commands](../NATIVE_TEST_STABILITY_VALIDATION.md).

The user confirmed green NVDA checks and real-account OAuth sign-in, cancellation,
reauthorization and token renewal. These confirmations close those manual items;
unrecorded/deferred release checks remain separate. Phase 5 is complete under the
agreed development-phase acceptance scope. The test blocker is cleared; Phase 6
retains its usable-WinFsp prerequisite and is not started.

## Single remote deletion confirmation — 2026-10-16

After the existing definition-only deletion confirmation, the worker reviews
dependencies and deletes from the selected configuration without asking again
whether to edit that file. Cancellation leaves the file unchanged; referenced
definitions remain blocked. Service-level source/revision checks, same-mode
backups and recovery are unchanged. Existing English/German warning text and
native controls are retained; one redundant modal interruption is removed.
Validation command:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_remote_native.py::test_native_real_remote_workflows tests/test_phase5_native.py::test_native_crypt_and_dependency_review tests/test_remotes.py
```

Passed: 649 fast tests and 13 selected real/native tests (272.24s), including
English/German deletion and cancellation in both protection modes, dependent
definition blocking and real CRUD across all three sources/both modes. Ruff
lint/format, Pyright, policy checks, validation/compilation of 422 German messages
and Bandit (zero medium/high findings) passed. `git diff --check` passed.
Full coverage, dependency audit, fresh package, physical-keyboard, NVDA/JAWS,
scaling/high-contrast and clean-machine acceptance were not rerun.
Phase scope and acceptance remain unchanged; Phase 5 remains
**Implementation complete — acceptance pending**.

## Scoped source readback during draft preparation — 2026-10-16

Remote creation/editing now reuse one source readback inside the current worker
operation. Context/expiry, live credentials/executable and exact source-copy
checks retain candidate and explicit Save validation. The paired twelve-step
preparation measurement improved from 31.350s to 25.945s (17.2%), with controllers
reduced from 60 to 48 and dumps from 48 to 36. Thirty fast regressions cover all
64 statements and 18 branches of the new module. The final locked quick gate
passed 649 fast tests and 133 selected cases, including source/protection,
recovery, OAuth, Crypt and English/German native workflows, plus
Ruff/Pyright/catalog/Bandit checks. Counts overlap. A fresh 1,982-file Onedir
passed smoke and structural checks. See
[verification](../REMOTE_SOURCE_SNAPSHOT_VALIDATION.md) for full commands and scope.
Phase scope and acceptance remain unchanged; Phase 5 remains
**Implementation complete — acceptance pending**.

## Controller-owned HTTP clients — 2026-10-16

Each short-lived rclone controller now owns one bounded HTTP client through
readiness, requests and existing OAuth polling. Every exit closes it before
native cleanup and drops endpoint/authentication state; response cookies are
never replayed. Executable, credential, source, revision, candidate and transaction
checks retain their existing boundaries. The paired six-case workflow measurement
improved from 94.77s to 91.13s (about 3.8%), with client constructions halved and
identical RC requests/controller counts. The locked quick gate passed 619 fast
tests and 98 selected real/native cases, plus Ruff/Pyright/catalog/Bandit checks.
Counts overlap. A fresh 1,982-file Onedir passed smoke and structural checks.
See [verification](../RCLONE_HTTP_CLIENT_VALIDATION.md) for commands,
scope and separate acceptance limits. Phase scope and acceptance are unchanged;
Phase 5 remains **Implementation complete — acceptance pending**.

## Shared configuration and remote-list result — 2026-10-16

One fresh worker read now supplies configuration metadata and revision-bound
remote UUID rows together. Remote Save returns the committed view directly,
removing the subsequent reload/list cycle while retaining source, executable,
credential, transaction and external-change checks. The locked quick gate passed
606 fast tests and 129 selected real/native cases, including English/German
workflows in both protection modes, plus static/catalog/Bandit checks. Counts
overlap. The six-case comparison measured 24-48% faster reload and 43-53% faster
edit Save including its former follow-up reload, with profiler overhead and
single observations. A fresh 1,982-file Onedir passed smoke and structural checks.
See [verification](../CONFIG_OVERVIEW_VALIDATION.md) for measured scope, actual
commands and unrun acceptance gates. Phase scope and acceptance remain
unchanged; Phase 5 remains **Implementation complete — acceptance pending**.

## Remote workflow performance investigation — 2026-10-16

The current six-case real CRUD matrix passed in 145.16s. A separate disposable
108-measurement investigation identifies duplicate reload/list reads, repeated
draft source reads and per-request HTTP clients as optimization opportunities.
See the [analysis and evidence](../RCLONE_PERFORMANCE_ANALYSIS.md). This is
documentation only; production behavior and phase acceptance are unchanged.

## Saved remote password masks — 2026-10-16

Following the clarified request, existing `IsPassword` values populate their
native protected fields directly, masked with asterisks. The separate display is
removed. Unchanged/reverted values are preserved; real edits are saved, and
clearing a loaded optional password removes it subject to required-field checks.
Unsupported values remain blank and preserved with explicit English/German
guidance. Native Windows editing/masking semantics apply. Passwords remain in
memory only for protected editing, excluded from repr, review and diagnostics;
controls, initial values and model password maps are cleared on disposal.
See [focused evidence](../PASSWORD_MASK_VALIDATION.md) for actual checks.
The locked quick gate passed 600 fast tests and 84 selected real/native cases;
six additional real password-save/cancel/clear source/protection cases and all
16 final native password-field cases passed. Ruff/Pyright/catalog/Bandit checks
and a fresh 1,982-file Onedir smoke/check-only passed. All 422 German messages
validate and compile. The prior successful dependency audit still covers the
unchanged dependency versions; it was not rerun for this interaction correction.
Fresh physical-keyboard, screen-reader, scaling/high-contrast, clean-machine and
live-account acceptance remain unrun; full coverage was not rerun.
Phase scope and acceptance are unchanged; Phase 5 remains **Implementation
complete — acceptance pending**.

## Remote settings focus correction — 2026-10-16

Entering remote settings now focuses the native advanced-settings checkbox when
no provider input is visible, including Dropbox. The page heading and visibility
already changed; the former fallback kept focus on Next and concealed that
transition from keyboard/screen-reader users. Ordinary fields and Crypt target
focus retain their existing order. Phase scope and acceptance remain unchanged.
See [focused evidence](../CONNECTION_ASSISTANT.md#checkbox-only-settings-page-focus-fix).
The locked quick checks passed 594 fast tests and 65 selected native/integration
cases, including real rclone 1.75.2 Dropbox metadata in English/German, plus
Ruff/Pyright/policy/catalog/Bandit checks on Python 3.15.0 / wxPython 4.3.2.
Fresh manual NVDA/JAWS and package acceptance remain separate; this fix does not
resolve the distinct main-window focus finding in the runtime update below.

## Runtime update — 2026-10-15

The selected baseline is now CPython 3.15.0 x64 and wxPython 4.3.2
(wxWidgets 3.3.4), following the user's request. The uv lock, static-check targets
and standalone Python/wx ABI checks are updated. The synchronized environment
passed 594 fast tests plus Ruff/Pyright/policy/catalog/Bandit checks; the separate
dependency audit passed. The full run completed 998 passing cases, one native
focus failure and one Windows symlink-privilege skip. The unchanged focus test
passed in both languages on its own, and all 17 preceding-choice/main-window
native cases passed again under coverage. Its once-observed failure remains
unresolved: the full quality gate is not green and coverage acceptance was not run.
The fresh 1,969-file Onedir passed English/German discovery/catalog recovery,
both config protection modes, helper rejection and cold metadata/identity probes
against external rclone 1.75.2, plus the final structural check.
See [runtime verification](../RUNTIME_UPDATE_VALIDATION.md) for executed commands,
standalone results and the separate manual acceptance boundary. Runtime
implementation is complete; acceptance remains pending. Phase scope is unchanged;
dated historical results below retain their original runtime. Fresh NVDA/JAWS
and clean-machine acceptance remain unverified.

## Scoped rclone performance — 2026-10-15

Remote worker operations now reuse executable hash validation only while Windows
handles prevent mutation/replacement. A single immutable provider-schema cache
is bound to the verified executable and launch context. Configuration/source,
credential, revision, candidate readback and durable recovery checks remain fresh.
The unchanged six-case real CRUD matrix passed in 141.26s instead of 170.15s
under cProfile, with full fingerprints reduced from 426 to 136 and RC controllers
from 267 to 231. This is a focused development measurement, not new full-suite or
release acceptance. See [verification and impact](../RCLONE_PERFORMANCE_VALIDATION.md).
The final quick checks passed 592 fast tests and all static/catalog/security
checks; the focused selection passed 140 cases including real Crypt/OAuth/trust,
recovery and English/German native workflows. Full coverage and dependency audit
were not rerun for this bounded change.
A fresh 1,964-file Onedir passed language/catalog recovery, plaintext/encrypted
configuration, helper, remote-metadata and identity-restart smoke checks against
external rclone 1.75.2. Fresh manual NVDA/JAWS/live-account acceptance remains
separate from these development-machine results.
No UI/localization behavior or phase acceptance boundaries change.

## Focused development checks — 2026-10-15

The local quality script now supports explicit `--quick` feedback and additional
`--tests` integration/native selections. Default full-suite coverage and dependency
audit remain unchanged. The locked quick run passed 572 fast tests (including nine
new orchestration regressions), five selected real configuration/native tests,
Ruff/Pyright/policy/catalog/Bandit checks, and preservation of existing coverage
evidence despite inherited coverage options. See [development check verification](TESTING_THROUGH_2026-11-04.md#development-check-verification--2026-10-15).
This tooling change does not alter production security, accessibility/localization
or any phase acceptance. Full coverage/audit, fresh package and manual acceptance
were not rerun.

## Backend-name display correction — 2026-10-15

Audit A3 is resolved. Valid rclone backend names containing spaces now appear
unchanged in the native Configuration list. Metadata, provider parsing and remote
identities share one bounded identifier rule; invalid values remain hidden.
No config data, option semantics, UUIDs, native controls or translations changed.
The focused regression run passed 128 tests; Ruff/Pyright/catalog/security checks
and a fresh 1,964-file standalone package smoke passed. The full repository
test/coverage gate was not rerun for this focused correction.
See [focused verification](../BACKEND_METADATA_VALIDATION.md) for actual tests,
package evidence and explicitly unrun checks. Phase acceptance boundaries below
remain unchanged; Phase 5 manual/live-account acceptance is still pending.

## Current audit overlay — 2026-10-15

The [implemented-phase audit](../PHASE_AUDIT_2026-10-15.md) reproduced a trust defect
and inconsistent enforcement of the former Crypt policy. The wrapper-test trust
bypass (A1) is corrected: every selected path is
resolved and validated before listing; unknown semantics block contact and safe
independent tests remain usable. Focused regression (106 tests), the full locked
gate (**867 passed, one native privilege skip; 93.15% overall coverage; every
non-UI module at least 95%**) and a fresh final standalone smoke passed. Ruff,
Pyright, compatibility policy, all 420 catalog messages, Bandit and dependency
audit passed. See [A1 correction evidence](../WRAPPER_TRUST_VALIDATION.md).

**A1 is resolved; Phase 4 returns to its agreed acceptance scope.** Fresh manual
release gates remain separate. **The user clarified backend option authority:**
rclone interprets backend values through authenticated HTTP RC; Crypt content-risk
settings require warning/acknowledgement rather than a blanket ban. The earlier A2
policy and its 929-test gate are historical. Current code retains native consent,
candidate risk rechecks, source/data safety and existing trust/secret boundaries.
All **167 distinct focused cases passed**, including real-rclone source/protection
and candidate/continuation tests, FTP/model checks and six native English/German
decline/accept/Save/value-preservation cases. The full locked gate passed
**937 tests with one native privilege skip**, **93.11% overall coverage** and every
enforced module threshold, plus Ruff/Pyright/policy/catalog/Bandit/dependency audit.
The fresh 1,964-file Onedir passed language/catalog recovery, four starts per
config protection mode, helper rejection/cross-identity and four remote/identity
restart probes. Current complete evidence is recorded in
[the option-authority evidence](../RCLONE_OPTION_AUTHORITY_VALIDATION.md).
**Phase 5 is Implementation complete — acceptance pending**, with outstanding
manual/live-account acceptance. Phases 1–3 retain agreed acceptance with documented
deferred gates; Phase 3's backend-name display defect (A3) is now resolved above.
Phases 6–10 are not started. Earlier implementation/acceptance statements describe
historical decisions and do not waive open safety defects.

The fresh audit gate passed **852 tests with one native privilege skip**, **93.16%
overall coverage** and every enforced module threshold, plus Ruff/Pyright/policy,
420-message catalog validation, Bandit and dependency audit. The retained package
passed its 1,964-file structural check. Separate real-rclone reproductions confirm
A1/A2 in both protection modes and A3 against actual provider metadata.
Those measurements describe the original documentation-only audit; A1's later
production correction and the superseding option-authority decision are linked above.
The later A3 correction is recorded above.
Full commands, results and scope limits are recorded in the linked report.

## Existing implementation and historical acceptance

The focused product rename uses btClone throughout the application and `btclone`
for Python/package/gettext identities, application storage, credentials and
Windows process coordination. See [rename verification](../RENAME_VALIDATION.md)
for current full-gate/package evidence; historical acceptance and phase boundaries
remain unchanged.

Current rename verification passed 852 tests with one native symlink-privilege
skip and 92.87% overall coverage; all per-module security thresholds, static/
catalog/security gates and fresh Onedir/source/wheel checks passed. Fresh manual
NVDA/JAWS, scaling/high contrast and clean-machine acceptance were not rerun.

Before this audit, Phases 1–4 were **complete under the agreed acceptance scope**.
The catalog-recovery defect is fixed; accessibility was accepted by the user.
The user explicitly deferred disposable Windows integration acceptance because
no VM is available. Deferred checks are not reported as passed; see
[completion evidence](../PHASE1_2_COMPLETION.md). On 2026-10-13 the user accepted
the live tests and NVDA behavior, closing Phase 3 under that stated scope.
Unrecorded JAWS/scaling/clean-machine/native-link checks are not inferred to have
passed. On 2026-10-14 the user confirmed the preceding NVDA tests are green
and authorized Phase 5. Phase 4 was complete under that agreed scope. Before the
new safety findings, Phase 5 was **Implementation complete — acceptance pending**;
the current audit overlay takes precedence. Phases 6–10 are not started.
See [Phase 5 validation](../PHASE5_VALIDATION.md) for separate real Crypt/OAuth-peer,
recovery, native, full-gate and package evidence.

The focused remote-edit correction on 2026-10-14 restores saved server/user/URL
values and removes the mistaken password state from Sensitive identifiers.
See [current focused evidence](../REMOTE_EDIT_VALIDATION.md); the historical full
gates/package results below do not verify this later change. New manual
NVDA/JAWS/package acceptance remains separate; the phase boundary is unchanged.

The historical focused notes below retain their original evidence dates. Their
Phase 4 pending-NVDA statements are superseded by the user confirmation above;
unrecorded JAWS/scaling/clean-machine checks are not reported as passed.

Verification and builds are performed locally through manually invoked documented
commands. Hosted automation is not a phase requirement or acceptance blocker.

The focused remote-name accessibility fix restores keyboard navigation to the
read-only name when editing, retaining the native label/edit/value/read-only
state and the separate rename action. Phase statuses are unchanged. Native
regression results and unrun manual/package checks are recorded in
[assistant validation](../CONNECTION_ASSISTANT.md#read-only-remote-name-focus-fix).

The focused Save refinement removes the repeated configuration-path confirmation
from remote draft publication and Save through rclone. The selected binding is
the destination; identity/revision checks, backups and conflict rejection remain.
Phase statuses are unchanged; see [assistant validation](../CONNECTION_ASSISTANT.md).

The focused OAuth setup refinement keeps provider questions, browser sign-in,
progress, selectable failures and cancellation in the same native assistant.
The corrected ordering starts preparation and supported browser authorization on
Next from settings, before review or saving. Authorization retains a private draft
until explicit Save; Back/Cancel preserves the original configuration.
Optional client credentials/tokens are advanced overrides; only rclone's actual
continuation offers browser authorization. Phase statuses are unchanged; focused
results and remaining manual/live-account checks are recorded in
[Phase 5 validation](../PHASE5_VALIDATION.md).

The focused English terminology correction uses Remote/Remotes throughout
application-owned remote UI, help and diagnostics. German wording is preserved.
Phase statuses are unchanged; focused verification and unrun package/screen-reader
checks are recorded in [assistant validation](../CONNECTION_ASSISTANT.md).

The focused Connections-tab simplification removes Actions and Reload buttons.
Reload was already available in the connection menu and context menu; both keep
the shared worker handler, availability checks and keyboard shortcuts. Phase
statuses are unchanged. Focused checks and remaining manual/package acceptance
are recorded in [UI layout evidence](../UI_LAYOUT.md).

The focused connection-test feedback refinement opens a selectable native result
dialog immediately on worker completion and displays the actual outcome in the
Validation column. English/German messages preserve classified failures and
unsupported listing, focus returns to the list, and changed identities/revisions
remain untested. Phase statuses are unchanged; focused verification and unrun
manual/package checks are recorded in [Phase 4 validation](../PHASE4_VALIDATION.md).

The focused German terminology correction labels backend selection
"Verbindungstyp" and uses "Verbindung" throughout application-owned German UI
text. Catalog and native selection/cancellation regressions pass; fresh packaged
and manual screen-reader checks remain unrun. Phase statuses are unchanged; see
[assistant validation](../CONNECTION_ASSISTANT.md).

The focused configuration-dialog refinement places initial focus on the read-only
current-configuration details on every opening. Four native English/German tests,
Ruff, Pyright, catalog validation/compilation and Bandit passed. Fresh packaged and
manual screen-reader acceptance remain unrun; phase statuses are unchanged. See
[configuration accessibility evidence](../PHASE3_ACCESSIBILITY.md).

The focused rclone-startup fix keeps a valid persisted executable selection
in the background and opens Installations only for an absent choice or failed
startup revalidation. Tools still opens the dialog; missing WinFsp alone does
not. The full locked gate passed 657 tests with one skip and 93.27% overall
coverage; the fresh Onedir package passed its requested startup/configuration
gates. Phase statuses are unchanged. Fresh manual NVDA/JAWS acceptance of this
startup refinement remains pending; see [UI layout evidence](../UI_LAYOUT.md).

The focused connection-setup refinement replaces per-field action choices with
a native three-step assistant, direct editing and optional advanced settings.
Phase 4 remains **Implementation complete — acceptance pending**; the changed
workflow needs fresh keyboard/screen-reader acceptance. See
[assistant validation](../CONNECTION_ASSISTANT.md).

The advanced-settings toggle now uses a native Windows checkbox with English/
German text. Hidden fields retain their input; advanced validation errors select
the checkbox and reveal the fields. Fresh screen-reader acceptance remains
pending; the Phase 4 status is unchanged. See the focused checkbox evidence in
[assistant validation](../CONNECTION_ASSISTANT.md).

Vendor and other suggested-value fields now use native non-editable dropdowns.
Nonexclusive custom values remain available through field Details; existing
values/defaults and password protection are preserved. See the focused dropdown
evidence in [assistant validation](../CONNECTION_ASSISTANT.md). Phase 4 remains
**Implementation complete — acceptance pending**; fresh manual acceptance and
a package containing this refinement remain pending.

The [rclone compatibility registry](../../compatibility/README.md) now distinguishes
1.75.1 dependency evidence from the complete 1.75.2 Phase 4 integration baseline.
Future features/manual gates remain unverified; policy consistency is checked
locally and new packages retain a manifest-bound snapshot. See
[Phase 4 validation](../PHASE4_VALIDATION.md) for the current source/package evidence.

The subsequent focused UI refinement moves installation selection to startup
and Tools, with a compact overview and on-demand details. Phase scope is unchanged.
See [UI layout evidence](../UI_LAYOUT.md); manual accessibility acceptance for the
changed layout was subsequently accepted by the user in the live/NVDA close-out.

The [security coverage follow-up](../SECURITY_COVERAGE_VALIDATION.md) closes audit
point 3: the fresh local gate passed 464 tests with one privileged-link skip,
92.51% overall coverage, domain 100% and at least 95% in every non-UI production
module. The local gate now enforces complete inventory and these exact thresholds.
Malformed installer-helper responses retain an unknown outcome. Manual Phase 3
acceptance was subsequently closed by the user; Phase 4 evidence is recorded
separately in [Phase 4 validation](../PHASE4_VALIDATION.md).

| Phase | Scope status | Automated result | Real integration result | English/German result | NVDA result | Packaging result | Blockers / prerequisites | Evidence locations |
|---|---|---|---|---|---|---|---|---|
| 1. Application, localization, and dependency discovery | Complete — agreed phase acceptance | Combined 174-test/Ruff/Pyright/Babel/Bandit/audit gate passed; catalog/startup regressions pass | Real Windows SQLite, external rclone 1.75.1, WinFsp 2.1.25156.0, activation and native controls passed | 114 messages validated; English fallback and durable diagnostics verified for damaged catalogs | Accessibility accepted by user; deeper testing later | Fresh Onedir build, two language starts and three catalog-recovery starts passed | No known open implementation defect; clean-machine/deeper testing deferred by user | [Completion](../PHASE1_2_COMPLETION.md), [original audit](../PHASE1_2_AUDIT.md), [validation](../PHASE1_VALIDATION.md), [accessibility](../PHASE1_ACCESSIBILITY.md) |
| 2. Dependency detection and selection | Revised scope implemented — manual acceptance pending | Current quick gate: 2,051 fast tests plus 57 selected cases; Ruff/Pyright/policy/801-message catalogs/Bandit passed | Real rclone discovery/multiple-candidate selection/restart, WinFsp detection, old unknown-run preservation and boot/configuration regressions passed | Native English/German selector labels, file-picker choices, cancellation and focus passed | Earlier acceptance predates removal; current packaged physical checks unrun | Fresh 1,990-file onedir/verified ZIP, EN/DE discovery and both-mode configuration/helper probes passed; installer/fixture modules excluded | Current clean-machine detection and packaged accessibility remain open; installer/UAC/reboot checks removed from scope | [Current testing](TESTING_THROUGH_2026-11-04.md#dependency-detection-only), [ADR](../adr/0002-dependency-installation.md), [historical completion](../PHASE1_2_COMPLETION.md) |
| 3. Existing configurations, protection, and recovery | Complete — user accepted live tests and NVDA | 464 passed/1 skipped; Ruff/Pyright/Babel/policy/coverage/Bandit/audit passed; 92.51% overall/domain 100%; every non-UI module >=95% | Real rclone 1.75.2 source matrix, explicit Windows vault/pipe/Job/ACLs, direct use and mode-aware transactions/recovery; measured native trust and ownership faults | 246 validated messages; real native workflows and package starts in both languages | NVDA accepted by user on 2026-10-13; JAWS/scaling/high contrast not independently recorded | Fresh Onedir build; four starts each plaintext/encrypted, actual helper access/deletion rejection/cross-UUID delivery, no external dependency payload | Audit A3 resolved; fresh-login/other-account/clean-machine/native link acceptance unrun | [Coverage follow-up](../SECURITY_COVERAGE_VALIDATION.md), [validation](../PHASE3_VALIDATION.md), [accessibility](../PHASE3_ACCESSIBILITY.md), [ADR](../adr/0003-configurations-and-recovery.md) |
| 4. Dynamic remote management | Complete — agreed acceptance; A1 resolved | A1 follow-up: 867 passed/1 privileged-link skip; Ruff/Pyright/Babel/policy/coverage/Bandit/audit passed; 93.15% overall, every non-UI module >=95% | Real 69-provider rclone 1.75.2 CRUD, all source/protection modes, WebDAV/FTP/SFTP/key/TLS/SSH fixtures, continuation and recoverable failures | A1 follow-up: 420 messages validated; native forms both languages | NVDA accepted by user on 2026-10-14; unrecorded JAWS/scaling/high contrast remain separate | Fresh Onedir; language/catalog/config/helper gates and four cold remote/UUID probes passed | A1 resolved; manual release gates unrun; independent writers must stop | [A1 correction](../WRAPPER_TRUST_VALIDATION.md), [historical validation](../PHASE4_VALIDATION.md), [accessibility](../PHASE4_ACCESSIBILITY.md), [ADR](../adr/0004-dynamic-remotes.md) |
| 5. Crypt, OAuth, and dependent remotes | Complete — agreed development-phase acceptance | Final full gate: 1,130 passed/1 privileged-link skip; Ruff/Pyright/policy/catalogs/coverage/Bandit/audit passed; 93.17% overall, every required non-UI module >=95%. Focused: 649 fast and 29 native under coverage passed (overlapping selections) | Real Crypt source/protection matrix, candidate consent, provider continuation, malformed-value/FTP/WebDAV/OAuth fixtures; user confirmed real-account sign-in/cancel/reauthorization/token renewal | 422 messages validated/compiled; English/German native workflows in both protection modes passed | Confirmed green by user on 2026-10-16 | Retained 1,982-file Onedir check passed; this follow-up changes tests/docs only and does not claim a fresh build | Test blocker cleared; exact historical Win32 focus trigger unproven, with failure-only metadata retained; deferred release checks remain separate | [Native follow-up](../NATIVE_TEST_STABILITY_VALIDATION.md), [historical validation](../PHASE5_VALIDATION.md), [ADR](../adr/0005-crypt-oauth-and-dependencies.md) |
| 6. Real mounting and safe unmounting | Accepted by user on 2026-10-18 | Historical full gate: 1,564 passed, one privileged-link skip; 94.67% overall, each required module >=95%; static/catalog/security gates passed | Historical real local/WebDAV/Crypt, restart and supported-update evidence retained | Native English/German and previous catalogs verified | User-confirmed acceptance | Historical package evidence retained; fresh Phase 7 package tracked separately | User reports acceptance tests passed; unrecorded scenario details are not invented | [Historical full gate](../FULL_GATE_VALIDATION_2026-10-18.md), [validation](../PHASE6_VALIDATION.md), [ADR](../adr/0006-real-mounts.md) |
| 7. Mount resilience and runtime reconciliation | Implementation complete; user acceptance reported; readiness audit blocker corrected | Current full gate: 1,712 passed, one native-link skip; 94.92% overall, each required module >=95%; static/catalog/security/audit gates passed | Real crash/exact-payload, workload/Exit, maintenance, 401/503 and six new readiness source/protection cases passed; restart/update regressions retained | 531 German messages; native EN/DE focus/input/recovery checks passed | User reports green NVDA and acceptance on 2026-10-20; no new manual correction run claimed | Historical onedir smoke/helper evidence retained; artifact predates the readiness correction | Fresh package/manual correction checks not rerun; native-link success path unverified | [Validation](../PHASE7_VALIDATION.md), [readiness correction](../MOUNT_READINESS_VALIDATION.md), [accessibility](../PHASE7_ACCESSIBILITY.md), [ADR](../adr/0007-mount-resilience.md) |
| 8. Desktop integration and diagnostics | Accepted by user on 2026-10-21 | Audit quick: 1,257 fast + 215 selected; isolated SFTP countercheck passed; historical full: 2,004 passed/one cleanup failure/one link skip; historical coverage 95.09%; current regression in Phase 9 | All source/protection login pairs and native pending-write Exit passed; historical both-mode packaged mounts/readback and corrected TLS trust passed | Historical 615-message catalog validated/compiled; native EN/DE tests passed; current catalog in Phase 9 | User accepted the phase; no additional manual scenario result inferred | Historical 1,985-file development candidate and verified ZIP passed controlled probes; current package in Phase 9; no release | Historical native cleanup trigger unexplained; unrecorded manual/login/clean-machine and first-release gates retained for Phase 10 | [Validation](../PHASE8_VALIDATION.md), [ADR](../adr/0008-desktop-integration.md) |
| 9. Transfers and destructive-operation safety | Accepted by user on 2026-10-27 | Full regression: 2,254 passed/one privileged-link skip, 95.19% overall, each required module >=95%; original command exited 1 at dev-tool audit; corrected virtualenv audit and quick 1,318 fast + 79 selected passed | Eleven real source/protection/transfer/Crypt/WebDAV cases and fifteen native cases passed; stale/expired review, actual deletion caps, cancellation and interrupted history covered | 696 messages validated/compiled; native EN/DE forms, review, focus and context parity passed | User confirmed preceding acceptance; individual unreported manual scenarios are not inferred | Fresh 1,985-file Onedir/verified ZIP; language/catalog/config/helper/desktop and four real native transfer probes passed | Current regression and final release evidence belong to Phase 10; no scheduler existed at the historical Phase 9 checkpoint | [Validation](../PHASE9_VALIDATION.md), [usage](../TRANSFERS.md), [ADR](../adr/0009-transfers.md) |
| 10. Scheduling, maintenance, and first 1.0 release | Accepted by user on 2026-11-04; bug fixes and beta preparation | Historical full gate passed: 3,412 passed/9 native-link skips, 95.73% overall and every required module >=95%; Ruff/Pyright/policy/catalogs/Bandit/audit passed | Real source/protection scheduling and conversion, six live VFS pairs, both-mode reviewed install/probe/selection/rollback; all six packaged source/protection scheduling cases passed | 838 German messages validated/compiled; native labels, mnemonics, scope review, cancellation and focus checks passed; final EN/DE packaged workflows passed | Phase accepted by user; individual manual scenarios retain their dated evidence | Fresh final 1,991-file onedir and verified 1.0.0rc1 ZIP; all startup/catalog/config/helper/desktop/transfer/schedule probes and independent structure check passed | Phase accepted; verify the actual beta/release artifact separately. Historical unrun scenarios remain recorded; installer/UAC/driver-maintenance scope is removed. No published 1.0 release | [Validation](../PHASE10_VALIDATION.md), [usage](../SCHEDULING.md), [ADR](../adr/0010-scheduling-maintenance.md) |

## Previous structural preparation evidence

The initial working tree was clean and contained only AGENTS.md and the plan.
No existing PHASE_STATUS.md, ADRs, application code, or tests were present.

Structural verification is documented in [TESTING.md](TESTING_THROUGH_2026-11-04.md). It does not
count as a phase's automated or integration result. Update this register with
actual commands, dependency versions, evidence paths, and manual scenarios when
implementation begins; keep unrun gates explicit.
