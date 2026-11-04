# Compact installation UI

Current overview behavior: [selectable overview information](#selectable-overview-information--2026-10-28).

## Active configuration location — 2026-11-04

The main-window title includes the adopted configuration's filename. Tools >
Configuration exposes its complete absolute path in a labeled read-only field
that remains reachable with Tab. Copy path copies only that path through the
native clipboard; Open folder asks Explorer to open its parent directory using
the existing background worker. The configuration itself is never opened in an
editor or modified by either action. Clipboard/folder failures use selectable,
localized error dialogs with recovery guidance.

Location actions require an adopted binding and are disabled during work/Exit.
They remain available for missing, locked or changed active files, independently
of rclone availability. A newly discovered default path does not replace the
confirmed one. Inspection and legacy-adoption candidates are marked as
previews and do not populate the active field or window title. Cancelled or
failed source changes retain the previous active location; successful acceptance
updates it. Full source/protection details remain in the existing selectable
configuration information. No persistence migration or new credential access is
needed. English/German catalogs include the new labels and error guidance.

Automated verification and separate manual/package checks are recorded in
[Testing](archive/TESTING_THROUGH_2026-11-04.md#active-configuration-location--2026-11-04).

## Dependency detection only (2026-10-27)

This revision supersedes older installation/maintenance UI descriptions below.
Tools > Installations contains the labelled native rclone path/version/state list,
Use selected rclone, Browse, Check again, Details, independent WinFsp status and
Close. Browse uses the native file picker. No install, download, cancel-download,
update, rollback or WinFsp maintenance controls remain. Setup happens outside
btClone; rechecking refreshes actual observations. Missing WinFsp blocks mounting
only. Keep asynchronous checks, selectable details, keyboard/context actions and
focus restoration in both languages. Legacy installer journals are not resumed.
Packaged physical NVDA/JAWS acceptance remains separate from native test results.

## Native light/dark appearance (2026-11-02)

Preferences has a third, scrollable Design page, following btText's native
`wx.RadioBox` with System setting, Light and Dark. The persistent Appearance group
label and all choices/restart instructions are translated into German. Native
Tab/arrow navigation and OK/Cancel/Apply use the existing worker save and focus
restoration. Saving freezes the group; a failed save keeps the draft editable.
Cancel discards only changes since the last successful Apply. No theme changes
occur in the active session.

The composition root calls `wx.App.SetAppearance` with
`wx.PyApp.Appearance.System`, `.Light` or `.Dark` immediately after constructing
the application, before any windows. This is the same API and startup behavior as
btText, with no custom palettes, Windows registry manipulation or owner-drawn
controls. wx owns native colours and high-contrast behavior. System mode reads
the Windows app appearance at startup; changing either preference requires a
user-controlled exit/restart. No automatic restart interrupts mounts or transfers.

Settings schema v6 adds a constrained, nonsecret appearance value, defaulting to
System. Upgrades from v1–v5 retain a protected original database backup and all
existing values. No rclone configuration, credential or dependency changes are
involved. Native automated evidence and outstanding physical NVDA/JAWS,
high-contrast, scaling and packaged acceptance are recorded in TESTING.md.

## Separate preferences dialog (2026-10-21)

The current main notebook contains Remotes, Mounts, Transfers, Overview and Activity.
Preferences now opens through Tools > Preferences... / Ctrl+, or the notification
area, in a separate resizable native dialog inspired by btText. This supersedes
the older Preferences-tab descriptions below. General contains interface language,
size display unit, Windows login startup and close to
notification area. The global shortcut field, Record shortcut, Use default
shortcut and shortcut status have their own Keyboard shortcuts tab (German:
Tastenkürzel). Left/Right changes pages with focus on the native tab headers;
Tab enters page controls and Shift+Tab returns to the headers. Ctrl+Tab retains
native behavior. Leaving a page cancels recording; drafts survive page switches.
Validation and registration errors reveal the shortcut page and focus the field.
The editable shortcut uses translated key names in the running interface
language, such as Strg+Umschalt+Alt+C or Strg+Bild auf. Opening, recording and
resetting use the same names; manual input accepts these and portable names.
The labeled size-unit choice (2026-10-24) offers Standard (automatic), Bytes,
KB, MB and GB. Successful OK/Apply immediately updates measured transfer sizes
and rates; fixed units never switch automatically. The selection is nonsecret,
stored in settings schema v4 and retained after restart. Upgrades keep a protected
original database backup. Native label/choice order, tab navigation and the
existing failure/draft handling apply to this choice too.

OK saves on the serialized worker and closes after success. Apply saves and
keeps the dialog open; Cancel, Escape and the window close button discard changes
since the last successful save. Reopening reads authoritative saved values. A
failed save leaves the draft editable and displays a localized error owned by
the dialog. Save/dismissal controls prevent overlapping saves or closing while
one is pending. Save status is visible below every selected page. Background
mount observation can finish before the queued save;
foreground work temporarily disables saving. Existing registration compensation
and explicit mismatch repair remain in effect.

A fresh native dialog is used on each opening. The native language label precedes
its choice in child/layout order; checkboxes label themselves. Focus starts on
the language choice and returns to the invoking control. OK/Cancel/Apply use a
standard dialog button sizer, unique English/German mnemonics and Enter/Escape.
Scrollable content and DPI-aware minimum sizing retain access on small windows.
No configuration, credential, remote or mount-cache policy changes are involved.
Manual NVDA/JAWS, scaling/high contrast and packaged acceptance remain separate
from the automated native regression documented in TESTING.md.

## Remote list without repetitive notes (2026-10-17)

Remove the Notes column and its repeated definition-only explanation from the
native remote list in English and German. The remaining columns show name,
backend, validation and content encryption. Native row selection, focus and
menu actions retain their existing behavior. Removal confirmations and service
safety checks are unchanged. The obsolete messages are removed from the Babel
template and German catalog; the runtime catalog is recompiled.

Verification: `uv run --locked python scripts/check.py --quick --tests
tests/test_remote_menu_native.py` passed all 811 fast tests and 20 native tests,
Ruff lint/format, Pyright, rclone policy, validation/compilation of 511 German
messages and Bandit (no medium/high findings). `git diff --check` passed.
The first host run passed 811 fast and 19 native cases but timed out on simulated
F2 delivery in `writable-en`; the repeated complete command passed. The exact
cause of that initial timeout is unproven. Sandbox uv interpreter-cache access
was denied, so completed checks ran on the host. Logs:
`target/remote-list-notes-check-host.log` and
`target/remote-list-notes-check-retry-host.log`. Full coverage/dependency audit,
fresh packaging and manual NVDA/JAWS, scaling/high-contrast checks were not rerun.
Phase acceptance is unchanged.

## Connections-tab menu actions (2026-10-13)

The Connections tab now has only Add connection and Details buttons. The
connection menu in the menu bar and the native context menu already include
Reload; both retain the same worker handler and availability checks. F5/Ctrl+R,
right-click, Shift+F10 and Menu remain available. Removing the two extra buttons
reduces tab stops without removing a command. Both languages retain the existing
menu labels; obsolete button messages are removed from the active Babel catalogs.
Configuration/credential storage and security policy are unchanged.

The native regressions verify menu parity, actual worker reload from each menu,
reload with no selected row, list focus, read-only availability and disabled
commands during work, in English/German and plaintext/encrypted configurations.

Focused verification:

- `uv run --locked pytest -q -x tests/test_remote_native.py tests/test_ui_layout.py tests/test_localization.py --tb=short`:
  **30 passed in 166.78s** with actual native controls and external rclone.
  The initial run had four failures in the added test's menu-event dispatch
  (`wx.Menu` has no `GetEventHandler`); the test now calls `ProcessEvent` directly.
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .`:
  passed after the test correction.
- `uv run --locked pyright`: zero errors or warnings.
- `uv run --locked python scripts/translations.py extract`, `update`, `check`
  and `compile`: passed, **380** active German messages validated and MO rebuilt.
- `uv run --locked bandit -r src -ll`: no medium/high findings.
- `git diff --check`: passed. Changes remain uncommitted.

Fresh package, physical-keyboard NVDA/JAWS, scaling and high-contrast acceptance
were not run for this refinement. Verify the reduced button row, both menus,
reload with no selection and focus restoration in both languages. Phase 4 remains
**Implementation complete — acceptance pending**; later phases are unchanged.

## Saved rclone selection at startup (2026-10-13)

The saved executable is revalidated on the serialized worker at every launch.
An absent choice opens Installations immediately; a missing, invalid or failed
saved-executable check opens it after the result. A ready saved choice leaves
the main window and focus alone. Startup discovery runs independently of the
active Remotes tab. Selection remains explicit, persists through SQLite, and
never falls back to a different PATH candidate. Missing WinFsp alone leaves the
selector hidden; its unavailable status remains in Overview and Details.
Dismissed dialogs stay dismissed during later rechecks, and Tools can reopen them.

Focused verification:

- `uv run --locked python scripts/check.py`: complete local locked gate passed;
  **657 passed, 1 skipped in 1489.41s**, 93.27% overall coverage, every non-UI
  module meets its 95% requirement. Ruff lint/format, strict Pyright,
  compatibility policy, Babel check/compile (**374** German messages), Bandit
  (no medium/high findings) and dependency audit passed. Evidence:
  `target/rclone-startup-check.log`.
- `uv run --locked pytest -q tests/test_ui_layout.py tests/test_native.py tests/test_services.py tests/test_entrypoint.py tests/test_installation_ui.py`:
  **27 passed in 35.23s**. Real native English/German controls, SQLite reload,
  external rclone validation, missing/invalid executables, injected timeout,
  unchanged saved-path authority, background focus and menu/dismissal checks.
- `uv run --locked python scripts/package.py --smoke --output-dir dist/rclone-startup-2026-10-13`:
  fresh Onedir build and all requested artifact/startup/configuration gates passed,
  including two language starts, three catalog-recovery starts, four plaintext
  and four encrypted configuration starts, helper rejection/cross-identity checks
  and four cold remote metadata/identity probes. No incomplete marker remains.
  Evidence: `target/rclone-startup-package.log` and
  `dist/rclone-startup-2026-10-13/package-evidence.json`.
- `git diff --check`: passed; changes remain uncommitted.

No user-facing messages, credential/storage policy or phase boundaries changed.
Existing English/German messages cover the changed flow. Fresh physical-keyboard
NVDA/JAWS startup acceptance, scaling/high contrast and clean-machine acceptance
were not run. Verify a valid saved choice stays hidden with unchanged focus,
an unusable choice opens the selector with actionable status, dismissal remains
effective, and Tools reopens it in both languages. The package is unsigned.

## Retained layout and earlier evidence

Current tab order after the focused 2026-10-13 follow-up: **Remotes**, Overview,
Activity, Preferences. Remotes is selected initially. Activity/Preferences menu
commands and remote Help resolve the actual page; the visible installation
selector retains dependency rechecks even while Remotes is the selected tab.
The retained package evidence below predates this source change.

Follow-up checks: `uv run --locked pytest -q tests/test_native.py tests/test_ui_layout.py tests/test_installation_ui.py tests/test_entrypoint.py`
passed **17 tests** (28.92s), including both languages, page/menu focus, startup
discovery and damaged-catalog fallback. Ruff lint/format, Pyright, Babel catalog
validation and `git diff --check` passed. No strings or security/storage policies
changed. No new package build or manual NVDA/JAWS check was performed for this
tab-order change; Phase 4 manual acceptance remains pending.

Date: 2026-10-13. Focused refinement of implemented Phase 1–2 screens;
Phases 3–10 remain not started.

## Behavior

The native installation selector opens at startup only without a saved rclone
choice or when that exact executable fails revalidation. Valid saved choices
are checked in the background, including on the initially selected Remotes tab,
without showing the selector or moving focus. Missing WinFsp alone does not
open it. Close or Escape hides it and returns focus to the invoking control.
Tools > Installations reopens the same dialog; subsequent discovery, selection
results and installation reconciliation do not reopen it. Closing the selector does not cancel a worker
or an external Windows installer. Closing the application retains its existing
bounded cancellation/journal behavior.

The main window has Overview, Activity and Preferences. Overview shows concise
rclone/WinFsp status using native static text, without read-only edit fields or
the candidate list. Installation details exposes full selectable executable
paths, versions, architecture, validation times, hashes, ownership, WinFsp
evidence and the latest installation progress/result. Errors and Activity
remain selectable. Neither static status nor background results add tab stops,
move focus, or synthesize progress.

The selector has one labeled native candidate list with Use, Browse, Check again
and Details. Enter and the existing keyboard/mouse context menu expose the same
detail/use operations. Missing dependencies show their install commands;
download cancellation is visible during an active installation. Help contains
the upstream installation instructions. F5/Ctrl+R also recheck from the selector;
F1 opens help, Ctrl+L opens Activity, and Ctrl+, opens Preferences. Installation
consent, executable validation, source identity, storage and worker policy are
unchanged. Configurations and credentials are not accessed.

English and German use the same controls and complete gettext messages. Native
system fonts/colors, DPI-aware sizing and wrapping text retain the standard
Windows presentation. Inputs keep visible labels immediately before them in
child order. The native static-text implementation follows Microsoft's
[accessible text guidance](https://learn.microsoft.com/en-us/windows/apps/design/accessibility/accessible-text-requirements).
Showing technical details on demand follows the still-applicable principle in
the older [desktop layout guidance](https://learn.microsoft.com/en-us/windows/win32/uxguide/vis-layout).

## Verification

- `uv run --locked python scripts/check.py`: complete locked gate, 176 tests;
  Ruff lint/format, strict Pyright, Babel validation/compilation, Bandit and
  dependency audit. Evidence: `target/ui-layout-quality-final.log`.
- `uv run --locked pytest -q tests/test_ui_layout.py tests/test_native.py tests/test_installation_ui.py tests/test_ui_errors.py`:
  10 passed after the final native-status/keyboard changes. Covers both languages,
  real Windows discovery and selection, one startup selector, menu reuse,
  dismissal/recheck, focus restoration, selectable details, bounded progress,
  missing-install actions and closing the selector during active work.
- German catalog: 126 active messages validated, no missing/fuzzy translations
  or placeholder/extraction mismatch; MO compiled and packaged.
- Disposable native source layout probe: real rclone 1.75.1 and WinFsp
  2.1.25156.0 discovery in both languages; six actual window captures, including
  Preferences at the minimum main-window size. Evidence:
  `target/ui-layout-evidence`. Actual German overview, selector and small-window
  Preferences images were inspected for layout and readable wrapping.
- `uv run --locked python scripts/package.py --smoke --output-dir dist/ui-layout-2026-10-13`:
  fresh PyInstaller Onedir package, two language launches and three damaged/missing
  catalog recovery launches passed. Required resources and external-payload
  exclusion passed; `package-evidence.json` inventories 1,962 files. No
  `build.incomplete` remains. Keep the executable and `_internal` together.
- `git diff --check`: checked before delivery. No commit or publication.

## Acceptance still pending

Earlier phase accessibility acceptance does not automatically accept this new
layout. Manually verify keyboard/NVDA startup and dismissal, menu reopening,
static-text navigation, selectable Details, installer consent and cancellation,
focus after errors, scaling at 100/150/200%, high contrast and both languages in
the new packaged build. JAWS compatibility has not been tested. Native control
and capture tests establish neither screen-reader behavior nor full DPI/theme
acceptance. Disposable WinFsp/UAC/reboot and clean-machine integration remain
deferred under the earlier agreed scope. This is an unsigned development package.
## Selectable overview information — 2026-10-28

The Overview tab now presents rclone/WinFsp status, dependency setup guidance
and configuration status in one native multiline read-only edit field. The
persistent Installation status label also supplies its English/German accessible
name. Tab reaches the field before Installation details; text can be selected
and copied like the details dialog. The field expands with the window and
scrolls longer content. Background updates preserve focus and selection bounds
and do not emit text-edit events; unchanged updates leave the field untouched.
Setup guidance appears only when rclone is unselected/missing or WinFsp is
missing. Initial checks and ready installations omit it, without empty paragraphs.
Discovery and rclone selection update it immediately. Other dependency errors
retain their specific status instead of implying a missing installation.

Detected WinFsp reads Installed/Installiert in summaries and details. This is
installation presence only; actual mount readiness and failures remain governed
by the existing checks. No configuration, credential or execution policy changes.
This supersedes the historical static-text overview description below.
See [focused verification](archive/TESTING_THROUGH_2026-11-04.md#selectable-overview-information); physical
NVDA/JAWS, scaling/high contrast and fresh packaging remain separate.
