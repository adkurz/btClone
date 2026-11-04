# btClone — Implementation Plan for Codex

Product naming: **btClone** in native UI and Windows executable metadata;
`btclone` for the Python distribution, imports, source package, GUI command and
gettext catalogs. Application storage, credential namespaces, activation pipes
and configuration mutexes use btClone; see [identity verification](RENAME_VALIDATION.md).

**Document status:** implemented specification / authoritative product scope

**Current project status (2026-11-04):** the user accepted Phase 10. The ten-phase
implementation is complete; current work is general bug fixes and preparation
for the first beta test. The phase instructions below retain their specification
and historical execution context. They do not authorize starting another phase.
Phase acceptance supersedes earlier pending-phase statements, without changing
dated evidence or claiming a released or newly verified package. Record checks
against the actual beta artifact; the project version remains 1.0.0rc1.

**Automated test language revision (2026-11-03):** native UI and packaged workflow
tests run in English only. Retain all configuration-source/protection and
behavioral cases in English. Source-independent native UI mechanics may use
representative plaintext/encrypted cases while baseline native mount/transfer
workflows and source/protection safety integration tests retain all six pairs;
see [the current test scope](TESTING.md#test-scope).
German catalog, translation, fallback and
locale-formatting tests remain required. This supersedes earlier requirements
for automated English/German native runs; dated evidence remains historical.
Catalog validation and non-native localized text/formatting tests automatically
include every `resources/locale/*/LC_MESSAGES/btclone.po` in addition to English
source/fallback checks. New catalogs require no test-language list changes;
plural validation follows each locale's Babel rule.

**Bisync scope extension (2026-11-01):** explicitly authorized by the user in
transfer profiles, using rclone defaults and the separate
[Bisync safety specification](BISYNC.md) / [ADR 0011](adr/0011-bisync.md).
This supersedes Bisync's deferred-P3 boundary below for this feature only;
other P3 work and Phase 10 release acceptance remain separate.

**Revised:** 2026-10-27 (rclone/WinFsp installation, updates and installer maintenance removed; dependency discovery and existing-rclone selection retained; first release remains version 1.0 after Phase 10)
**Basis:** the user-supplied implementation plan dated 2026-10-08 and its 2026-10-13 revisions: ten complete phases, Windows Credential Manager through `keyring`, optional configuration encryption, and now direct use of existing configurations with default-path discovery delegated to rclone  
**Primary platform:** Windows 11 x64 (Windows 11 24H2 is the initial test baseline)  
**GUI:** Python + wxPython, using native controls  
**Primary assistive-technology test target:** NVDA; JAWS compatibility is required, but NVDA is the release gate for the initial iteration  
**Priority codes:** P1 = remote/mount foundations for 1.0; P2 = transfers, automation and release completion for 1.0; P3 = optional/advanced work after the first release. Both P1 and P2 are required for the first release.

> **Instructions to Codex:** Treat this document as the project's functional and nonfunctional specification. Implement **one complete phase at a time**, in the order in Section 12. Each phase includes its real backend behavior, native UI, persistence where needed, failure handling, English/German localization, tests, and documentation. **Never sacrifice security, accessibility, reliability, or truthful behavior to finish a phase.** Verify unfamiliar APIs against the actual selected dependency versions. Never substitute a mock implementation or pretend progress for missing functionality. Leave the repository runnable, report actual checks, and stop at the phase boundary. Do not create Git commits; provide a meaningful English commit message for the user instead.

**What this revision changes:** btClone only detects external rclone and WinFsp, validates existing rclone executables, lets users select detected installations or browse for `rclone.exe`, and rechecks availability. Dependency downloads, extraction/installation, elevation, update/repair actions, installation progress, and app-assisted maintenance/rollback are removed from product scope. Dependencies are installed and maintained outside btClone. Existing binaries, historical installation evidence, configurations, credentials and caches are preserved. This replaces the former installation requirements throughout all ten phases. Existing configuration reuse, both protection modes, Babel English/German and the Windows `keyring` policy remain unchanged. Historical validation documents retain their dated evidence and do not define current scope.

### Phase overview

**Release and acceptance decision (2026-10-21):** the user accepted Phase 8.
The first release is **version 1.0 after completion and release acceptance of
Phase 10**, including Phases 1–10. Phase 8 and Phase 9 are development milestones;
portable builds before Phase 10 are development artifacts, not releases. There
is no separate 1.5 release checkpoint in this plan. User-confirmed phase acceptance
does not turn unrun checks or historical failures into passed release evidence.
Outstanding full-gate, package, accessibility, real-login and clean-machine
release checks remain recorded and must be resolved before the first release.

**Phase 1–2 close-out decision (2026-10-13):** the user accepted accessibility
and requested completion of both phases after fixing remaining code defects.
The user explicitly deferred disposable Windows WinFsp/UAC/cancellation/rollback/
restart and clean-machine integration because no VM is available. Completion is
recorded under that agreed scope in [PHASE1_2_COMPLETION.md](PHASE1_2_COMPLETION.md).
Those installation/UAC/reboot checks remain historical and unverified; they
are outside the revised product scope. Current dependency discovery, selection,
mount and clean-machine portable checks remain required.

| Phase | Priority | Working result at the end |
|---|---|---|
| 1. Application, localization, and dependency discovery | P1 | A real English/German native application that saves settings and detects/selects installed dependencies |
| 2. Dependency detection and selection | P1 | Real rclone/WinFsp detection, existing-rclone selection, file browsing, rechecks and honest unavailable states |
| 3. Existing configurations, protection, and recovery | P1 | Rclone-led discovery and direct use of existing files, optional private create/import, both protection modes, real backup/restore, and encrypted unlock through Windows Credential Manager using `keyring` |
| 4. Dynamic remote management | P1 | Working provider-driven remote creation/editing/testing and safe basic CRUD |
| 5. Crypt, OAuth, and dependent remotes | P1 | Completed advanced remote setup, guarded crypt configuration, and dependency-aware mutations |
| 6. Real mounting and safe unmounting | P1 | Independent real drive-letter/folder mounts, authentic status, cache settings, and safe stop |
| 7. Mount resilience and runtime reconciliation | P1 | Tested retry, recovery, external-binary change handling, and preservation of pending writes |
| 8. Desktop integration and diagnostics | P1 | Login startup, tray/main-window parity, diagnostics, and English/German portable development build; accepted by the user on 2026-10-21 |
| 9. Transfers and destructive-operation safety | P2 | Real copy/move/one-way sync jobs, previews, measured progress, cancellation, and history |
| 10. Scheduling, maintenance, and first 1.0 release | P2 | Persistent automation, expanded diagnostics, dependency revalidation, final portable build, and release acceptance for all ten phases |

Phases 1–10 together deliver the first release, version 1.0. Phase acceptance and release acceptance are separate decisions. P3 features require their own approved designs and phases; they are not hidden extra work in Phase 10.

## 1. Product definition and hard requirements

Build a reliable, keyboard-first, screen-reader-friendly desktop manager for rclone. The main product is **remote configuration and persistent filesystem mounting**. Transfers, scheduled tasks, and advanced synchronization are added later. Rclone itself performs transfers, mounting, caching, encryption, and backend operations; the manager orchestrates and presents them.

### Non-negotiable rules

1. **Python and wxPython only for the main desktop application.** Do not use .NET, WinForms, WinUI, Electron, browser-based UI frameworks, or custom-drawn primary controls.
2. **Native Windows UI.** Use standard wx controls, dialogs, menu bars, context menus, keyboard accelerators, and system-tray integration. Favor a reliable Windows accessibility tree over visual novelty.
3. **Accessibility is P1, not polish.** Every shipped workflow must be executable with the keyboard and NVDA, including security prompts, failures, first-run setup, settings, and recovery.
4. **Both unencrypted and encrypted rclone configurations are P1.** Existing files must be usable in place, with rclone itself resolving the default source. A private application copy is optional, never a prerequisite. Recommend encryption for newly created configs without requiring it; preserve existing protection and passwords unless an explicit change is chosen. Neither source nor protection choice may remove remote-management, mounting, automount, or later transfer features. `crypt` remote creation/management is also P1 in both protection modes.
5. **Windows Credential Manager through Python `keyring` is P1 for config-unlock passwords.** Use the explicitly selected current-user Windows backend when an encrypted config or encrypted backup requires a saved unlock password. An unencrypted active config has no unlock password or active credential reference and must work without credential-store access. Do not implement direct DPAPI, application-managed password blobs, or fallback credential stores. See Section 6.
6. **No secrets in logs, manager settings/SQLite, command-line arguments, diagnostics, or crash reports.** The deliberately selected unencrypted `rclone.conf` and explicitly authorized same-mode backup/export/transaction files are narrowly defined exceptions for rclone-managed backend settings, not a general plaintext credential store. Apply Section 6's path, permission, warning, and cleanup rules. Never store a config-unlock password in these files.
7. **No destructive action without explicit, intelligible confirmation.** Deleting remotes, purging caches with pending writes, replacing files, or destructive synchronization must have appropriate safeguards.
8. **Bounded, testable modules.** Separate UI, business logic, persistent data, OS-specific code, and rclone integration. Use typed APIs, unit tests, and documented error handling.
9. **Rclone is an external dependency, never bundled.** Use an existing compatible `rclone.exe`. When none is found, offer browsing to an existing executable, rechecking, official instructions, or closing the selector. Never install it from btClone. Do not reimplement its backend protocol stack or cryptographic algorithms.
10. **Windows-first, portable architecture.** Interfaces must allow a future Linux/macOS backend, but no premature cross-platform GUI work is required in 1.0.
11. **Only real production behavior.** No demo data, success-only service stubs, simulated mounts/transfers/installations, or invented progress. A missing prerequisite is an explicit state, not a reason to switch to a fake backend.
12. **English source plus German translation is P1.** Use Python `gettext` at runtime and Babel for catalog extraction, update, validation, compilation, and locale-aware formatting. Deliver both languages for each completed phase.
13. **WinFsp is a separately installed dependency.** Detect its installed runtime and report absence or validation failures. Installation and maintenance happen outside btClone. Missing WinFsp blocks mounting, not configuration management or later non-mount transfers.
14. **Existing configuration reuse is P1.** Prefer `Use rclone configuration` with discovery by the selected rclone, plus `Choose configuration file` and optional private create/import. Do not force `%APPDATA%/btClone/rclone.conf`, silently copy a live config, rewrite the user's environment, or switch configuration identity without confirmation. See Section 6.

### Production functionality and truthful progress contract

A smaller working application is acceptable between phases. An application that appears to implement functionality it does not actually perform is not.

- Introduce a screen, command, or setting only with its implemented behavior. Future feature tabs and menu commands remain absent until their phase. Do not fill the application with permanently disabled "coming soon" controls. Temporarily disabled **implemented** commands are appropriate for missing prerequisites, no selection, or a running operation; provide an accessible reason.
- Every enabled action must reach the real application service and production adapter. A button whose handler only logs the requested action, changes a label, waits, or returns a canned result does not meet acceptance criteria. Settings must affect actual subsequent operations, not merely be saved and ignored.
- Mocks, fakes, recorded responses, fake clocks, and synthetic failure injection are permitted under tests only. The normal entry point and release artifact must not depend on test fixtures or quietly choose a simulation mode. Abstract protocol declarations are allowed; a production stub that stands in for a required implementation is not.
- Report a mount as `Mounted` only after the selected rclone process and actual filesystem/mountpoint checks establish readiness. Process creation or a timer alone is not readiness. Report connection tests from real read-only operations; unsupported capacity reporting or an empty remote is not an authentication failure.
- Progress requires an evidence source: rclone structured counters, job status, filesystem/process observations, or validated completion. Persist/log the operation identity and state transition, not invented percentages. A timer may request a fresh measurement or animate an explicitly indeterminate indicator; it may not manufacture completed work.
- When a total is unknown, use persistent text such as "Checking dependencies" or "Starting mount" and an optional native indeterminate indicator. Do not use a fake 0–100% animation, estimate completion from elapsed time, or turn unavailable counters into zero.
- Dependency detection and executable validation do not establish mounting readiness; a queued request is not a completed operation; a closed local file is not proof of a completed cloud upload.
- A cancellation request is not confirmed cancellation. Show `Cancelling` while waiting, then the actual terminal result. Failed or uncertain cleanup must remain visible.
- State presented in the UI must come from the same typed operation state used by services and diagnostics. Include a timestamp when a status is stale. Unknown, failed, incomplete, and unverified are legitimate states.
- Tests with fake dependencies prove orchestration, not real integration. Each phase needs at least one real end-to-end scenario appropriate to its scope. Missing Windows, WinFsp, credentials, or screen-reader access must be reported as **not run**, never converted into a passed test.

### Target and non-goals

- Primary release: regular, **unelevated** Windows 11 user session, x64.
- Initial manual acceptance environment: Windows 11 24H2 or newer, NVDA, Explorer, and supported WinFsp.
- Windows 10, Windows on ARM, and non-Windows platforms are not initial release targets. Avoid arbitrary assumptions that make future support impossible.
- Do **not** build a Windows Cloud Files API sync engine, Explorer overlay handler, or full two-pane file manager for 1.0.
- Do **not** claim that the rclone VFS cache is a dependable offline-files engine.
- Do **not** claim uniform semantics for WebDAV, SFTP, FTP, S3, and other backends.
- Do **not** use Rclone RC's highly privileged HTTP API as an unauthenticated public service.

## 2. Fixed technology choices

| Area | Decision |
|---|---|
| Language/runtime | **CPython 3.15 x64**, with 3.15.2 pinned in `.python-version` |
| GUI | **wxPython 4.3.2**, pinned in `uv.lock` as requested on 2026-10-15 |
| Python project/dependency management | `pyproject.toml`, `uv` with committed lockfile and hash-verified distribution process |
| Dependency boundaries | Domain interfaces via `typing.Protocol`; dataclasses / enums for models; no heavy dependency-injection framework |
| Local application database | SQLite (`sqlite3`), migrations with a project-owned migration runner |
| Rclone | An existing compatible **external Windows x64 executable**, selected by absolute path; no binary in the application distribution. Missing rclone leaves affected features unavailable with browsing and recheck options |
| Rclone configuration | One active binding to an rclone-resolved default file, a manually selected file used in place, or an optional private config; either unencrypted or encrypted. Rclone remains authoritative for discovery and config semantics; no mandatory copy into application data |
| Secret storage | For encrypted config-unlock passwords: **Windows Credential Manager through Python `keyring`**, typed `SecretStore`, explicit `keyring.backends.Windows.WinVaultKeyring`, same-user local persistence, no fallback. No unlock-secret storage/access for normal unencrypted operation |
| RC client | `httpx` for local, authenticated RC HTTP requests; explicit timeouts |
| Background tasks | `concurrent.futures.ThreadPoolExecutor` + subprocesses; a single GUI thread; no nested event loops |
| Events | Typed in-process event dispatcher with explicit subscriptions/disposal; no unbounded global event bus |
| Testing | `pytest`, `pytest-cov`, `pytest-mock`, `hypothesis` for parsers/validation, isolated rclone integration tests |
| Quality | Ruff (lint/format), mypy (type checking), Bandit and dependency audits, pre-commit and manually invoked local quality gates |
| i18n | English source strings, complete German catalogs per phase, Python `gettext` runtime, and **Babel/pybabel** catalog tooling and locale-aware formatting from Phase 1 |
| Packaging | PyInstaller **onedir directory** plus x64 portable ZIP for the first 1.0 release after Phase 10; neither rclone nor WinFsp is included. Earlier phases provide development builds |

**Application dependency policy:** Use CPython 3.15 x64 and wxPython 4.3.2, as requested by the user on 2026-10-15. The authorized stable-dependency refresh on 2026-10-26 selects [CPython 3.15.2](https://www.python.org/downloads/release/python-3152/); wxPython 4.3.2 remains the current stable release with its CPython 3.15 Windows x64 wheel. Pin the exact wxPython version together with Babel, `keyring`, its required Windows bindings, and other Python dependencies in `uv.lock`. Verify actual installation, native control/accessibility behavior, and standalone packaging; wheel availability alone is not runtime acceptance. Subsequent dependency updates require explicit lockfile changes and the same regression/accessibility gates, rather than an unbounded runtime update policy. Earlier dated validation reports describe their original runtime and do not establish acceptance of this update. See [the current dependency verification](archive/TESTING_THROUGH_2026-11-04.md#stable-dependency-refresh).

### 2.1 External rclone discovery, ownership, and compatibility

**No bundling means no `rclone.exe` or rclone archive in the source distribution, wheel, PyInstaller output, or portable ZIP.** btClone never downloads or installs these dependencies. Test infrastructure may install approved rclone versions in its own tool cache, which must never enter release artifacts.

**Packaging mode:** explicitly use PyInstaller `--onedir`, never `--onefile`.
Use tool-independent build paths: `dist/phase1/btClone` for the current
development package and `target/package-<id>` for isolated build work.
Keep the executable and its `_internal` directory together. Pin PyInstaller and
its hooks in `uv.lock`; use its prebuilt Windows x64 bootloader without compiler
downloads, UPX or elevation. Build into a fresh destination, preserve failed
artifacts, and verify runtime resources, external-payload exclusion and actual
English/German launches before reporting success. A missing resource, failed
build or smoke run blocks delivery; a successful build does not establish manual
accessibility or clean-machine acceptance. Phase 3 must additionally verify its
real packaged no-GUI password helper and Windows credential backend.

Discovery order and behavior:

1. Revalidate the user's previously selected absolute executable path. A broken explicit selection must be shown as broken; do not silently switch to another version.
2. On first discovery, inspect safe absolute local `PATH` entries and known Windows package-manager registration. Ignore empty/relative `PATH` entries and implicit current-directory executable search. Do not recursively scan the disk, read obsolete installation journals or execute arbitrary network-share candidates.
3. Also provide an accessible `Browse for rclone.exe` action and `Check again`. Where several candidates are present, show their paths and versions and let the user select one; use a deterministic default, not an invisible version switch.
4. Validate file existence/type, Windows executable architecture, and a bounded real `rclone version` invocation. Probe the documented command/RC capabilities needed by implemented features. Version text alone does not prove authenticity or full compatibility.
5. Persist the absolute path, discovered version, architecture, source/ownership category, last validation time, and observed file identity/hash as nonsecret metadata. An observed hash is a change detector, not provenance proof unless matched to a trusted release record.
6. Start subsequent child processes using that exact absolute executable path and a purpose-scoped environment. **Do not discard config-location inputs indiscriminately:** default discovery preserves the supported path variables, including the exact `RCLONE_CONFIG` name, as specified in Section 6. Runtime operations then use the verified bound path. Inherited password commands, config passwords, RC/debug overrides, and backend-specific environment overrides are not implicitly approved by path discovery. Never rely on a shell to resolve `rclone`.

Record tested external rclone versions, dates, test scope and limitations in `compatibility/README.md`, with links to actual integration evidence. The completed phases and retired JSON registry are historical records; no phase validator or compatibility-registry resource participates in current checks or builds. Record beta/release results against the actual source revision and artifact. Developer-only reviewed fixtures remain test tools, not runtime installation offers or portable payloads. Runtime compatibility is established through the selected executable and requested operation checks below.

- Select actual test versions through real integration tests, not guesses. Pin local verification tools independently from the user's runtime binary. Reproducible application builds do not imply a pinned user-installed rclone.
- Distinguish `Verified/tested`, `Compatible but not regression-tested`, `Unsupported`, `Missing`, and `Invalid`. A newer or different version is not automatically unsupported merely because it differs from a tested version; require its relevant feature/security probes, explain untested status, and permit only the capabilities actually established.
- Gate compatibility by the actual operation and selected protection mode. Encrypted-config operations require proven encryption and secure password delivery; normal unencrypted-config operations must not require those capabilities or Credential Manager. Both modes require secure authenticated RC for secret-bearing configuration operations. No override may bypass a capability/security requirement of the requested operation. Disable only affected actions and offer repair/selection guidance; never silently convert an encrypted config to work around incompatibility.
- Revalidate a changed binary before launching new operations, invalidate version-dependent provider/capability caches, and show a clear compatibility result. Do not disrupt existing mounts merely because an external package manager updated the executable. Never replace or roll back a user-managed installation automatically.
- 1.0 provides detection, existing-rclone selection, file browsing, validation and rechecking. All installation, updates, repair and removal remain with the external owner. No app-assisted installation, maintenance or rollback workflow is provided.

### 2.2 Dependency detection and existing-rclone selection

Only detect installed dependencies. The native **Tools > Installations** dialog lists detected rclone executables with paths, versions and validation states, provides **Use selected rclone**, **Browse**, **Check again** and selectable **Details**, and displays WinFsp's independently detected runtime state. A native file picker accepts an existing rclone executable and validates it before saving selection. Closing the dialog restores focus.

Missing rclone blocks operations that require it, while preferences, dependency checks and the selector remain usable. Missing WinFsp blocks mounting only; configuration management and non-mount transfers remain available with a usable rclone. Explain that dependencies must be installed outside btClone, with official instructions available through Help. Recheck after external installation or repair. An unavailable saved executable never silently switches to another installation.

WinFsp discovery reads the relevant Windows registry views and checks actual local runtime files, version and x64 architecture. Registry presence or runtime detection alone does not establish that mounting works; real filesystem readiness remains a separate mount check. btClone and rclone remain unelevated. Do not download, extract, install, update, repair or uninstall dependencies, invoke installers/UAC, or modify global `PATH`.

Dependency discovery uses PATH and Windows registration, direct validation of the saved executable and manual selection. Obsolete installation journals are ignored; there is no legacy installer adapter, model or fixture generator. Never resume or reconcile historical installer runs, remove staging files, or change existing components as part of detection. No installation journal is created. Existing binaries and evidence remain untouched.

**Dependency states:** `Not checked`, `Checking`, `Missing`, `Ready`, `Invalid`, `Unsupported` where capability checks establish it, and `Failed`. All states reflect actual observations. Detection status uses persistent native text and selectable details; it has no download/installation progress or restart-completion claim.

### 2.3 English/German localization with Babel — P1 from Phase 1

Use the standard gettext PO/MO catalog model with Babel tooling, rather than parallel hard-coded English/German dictionaries. Babel provides extraction, initialization, update, and compilation; Python `gettext` loads compiled catalogs at runtime [R5–R7].

**Language behavior:** English is the canonical source language and fallback. Ship German (`de`) for every implemented application-owned string from the first phase onward. Settings offer `System default`, `English`, and `Deutsch`. Resolve German regional variants to `de`, English variants to source English, and unsupported languages to English. Initialize the translation service before creating widgets. Persist only the language preference, not translated state values. A language change takes effect after a user-controlled application restart in 1.0; never restart automatically or interrupt active mounts merely to change language. Keep both the language-selection control and restart notice accessible.

**Catalog and code rules:**

- Domain: `btclone`. Source template: `src/btclone/resources/locale/btclone.pot`. German source catalog: `src/btclone/resources/locale/de/LC_MESSAGES/btclone.po`. Compile the corresponding `.mo` into build/runtime resources.
- Version-control the extraction configuration, POT, and PO. Generate MO files during preparation/build; do not maintain two independent translation sources. Document running catalog compilation before the source application; packaging must compile and include catalogs automatically.
- Use a small translation service and literal English strings with `_()`, `gettext`, `ngettext`, and `pgettext` as appropriate. Avoid translating at module import before a locale is selected. Keep domain models and error codes language-neutral; convert them to text at the presentation boundary.
- Translate labels, menu captions, dialog titles, help, tooltips, accessible names/descriptions, dependency detection states, validation messages, security warnings, recovery guidance, empty states, error summaries, and notification text. Menu mnemonics may differ by language; keyboard shortcuts must remain consistent.
- Use "Remote"/"Remotes" for rclone configurations' remote definitions throughout
  English application text, including menus, setup, help, tests and diagnostics.
  Reserve "connection" for actual network connections, not remote definitions.
- Use "Verbindung"/"Verbindungen" for remotes throughout German application text,
  including help, errors and diagnostics. Label backend selection "Verbindungstyp",
  never as a file storage location. Preserve technical keys and user-defined names.
- Translate the complete sentence, then interpolate **named** placeholders. Do not wrap f-strings or concatenate translated sentence fragments. Use `ngettext` for counts, translator comments for context, and tests for matching placeholders/plural forms. No sensitive value belongs in a translation message or catalog.
- Use Babel for display formatting of numbers/dates where appropriate. Keep database values, timestamps, JSON, rclone option names/values, file paths, and protocol serialization canonical and locale-independent. Never pass localized decimal commas or translated backend keys to rclone.
- Treat dynamically supplied rclone provider labels/help and upstream error details separately: static Babel extraction cannot translate arbitrary runtime metadata. Provide a version-aware curated translation mapping for tested common backend fields, including WebDAV, SFTP, FTP, and crypt, without hard-coding the full provider list. Preserve original technical keys and offer the original help text. Unknown provider text falls back explicitly to English; do not claim all third-party metadata is translated and do not call an online translator at runtime.
- Put a translated application explanation above sanitized original technical diagnostics. Machine-oriented log codes may remain English; the Activity presentation and user recovery instructions must be translated.
- Resolve packaged catalogs using resource-aware paths, never the current working directory. Align wx locale behavior/catalogs for built-in controls where supported and verify actual native dialogs in both languages. Keep any required wx locale object alive. A missing/corrupt app catalog falls back safely to English with a diagnostic, but is a release-test failure, not accepted translation coverage.

**Required developer workflow** (from the repository root; pin Babel in the project lockfile):

```ini
# babel.cfg
[python: **.py]
encoding = utf-8
```

```text
uv run pybabel extract -F babel.cfg --add-comments=TRANSLATORS -o src/btclone/resources/locale/btclone.pot src/btclone

# Run init once when the German catalog is first created, not on every update.
uv run pybabel init -D btclone -i src/btclone/resources/locale/btclone.pot -d src/btclone/resources/locale -l de

# After source strings change, update and edit/review the German PO.
uv run pybabel update -D btclone -i src/btclone/resources/locale/btclone.pot -d src/btclone/resources/locale -l de
uv run pybabel compile -D btclone -d src/btclone/resources/locale --statistics
```

Provide a single documented project command/script that checks extraction drift, catalog parsing, placeholders, plural forms, untranslated active entries, and fuzzy entries. **Compilation alone is not the coverage check.** The manually invoked local quality gate must reject missing/fuzzy German translations for application-owned strings introduced in a completed phase; never compile fuzzy entries with `--use-fuzzy` to hide unfinished work. Ignore only nonsemantic generated timestamp changes when checking reproducible extraction.

Every phase's completion evidence includes English and German UI behavior, catalog validation, and the German expansion/focus/accessibility checks for its new controls. The final packaged release must contain and actually load the German catalog.

## 3. Functional feature matrix

### P1 — Version 1.0 foundations: usable and safe remote/mount manager

**Remote management**

- Discover and edit existing remotes, and create, test, rename, duplicate, and delete remotes.
- Present all backend types exposed by the selected compatible rclone version, not a hard-coded service list. Support dynamically defined field types, defaults, allowed values, secrets, validations, help text, and advanced options.
- Drive backend setup from `rclone config providers` and rclone's documented **noninteractive** config create/update continuation protocol, implemented primarily via **authenticated local RC JSON calls** so that plaintext backend credentials never appear in process arguments. Support OAuth browser-based authorization and reauthorization without displaying tokens.
- Provide a backend connection test (a safe, read-only operation, such as `lsd`/`about` where supported); clearly distinguish authentication failure from an unsupported capability or an empty remote.
- **Use existing configs in place — P1:** default to `Use rclone configuration`, obtaining its path from the selected binary's `rclone config file`. Also offer a native file picker for another existing file. Display the actual path/protection and, after initial consent, load and manage that same file. No import, copying, relocation, encryption conversion, or password rotation is required. `Import a private copy` remains a separate optional operation that leaves its source unchanged. Follow Section 6 for changed paths, shared writers, and permissions.
- Keep a normalized view of standard backend settings, with clearly marked advanced options and a raw-configuration *read-only, redacted* diagnostic view.

**Configuration protection and secrets — explicitly P1**

- Create, detect, validate, edit, use, back up, export, and restore **both unencrypted and encrypted rclone configuration files**. Show the actual protection mode and distinguish it from validation/unlock status. Encryption is optional; support it fully without making it a prerequisite for normal unencrypted operation.
- Directly open a plaintext or encrypted existing file **without conversion or copying**, preserving its current password and backend settings. Optional imports preserve protection by default; protection changes in either direction require explicit consent and verification. Distinguish a live file intentionally edited in place from an import source that must remain unchanged. Never promise secure deletion of old plaintext files/backups.
- For encrypted configs, store the config-unlock password in Windows Credential Manager through `keyring` and support same-user, same-computer login autounlock. Missing credentials require recovery, not a silently generated replacement. Unencrypted configs use no unlock password, helper, or credential entry; credential-store failures must not block their routine operation.
- Provide mode-aware **export/backup**, restore, and recovery guidance. Unencrypted copies need no config-unlock password but contain sensitive backend settings. Encrypted copies require the corresponding password; manager settings/credential identifiers do not transfer it to another computer. Register a recovered password with the destination Credential Manager only for encrypted use and after consent/validation.
- Create, edit, validate, rename, and delete `crypt` remotes; choose an underlying remote/path; configure filename/directory-name encryption and password/password2 options offered by the pinned version.
- Warn before reconfiguring an existing crypt remote's passwords or filename encryption: changing these values can make existing remote content inaccessible.
- Distinguish **configuration encryption** (protects secrets in `rclone.conf`) from **crypt backend encryption** (encrypts cloud file content/names). `rclone obscure` is **not** secure encryption.
- Check for dependency chains when renaming or deleting a base remote used by `crypt`, `alias`, `chunker`, etc. Prevent silent breakage and show dependent remotes.

**Mount management**

- Detect the presence, version and runtime files of WinFsp as specified in Section 2.2. Explain that a missing or invalid runtime must be installed/repaired outside btClone, then rechecked. Runtime detection is not a mount-readiness test.
- Mount/unmount/remount individual remotes to free drive letters, automatically assigned letters, or valid local **folder mountpoints**.
- For a manual drive-letter target, show a native list of currently free D:–Z:
  letters instead of a text field. Refresh on entering this mode and on explicit
  request, preserve still-free selections, and require a new choice when a saved
  letter is unavailable. The list is a snapshot; mount preflight still checks
  and reserves the target. Folder targets retain their path field and picker.
- Support **disk/fixed-drive mode** and **network mode** for Windows drive-letter mounts. Folder mountpoints are **fixed-disk mode only**; the UI must disallow network mode for a folder mountpoint.
- Check target collisions, reserved drives, path validation, duplicates, invalid characters, and permissions **before** attempting a mount.
- Explicitly display that the Windows mount is created in the **current unelevated user's session**, since an elevated mount may not appear in ordinary Explorer.
- Support `off`, `minimal`, `writes`, and `full` VFS cache modes; cache directory, maximum size, maximum age, minimum disk-free reserve, cache polling, write-back delay, directory cache time, poll interval, buffer and advanced options.
- Offer sensible, tested presets (`Conservative`, `General purpose`, `Read-only`, `Custom`); never silently override the user's choices.
- Maintain a unique per-mount cache hierarchy; never run two overlapping writable mounts with the same VFS cache path.
- Start at user login, selectively auto-mount profiles, and recover from process failures/network interruptions with capped exponential backoff and no restart storm.
- Detect readiness and distinguish `Starting`, `Mounted`, `Degraded`, `Recovering`, `Stopping`, `Stopped`, `Failed`, and `Needs user action`; a running PID alone is not proof of a healthy mount.
- Stop gracefully. Report blocked unmounts and cache write-back status; warn before a forced stop that could risk in-flight writes.
- Offer per-mount `Open in Explorer`, `Refresh directory cache`, `Show details`, `View log`, and `Unmount` actions as appropriate.
- Explicitly show **limitations of remote change detection**: polling works only on supported backends; otherwise updates may remain hidden until cache expiry or a manual VFS refresh.

**Desktop UX and diagnostics**

- Accessible native main window, menu bar, keyboard accelerators, remote list, mount list, details, settings, context menus and modal dialogs.
- System tray icon/menu with mount state and start/stop/restart actions. All tray actions must also be available in the main window using the keyboard.
- Closing the window minimizes/hides to tray by user preference; **Exit application** is a separate, explicit command. Define what happens to mounts and warn if operations may be interrupted.
- Persistent app/mount settings (not plaintext Rclone secrets), user-friendly errors, sanitized rolling logs and reviewable diagnostics.
- Single-instance UI behavior; opening a second instance activates the existing UI rather than independently writing the same configuration.
- Native keyboard navigation, complete English/German application-owned UI text via Babel/gettext, and a full NVDA manual acceptance pass in both languages.

### P2 — Version 1.0 completion: transfer and automation management

- Rclone `copy`, `move`, and **one-way `sync`** with source/destination selection, local-to-remote, remote-to-local, and remote-to-remote operations.
- Per-job progress, throughput, ETA where actually available, cancel, result, retry, history and errors.
- Mandatory preview / `--dry-run` option with deletion summary before destructive sync or move; conservative defaults and explicit confirmation.
- Task scheduling at login, at time intervals, daily times, and on user-selected events; persisted jobs and deduplication/locking to prevent overlapping runs.
- Transfer filters, excludes, read-only preflight, bandwidth limits, concurrency, backup-dir/versioning where supported, and checksum/integrity checks.
- Clear cache visibility: cache usage, current upload queue, failed writes, pending transfers, safe refresh/forget, and diagnostic actions via supported RC/VFS methods.
- Backend capability detection and adaptation for polling, modtime, hashes, server-side operations, and storage capacity; show unknown rather than make unsupported assertions.
- Read-only dependency revalidation and explicit selection of an existing compatible rclone. All external installations remain with their owner.
- More advanced diagnostics and notification preferences, including quiet mode for screen-reader announcements.

### P3 — Version 2.0+ / separate design decisions

- Bidirectional `bisync` with a **separate safety specification** covering initial resync, conflicts, deletion thresholds, interruption recovery, backups, and dry-runs. Never expose it as a casual toggle.
- Native two-pane remote file manager, remote links where supported, remote search, and advanced workflows.
- Selective offline availability, pinning, prefetching, and offline mutation queue **only with a separately designed sync engine and conflict semantics**; do not relabel VFS caching as offline sync.
- Sophisticated job dependencies and conditional triggers (network state, changed files, idle system).
- Explorer integration with **dynamic file-context-menu entries**. Implement **outside Explorer in the main Python app** for most work, with a deliberately tiny **native Rust COM DLL** for the shell integration; do not host Python in `explorer.exe`. Use `IExplorerCommand`/`IEnumExplorerCommand` and current Windows 11 packaging/registration rules (for example, sparse package where required). Communicate using versioned, same-user authenticated IPC, and generate menus from a cached, sanitized snapshot without synchronous network calls. The DLL is a *separate future component*, not a switch away from Python/wxPython.
- Linux/macOS ports via replacement adapters for mounting, platform-approved `keyring` credential storage behind `SecretStore`, startup, menus, and Explorer-specific features. Windows 1.0 must not auto-select a non-Windows credential backend.

## 4. UI navigation and keyboard contract

Design a **standard native application**, not a website or a drawing canvas. Use `wx.Frame`, native `wx.MenuBar`, `wx.Notebook` or a similarly proven tabbed layout, `wx.ListCtrl` in report mode for primary lists, ordinary `wx.Dialog`, `wx.TextCtrl`, `wx.Choice`, `wx.CheckBox`, `wx.Button`, `wx.StaticText`, and accessible file/folder pickers. Avoid custom-rendered trees, owner-drawn list rows, icon-only controls, ambiguous toolbars, and constantly changing focus.

### Main window

- **Selectable overview (2026-10-28 refinement):** show dependency status, setup
  guidance and configuration status in one labelled native read-only multiline
  text field, as in Installation details. Preserve keyboard selection/copying
  and focus during background updates. Detected WinFsp reads Installed without
  the mounting-not-tested notice; actual mount readiness checks remain separate.
  Show generic dependency setup guidance only for unselected/missing rclone or
  missing WinFsp; omit it while initially checking and when both are ready.

- **Preferences pages (2026-10-21 refinement):** place the global shortcut field,
  recording/default actions and shortcut status on a dedicated native
  `Keyboard shortcuts` tab (`Tastenkürzel` in German). Keep language, login
  startup and close behavior on `General`. Preserve drafts across page changes
  and shared OK/Cancel/Apply semantics. Use native notebook focus/navigation:
  Left/Right changes tabs while focus stays on the headers; Tab enters page
  controls. Leaving the shortcut page cancels recording. Validation errors reveal
  the shortcut page and field; save status stays visible on either page.
- **Tabs or equivalent native navigation:** add `Remotes`, `Mounts`, `Transfers`, and `Activity` only when their corresponding workflows are implemented. Phase 1 initially has functional dependency/status and Activity views, with working preferences. `Transfers` is absent until Phase 9, not a demo or empty future-feature screen.
- **Preferences dialog (2026-10-21 refinement):** use a separate resizable native dialog through `Tools > Preferences...` and `Ctrl+,`, also available from the notification-area menu. Remove the main-window preferences tab. Follow the btText OK/Cancel/Apply pattern: persist on the serialized worker, close on OK only after success, retain the dialog and draft on failure, and discard only changes since the last successful Apply on Cancel/Escape/window close. Focus starts on the language choice and returns to the invoking control. Keep saved language/startup/close preferences authoritative, block dismissal during a pending save and preserve explicit registration-repair consent.
- **Dependency setup presentation (2026-10-13 refinement):** open the installation selector at startup only when no rclone selection is saved or the saved executable fails revalidation. Revalidate a saved choice in the background even when Remotes is the active tab; a ready selection must not open the dialog or move focus. Missing WinFsp alone must not open the rclone selector. Keep selection available through `Tools > Installations`. Closing it restores focus; subsequent refresh, selection completion, and rechecks must not reopen it. Display ordinary selector status as native static text; the overview uses the selectable field specified above. Expose selectable paths/check evidence through an explicit Details command. Keep Activity selectable. Offer existing-rclone selection, Browse, Check again and Details only; missing dependencies have honest external-setup guidance. Keep checks asynchronous.
- **Remotes list columns:** Name, Backend, State/validation, Content encryption (`crypt` or none/unknown). The focused 2026-10-17 UI refinement removes the repetitive Notes column; see [layout evidence](UI_LAYOUT.md#remote-list-without-repetitive-notes-2026-10-17). Show **Configuration protection** separately at the config level (`Unencrypted` or `Encrypted` plus validation/unlock status). Do not use one ambiguous Encryption label for both concepts or expose secrets.
- **Configuration source (from Phase 3):** expose the active source (`Rclone default`, `Selected file`, or `Private configuration`), full selectable path, existence/access/validation status, and protection separately. Native actions cover `Use rclone configuration`, `Choose configuration file`, `Import a private copy`, `Create configuration`, and `Reload configuration`; implemented actions have real effects. Explain that edits to an in-place file also affect other rclone clients using it. Configuration switching uses the guarded workflow in Section 6.
- **Mounts list columns:** Name, Remote, Mountpoint, Mode, Status, Write-back queue/summary if available, Autostart.
- List actions use native main/context menus with keyboard alternatives. The Remotes view retains its Add and Details buttons; the focused 2026-10-17 Mounts refinement removes the redundant button row. Details remain available through the menus and Enter. Use native labelled controls in dialogs, not a custom grid. See [layout evidence](UI_LAYOUT.md) and the dated Mounts-tab entry in [phase status](PHASE_STATUS.md).
- Standard **File**, **Remote**, **Mount**, **Tools**, **View**, **Help** menus. Every toolbar/context-menu action has a conventional menu or keyboard alternative.
- Right-click context menus for remotes, mounts, and job rows; `Shift+F10` and the **Application/Menu key** must open the **identical** menu for the focused selection. On empty space show only actions that make sense; do not accidentally use the previously selected row.
- Context-menu actions must adapt dynamically to state and selection; invalid actions are disabled with a helpful explanation in Details/help, or absent consistently.

### Required shortcuts (do not override standard editing keys)

| Shortcut | Action |
|---|---|
| `Ctrl+N` | Create remote |
| `Ctrl+E` | Edit selected remote |
| `F2` | Rename selected remote |
| `Ctrl+M` | Create mount from selected remote |
| `Ctrl+R` | Refresh selected list / remote metadata (not a destructive full rescan) |
| `F5` | Refresh status of active view |
| `Delete` | Delete selected remote or mount profile, with an explicit confirmation |
| `Enter` | Open details / default action, never silently delete or unmount |
| `Shift+F10` / Menu key | Selection context menu |
| `Ctrl+L` | Open sanitized logs/activity |
| `Ctrl+,` | Preferences |
| `F1` | Context-sensitive Help |
| `Ctrl+Q` | Exit application through the safe-stop workflow |
| `Alt+F4` | Standard close-window behavior (respect chosen close-to-tray setting) |

- Show accelerators in menus. Allow normal Alt-letter menu access. If an accelerator conflicts with a native text control, let normal text editing win.
- `Escape` cancels a dialog or menu only; do not cancel running tasks unless explicitly requested.

## 5. Accessibility specification — release blocking

**Test with NVDA on Windows using keyboard alone**, initially at system-recommended scaling and later at high DPI. Perform a smaller JAWS smoke pass where available. The app must remain useful with high contrast, dark/light themes, and without interpreting colors or icons.

### Controls and accessible properties

1. Every input has a persistent **visible label**; use native wx control relationships and programmatic names where needed. Do not rely on placeholder text or tooltips as labels.
2. Custom/compound controls require verified accessible **name, role, state, value, and focus**, or must be replaced with native alternatives. `wx.Accessible`/MSAA is a fallback for Windows-specific problems, not a reason to build custom controls indiscriminately.
3. Screen-reader output must identify a row as a unique entity, with its current status and important columns. Test selected/unselected and multi-selection announcements.
4. Keyboard Tab navigation follows visual/logical order; focus is visible and restored to the launching control after a dialog closes or an item is removed.
5. Status updates should be reflected in persistent text/list state. Avoid unsolicited focus changes, modal progress dialogs, or excessive screen-reader speech for every progress percentage.
6. Critical background changes appear in a **reviewable Activity log** and, when necessary, a **small number of deliberate notifications**. Only interrupt speech for user-action-required errors.
7. Password fields must announce their labels and purpose without exposing content; allow explicit show/hide where appropriate and with accessible state.
8. Present errors as selectable text with **Summary**, **Details**, and an action/recovery hint. Avoid errors consisting only of numeric codes.
9. Any verification/conflict/warning dialog offers clear, default-safe actions; destructive actions are never the default button.
10. No controls that function only on hover, drag-and-drop, color, pointer gestures, or invisible toolbars.
11. Preserve text size under Windows display scaling and make dialogs resizable if content is substantial; no clipped labels.
12. The portable app's first-run experience and dependency detection and selection flows must meet the same keyboard and NVDA expectations.

### Mandatory manual NVDA acceptance script (apply relevant steps in each phase)

- Start application without the mouse; NVDA identifies the main window and active tab.
- From Phase 3, select the rclone-discovered existing configuration without importing it, hear/copy the actual path and source, open a manually selected file, reload an external edit, and handle a missing/changed/read-only source entirely by keyboard. Test encrypted and unencrypted files, source switching, and default-location changes at login in English/German. Do not speak secret fields when describing a source.
- Navigate every main list with arrows, Home/End, and Tab; NVDA reads remote/mount names, status, relevant columns, and selection changes.
- Create a WebDAV remote with keyboard only, including credentials and connection test; verify no secrets are spoken outside password entry.
- Create an SFTP remote with SSH options and an FTP remote; backend-specific dynamic dialogs remain fully accessible.
- Create a `crypt` remote referencing another remote; edit it and hear clear warnings when changing crypt settings.
- Create and import an unencrypted config, acknowledge its protection warning, and exercise save/restart/backup/restore without a config password prompt or credential-store requirement. Test encrypted unlock, bad password, missing/deleted credential, unavailable backend, recovery/re-registration, and fresh-login autounlock. Enable/disable configuration encryption and verify clear confirmation, failure rollback, and actual resulting state. Run these checks in English/German without speaking secrets in ordinary status announcements.
- Add/start/stop a mount from the keyboard, switch between disk/network modes, and inspect status and errors.
- Open the same contextual commands through both right-click (tester can use pointer) and `Shift+F10`/Menu key; focus remains predictable.
- Produce a failed mount; review and copy error details entirely with the keyboard.
- Let a background status update happen while typing in another field; typing focus and cursor do not move.
- Minimize to tray and restore using **keyboard-accessible** UI, not solely a tray-icon mouse interaction.
- Change UI scaling (100%, 150%, 200%) and high contrast; all important text remains available.
- Record NVDA speech/behavior in a checked-in accessibility test log. Document exceptions as **release blockers**, not cosmetic issues.

Automated unit tests alone do **not** satisfy this section. Apply the relevant checks to the current phase; future unimplemented workflows are not pretend-tested. Phase 8 covers its implemented desktop workflows; the complete release script, extended for transfers and scheduling, is mandatory for Phase 10. Add keyboard/NVDA checks for dependency selection, file-picker cancellation, missing/invalid executables, both UI languages, locale restart, and missing/corrupt catalog recovery. Accessibility is verified on the **packaged binary**, not only the Python development environment. A packaging smoke path starts in Phase 1 and is extended with the password helper in Phase 3.

## 6. Secure configuration and Windows Credential Manager design

### Configuration sources and rclone-owned discovery — P1

**User requirement:** use an already existing rclone configuration directly. Default-path selection belongs to rclone, not to an application-maintained list of guessed locations. Import is optional and is not a synonym for opening a file.

Keep `ConfigSourceMode` separate from `ConfigProtectionMode` and from ownership/access state:

| Source mode | User-facing choice | Behavior |
|---|---|---|
| `RCLONE_DEFAULT` | `Use rclone configuration` — default for a new manager setup | Ask the selected external rclone for its effective configuration path, validate the result, and use that same file in place. |
| `EXPLICIT_PATH` | `Choose configuration file` | Use the chosen file directly at its existing path. No copy or move; subsequent launches do not fall back to a different file. |
| `MANAGED_PRIVATE` | `Create private configuration` / `Import a private copy` | Optional independent configuration under application data. Only this mode uses the former mandatory private path. Its source, if any, remains unchanged. |

All three source modes support plaintext and encrypted files. Version 1.0 has **one active config binding at a time**, not simultaneous multi-config operation. Retain inactive identities only as necessary for existing profiles, backup history, and credential recovery; do not add a speculative multi-config manager.

**Discovery contract:**

1. After executable selection, invoke that exact absolute executable with `config file` and `--ask-password=false`, **without an application-supplied `--config` in `RCLONE_DEFAULT` mode**. Use `shell=False`, bounded output/time, no interactive stdin, and the ordinary unelevated user's context. The command reports a location [R16]. Use a version-tested parser for its actual output; do not invent a `--json` flag or infer the path from an error, remote list, or config dump. A locked encrypted config must not require keyring or an unlock password merely to discover its path.
2. Preserve legitimate location inputs for the probe: the exact `RCLONE_CONFIG` variable when present, and relevant user-profile/home/AppData/XDG variables used by the selected version. Distinguish **unset from present-but-empty** values. Use the validated launch working directory for relative inputs and record the resolved absolute result. Do not rewrite global/user environment variables. `RCLONE_CONFIG` is a path selector, not `RCLONE_CONFIG_PASS` or arbitrary `RCLONE_CONFIG_*` credentials. Strip inherited unlock commands/passwords, unsafe RC/debug/dump overrides, and unapproved backend overrides. Do not execute a shell profile, batch wrapper, or password command to find a file.
3. Let rclone decide among its standard, portable, legacy, and environment-selected locations; do not reproduce that precedence in Python [R17]. Do not scan the disk, prefer a private app path over its answer, or create a competing `rclone.conf` beside the executable. `rclone config paths` may supplement diagnostics only when tested; it does not justify guessing a different config path.
4. Treat path discovery, file existence, readability, protection, successful unlock/parse, and write capability as **different results**. A reported path or successful probe is not evidence that a usable file exists. Recognize memory-only/special outputs such as `NUL` as not a persistent existing config. Reject malformed or unsafe results, handle Windows spaces/Unicode and reparse targets, and provide actionable native errors rather than silently treating an invalid source as empty.
5. Discovery/selection must not create, truncate, encrypt, decrypt, rotate, or rewrite the configuration file. Do not run `rclone config touch`, `config create`, or `config encryption` as a probe. Upstream path initialization can create a missing containing directory [R18]; test/document this distinction rather than promising zero filesystem side effects. If no config exists at the reported path, offer explicit creation there, choosing an existing file, optional private setup, or cancellation. A missing previously used file is a recovery state, not permission to create an empty replacement.
6. On first successful discovery show the real path, current protection, and the meaning of using/editing it in place; then obtain `Use this configuration` consent. Opening/registering an existing file alone must leave its bytes, protection, password, and permissions unchanged. Use read-only metadata validation first; any later backend operation that may refresh tokens follows the disclosed write policy below. For encrypted use, validate/register the existing unlock password through keyring without automatically replacing it. Plaintext use requires no credential operation.
7. Persist a stable `ConfigBinding` with source mode, selected or last-confirmed path, config UUID, ownership, validated working-directory/path context, and nonsecret discovery/access evidence. Re-run default discovery at application startup, explicit recheck, and after executable/location-context changes. If it resolves to a different file or a formerly present file disappears, pause new config-dependent work and ask the user to confirm/rebind or explicitly retain the previous path. Never silently switch between two files with matching remote names. Running processes retain their original binding.
8. After resolution/consent, create an immutable operation context and pass the **same verified absolute path as `--config`** to manager-owned config controllers, mounts, tests, automounts, and later jobs. This freezes the rclone-chosen file for the operation; it does **not** copy it or replace rclone's discovery algorithm. Remove conflicting inherited path selectors from those execution environments. Revalidation is shared, not separate path guesses in each adapter. On startup/rediscovery, the `RCLONE_DEFAULT` choice still asks rclone again; an explicit/manual/private source stays pinned.
9. An explicit selection takes precedence only because the user chose it. It must not fail over automatically when unavailable. Explain that a config used by a terminal-only wrapper or shell-local variable may not be discoverable from a login-launched GUI; offer direct file selection and `Use this file explicitly`. Do not read/execute arbitrary shell startup scripts to simulate a terminal environment. Preserve a tested nonsecret working-directory context for relative referenced paths and never silently reinterpret them relative to the manager installation.

**Existing-file ownership, live changes, and switching:**

- `RCLONE_DEFAULT` and `EXPLICIT_PATH` designate externally shared configurations, even when the manager explicitly creates a new file there. `MANAGED_PRIVATE` designates an application-private live file. Selecting an external file does not transfer ownership, authorize deletion during cleanup, or permit unsolicited permission changes. Detaching a binding removes neither its file nor its cloud content. Private copies are independent, not automatically synchronized replicas.
- Report read access, write/replace capability, containing-directory access, and risky ACLs honestly. Do not elevate or rewrite an existing file's ACLs without explicit permission. Inadequate permissions should lead to repair guidance, safe nonmutating inspection, or an optional private copy; a private copy must not become the compulsory normal path. A filesystem-readable file is not necessarily safely writable.
- Disclose that live edits and rclone token updates affect the shared original. A read-only cloud mount is **not** a guarantee that its local configuration never changes. Token-based backends may need config writes [R17]. Do not advertise generic read-only-config operation without verifying the backend; block affected writes/refresh-dependent operations when they cannot work, while preserving safe inspection.
- `Reload configuration` re-reads the actual file through rclone, preserves selection where possible, revalidates protection and dependency/profile references, and flags removed/renamed remotes instead of inventing empty lists or silently retargeting profiles. Use change detection plus a generation/hash check before manager-requested mutations. Refresh or recreate stale config controllers before edits; do not save a cached full-file image over another client's changes. Active mounts do not magically adopt externally edited settings: indicate restart/revalidation requirements and obtain consent before interruption.
- Serialize manager-owned writes, coordinate controller/mount token writers where required, and keep mode-preserving backups for manager-requested changes. An application mutex or file watcher does **not** provide universal locking of external editors, other rclone processes, or their automatic token refresh. Test observable conflicts, recheck after a write, report residual race limits, and stop/defer operations whose safety cannot be established. Never promise conflict-free concurrent editing. External changes are not automatically attributable to an error or to the manager.
- Routine configuration/remote Save authorizes writing to the selected binding without another configuration-path confirmation. Keep binding/revision checks, mode-preserving backups and conflict-aware publication. Full-file restore, password/protection changes, or replacing an external file outside routine Save require an explicit shared-file-impact confirmation and a verified quiet write window. Safely quiesce manager-owned writers, ask the user to stop independent writers when necessary, and defer rather than kill unrelated processes or overwrite newer state. Preserve unrelated fields and current tokens. Do not claim a file hash makes a multi-process commit atomic.
- Keep the existing confirmed binding, profiles, backups, and credential generations until a replacement binding is validated. Switching the active source requires a safe idle boundary: no new launches; gracefully stop affected manager-owned workloads with consent and pending-write checks; then validate and commit the selected binding. Cancel/failure leaves the previous binding intact. Bind remote/mount/job IDs to config UUIDs; matching remote names across configs are not interchangeable. Do not discard old profiles or credentials simply because the active source changes.
- Preserve relative paths, external key-file references, and rclone-provided config-directory semantics. Do not normalize a live file by reconstructing it from only GUI-known fields. Backups capture its existing bytes/protection; source files remain byte-unchanged on mere selection. Explicit rclone saves can affect formatting/comments depending on the selected version, so verify preservation behavior and do not promise byte-identical edits. Symlink/reparse targets and replacement semantics require tests; never replace a link with an unrelated plain file as a shortcut.
- Existing installations of the manager keep their already-working private config and credential UUIDs on upgrade. Migrate metadata to `MANAGED_PRIVATE`, expose the new default/explicit choices, and let the user switch. Do not silently redirect an established installation to a newly discovered external config, delete its private file, or merge two configs automatically.

### Active configuration, ownership, and paths

Use the single **active `ConfigBinding`** as the source of truth for the live path. In the default workflow this is the original file reported by rclone; in explicit mode it is the user-selected file. `%APPDATA%/btClone/rclone.conf` is only the optional `MANAGED_PRIVATE` path. Keep nonsecret application state at `%LOCALAPPDATA%/btClone/` (SQLite, logs, runtime status), restricted mode-preserving backups under its `config-backups/<config-uuid>/` hierarchy, and VFS caches at `%LOCALAPPDATA%/btClone/cache/<mount-id>/`. The config may be unencrypted or encrypted. Establish/recheck restricted ACLs on new application-owned sensitive artifacts; inspect existing external-file permissions without silently changing them. Stage replacement candidates on the target filesystem when needed for tested replacement semantics, with approved permissions and cleanup. Do not insist that external configs, symlinks, or all staging paths live under application data.

- For an encrypted config, its unlock password is persisted **only in Windows Credential Manager through `keyring`**, never SQLite, JSON, the registry, or an application-owned password file. For an unencrypted config, no unlock password exists. Application metadata may hold protection state, nonsecret credential references where applicable, and transaction records, never password values or an additional password blob.
- Backend passwords, OAuth tokens, and crypt settings remain in rclone's configuration in the representation its supported APIs require. In unencrypted mode this file can contain directly usable or reversibly obscured credentials; it is intentionally not encrypted at rest by this application. Do not replace required values with masks, move all secrets to keyring, or pretend `rclone obscure` is secure protection [R15].
- Treat the explicitly accepted unencrypted active config, its necessary restricted transaction files, and user-authorized plaintext backups/exports as a **narrow, tracked storage exception**. Do not make plaintext dumps, debug snapshots or arbitrary extra copies. Keep manager settings and all other outputs secret-free in both modes. This exception never permits writing the config-unlock password to disk.
- When encryption is selected, use **rclone's supported config-encryption mechanism**, not custom encryption. Prefer a long randomly generated password for a new encrypted config; preserve an imported password unless the user chooses a verified rotation. Explicit generation shows the new password once in a native labeled, selectable field with secure-storage guidance, then returns to masked inputs. Clear the display before destruction; validation/submission must not show it again. Validate Windows/backend size and encoding limits before storing; never truncate, split, or silently transform passwords.
- Keep the typed `SecretStore` and one production `WindowsCredentialStore` adapter. Operations are store/retrieve/delete by validated `CredentialReference`, not application-level encrypt/decrypt. Initialize Windows/keyring dependencies only when a credential operation requires them; backend failure must not prevent the app from opening a verified unencrypted config.
- The previous direct-DPAPI design stays superseded: no `dpapi.py`, custom secret envelope, direct `CryptProtectData` / `CryptUnprotectData`, or second encryption layer around values passed to Credential Manager. The unencrypted-config option is not a fallback store for encryption passwords.
- Never log config dumps, RC secret-bearing output, tokens, private keys, crypt passwords, or credential values. Recovery-password reveal/export requires a separate explicit user action and warning; diagnostics exclude secrets regardless of protection mode.

### Configuration protection modes and runtime contract — P1

Use an explicit `ConfigProtectionMode` with `PLAINTEXT` and `ENCRYPTED`. Keep validation/runtime states such as `Not configured`, `Ready`, `Locked`, `Invalid`, `Unavailable`, and `Changing protection` separate. A missing credential, empty/missing file, failed read, or unknown format does **not** prove that a config is unencrypted.

| Behavior | Unencrypted configuration | Encrypted configuration |
|---|---|---|
| Discover/open/create/import/use | All source modes; existing plaintext stays in place unless copying is explicitly selected | All source modes; retain the existing path/password/encryption unless explicitly changed |
| Config-unlock password | None; do not generate or request one | Required; persisted through the explicit Windows keyring backend |
| Active credential reference | `None`; old references may remain solely for encrypted backups/transactions | A validated reference for the active encrypted generation |
| Ordinary rclone launches | Verified active-binding `--config`; no password helper or password-related environment overrides | Verified active-binding `--config` plus the scoped password helper |
| Routine backup and restore | Restricted same-mode copy; no keyring prerequisite | Encrypted copy with its required password-generation reference |
| Login automount and later jobs | Supported without config-unlock prompts or credential-store access | Supported when the appropriate saved credential is available |
| Remote/content encryption | Normal and `crypt` remotes work; stored crypt secrets are not protected by config encryption | Normal and `crypt` remotes work; config encryption also protects stored settings |

- **Choice:** select the source first, then validate its actual protection. New-config setup offers `Encrypted (recommended)` and `Unencrypted`; opening an existing file preserves its current mode/password without forcing a new encryption choice. Optional imports default to the source mode. Explain plaintext exposure once on initial acceptance and retain an accessible status, not repeated prompts on every save/mount/login. Translate source controls, warnings, and protection changes through Babel.
- **Detection:** validate the actual file using bounded, noninteractive rclone operations and narrowly scoped format recognition verified against the selected binary. Never infer plaintext merely from a nonzero `rclone config encryption check` exit: that also occurs on decryption failure [R13]. Recognize corruption, denied access, unsupported formats, and legitimate explicitly initialized empty configs separately. Prevent hidden console password prompts and unbounded waits.
- **External changes:** compare the active binding, observed file identity/generation, and protection to stored metadata before use/mutation. Revalidate source changes separately from protection changes; an unexpected downgrade or different resolved file needs explicit acceptance. Normal rclone replacement saves may change file identity without changing the logical config UUID. Never trust a toggle, overwrite fresher data, silently rewrite protection, or replace a missing/locked/corrupt source with an empty config. Follow the live-change rules above.
- **Execution:** normal plaintext operations omit `--password-command` and strip inherited config-password/password-command/password-change overrides. They neither initialize/probe keyring nor create/read/delete unlock credentials. Enabling encryption, restoring an encrypted backup, or explicit credential maintenance are separate operations with their own prerequisites. A keyring failure in those operations must not globally disable the unchanged plaintext config.
- **Feature parity:** CRUD, OAuth/token refresh, crypt, connection tests, mounts, automount, and later transfers/schedules use the same real services in both modes. Authentication, redaction, backend TLS/SSH validation, permissions, cancellation, and write-safety requirements are unchanged. Plaintext mode is not a demo, unsupported override, or excuse to use unauthenticated RC.

### Explicit Windows backend and persistence — P1

The selected integration is Python `keyring`'s **`keyring.backends.Windows.WinVaultKeyring`**, which uses Windows generic credentials through the Credentials API; consult the matching source and API documentation [R9–R12]. This is not a custom Win32 credential implementation or a separate WinRT `PasswordVault` integration.

- Instantiate the approved Windows backend explicitly in a shared factory used by the application and password helper. Call its `set_password`, `get_password`, and `delete_password` methods behind `SecretStore`. Do not rely on automatic backend discovery, third-party entry points, user `keyringrc.cfg`, or environment-selected backends. Do not ship `keyrings.alt`, plaintext/cryptfile stores, null backends, or chained fallback stores as production alternatives.
- **Persistence decision:** set `backend.persist = "local machine"` using the selected backend's supported property, and verify it against the pinned `keyring` version. This maps to `CRED_PERSIST_LOCAL_MACHINE`: persistence across logins for the **same user on this computer**, not access for every Windows user. Do not confuse this credential-persistence setting with the old machine-wide DPAPI scope. Do not rely on the backend's default enterprise/roaming persistence [R10–R11].
- Do not apply inherited `PYTHON_KEYRING_BACKEND`, `KEYRING_PROPERTY_*`, or configured backend search paths to this adapter. Use trusted packaged modules and the identical initialization policy in the source app, packaged app, helper, and login-startup path. Do not rewrite the user's global keyring configuration.
- Pin `keyring` and its actual required Windows dependencies in `uv.lock`; include and test them in PyInstaller output. Verify real credential operations, not just a class name. A missing binding, unavailable credential set, or denied access fails closed only for the operation that needs stored credentials and produces translated repair/retry guidance. Do not eagerly make credential-store availability a startup or normal plaintext-config prerequisite; no alternate backend is substituted.
- Treat the documented `get_password(...) -> None` result as a missing entry, not an empty password. Distinguish missing credentials, rejected backends, storage/read/delete failures, and a retrieved password that fails to unlock the config. Map both `keyring` errors and the selected backend's actual Windows exceptions to safe typed errors; do not assume all OS errors are wrapped identically [R9–R10].
- Use the ordinary unelevated user's session for app/helper credential operations. Do not request elevation to obtain another account's credentials. Credential Manager is a user-context store, not a security boundary against other programs running as that user; do not promise per-application isolation, cloud backup, or automatic password portability [R11–R12].

### Credential identifiers and lifecycle

**Application design:** assign each accepted logical config binding a stable random UUID in either protection mode, independent of remote names, mount profiles, translated labels, executable paths, and installation versions. Only encrypted password generations need credential entries. Every saved generation has its own random UUID and unique service name, for example `btClone/config/<config-uuid>/unlock/v1/<generation-uuid>`, with the fixed keyring username `config-unlock`. This avoids sharing service targets between usernames/generations. Never include a password, email address, cloud account name, or remote path in these identifiers.

- `CredentialReference` contains only validated nonsecret fields: namespace/schema version, config UUID, generation UUID, service name, and username. An active plaintext config has no active reference. Multiple mounts of the same encrypted active binding reuse its active reference rather than creating separate passwords. References needed only by retained encrypted backups or pending transactions remain separately tracked; routine plaintext operation does not access them.
- Build service names from validated IDs in the adapter. The helper must not accept arbitrary service names, backend module paths, or unrelated credential identifiers from its caller. Keep production and tests in separate namespaces; tests use unique run IDs and delete only entries they created.
- Bind each credential generation to its verified config UUID, not merely the default-source label, pathname, or a remote name. Reuse it for validated normal saves of that same logical config; do not automatically try/rebind it to a different discovered file. Opening an externally encrypted config stores its existing password after validation/consent without changing the file. Keep earlier generations needed by backups or inactive bindings until recovery-aware cleanup is explicitly authorized.
- Create a new entry, read it back, and verify the encrypted config can be opened with it before declaring setup or rebinding successful. Only then commit the active nonsecret reference. A successful API call alone is not proof of a working rclone unlock path.
- Keep password generations immutable in normal operation. Rotation creates a separate candidate entry rather than overwriting the only working password. Preserve old references while any retained backup or active process still requires them, unless the user explicitly approves a recovery-aware retirement operation.
- Restrict deletion/cleanup to exact application-owned references. Never enumerate and export the user's entire credential store, delete unrelated credentials, or clear all entries as a repair step. Failure to remove an entry is a reported failure, not claimed success; verify deletion with a subsequent lookup [R9, R12].

### Supplying the unlock secret to rclone — encrypted operations only

For an encrypted config or an explicitly authorized encryption/rotation operation, use rclone's documented `--password-command` instead of placing a password on the command line. Package a tightly scoped **password helper command** with the app. Normal unencrypted launches do not invoke it or set `RCLONE_PASSWORD_COMMAND`; an accidental plaintext invocation must be rejected, not answered with an empty or dummy password:

1. The helper resolves a validated nonsecret config/operation identifier to the active credential reference, or to the specifically authorized old/new generation during rotation. It must support invocation before the GUI opens, including login automount.
2. It initializes the same explicit Windows `keyring` backend, retrieves the credential in the current user's context, writes **only** the password to the private stdout pipe consumed by rclone, and exits. Missing/invalid references and backend/read failures produce a nonzero exit, not an empty or fabricated password. No GUI, logging banner, localized message, or diagnostic may be written to that stdout stream.
3. The helper invocation may contain only nonsecret identifiers. Never put a password in process arguments, an environment variable, an ordinary configuration file, a temporary file, or a log entry. Never route the helper's secret-bearing stdout through ordinary process-output logging.
4. The caller uses a full executable path and a tested Windows-compatible `--password-command` invocation. Ensure source and packaged helpers work with the chosen external rclone. Diagnostic stderr must be sanitized; no fallback to a shell `keyring` command that may select a different backend.
5. Rotation must handle Rclone's documented `RCLONE_PASSWORD_CHANGE=1` behavior and separate old/new credential references; never remove config encryption to rotate a key. Verify the selected binary's behavior using its official encryption-set operation; see [R8].
6. Limit credentials in memory as far as Python permits, avoid keeping plaintext strings on long-lived objects, prevent accidental exception interpolation, and document that Python cannot guarantee all secret copies are zeroized.

**Compatibility gate:** before the complete security UI, prove both paths with real external rclone. For plaintext, create/load/save/restart without any config password, helper, or credential-store access, including when the Windows store is unavailable. For encrypted mode, store a password through the explicit Windows adapter, validate source/packaged helper access, repeat after restart and fresh same-user login, inspect actual credential type/persistence, and exercise missing/wrong/deleted entries and failed store/read/delete. Prove mode-aware launch arguments, no inherited password overrides, no alternate backend, and no leaks outside the exact authorized plaintext config/backup/transaction paths. A failed path remains a blocker for that feature, not permission to silently change protection.

### Existing-file use, optional import, backups, and failure handling

- **Existing plaintext or encrypted file → direct use:** the preferred path. Discover through rclone or use the explicit picker, validate/register the same file, and leave its location/bytes/protection/password unchanged during opening. No private live copy is created. Subsequent authorized edits and token updates target that original. Existing encrypted files use their supplied password through the verified keyring/helper path; plaintext files never need it. The following copy/import paths are optional, not prerequisites for reuse.

- **Plaintext source → plaintext managed copy:** offer this as a complete P1 path. Obtain import consent, explain exposure, copy into restricted managed staging, preserve all backend fields/tokens/secrets, validate through rclone without a password helper, and adopt only after verification. Do not generate a password or invoke keyring. Preserve the original source unchanged.
- **Plaintext source → encrypted managed copy:** perform only when explicitly chosen. Prefer loading the existing source through a controlled rclone process and writing through supported APIs into an already encrypted private destination; no persisted decrypted dictionaries or additional plaintext snapshots. Stop unsupported imports without losing fields or damaging the source. Existing source plaintext remains sensitive after a successful import.
- **Encrypted import source:** retain its mode/password by default. Request the existing password and consent to store it; verify a candidate reference and the private copy before adoption. Preserve the source and any working credential on failure. Choosing an unencrypted private destination requires the same downgrade/conversion safeguards below, applied only to the candidate. This import workflow is distinct from using the encrypted source directly in place.
- **Backups before manager-requested mutation:** create and verify a restricted backup of the active binding in its actual protection mode, with bounded retention and metadata recording config UUID, original path/ownership, generation/hash, and optional password reference. Store automatic backups in the manager-owned per-config backup hierarchy, not as an undisclosed second live config. Plaintext backups follow the disclosed plaintext policy and do not require keyring. Encrypted backups never become plaintext for validation. Automatic writes by independent clients cannot be promised a manager-created pre-write backup; disclose this limit. Recheck backup permissions and never log contents.
- **User export and restore:** show the file's actual mode; default exports to the current mode. A chosen different protection mode uses the same guarded conversion service. Plaintext export requires explicit sensitive-file confirmation. For restore, validate the selected backup and preserve its mode unless the user explicitly requests conversion; replacing an encrypted active config with a plaintext backup is a downgrade and requires confirmation. Protect the current config first, then validate and commit. A same-mode plaintext backup can be restored without an unlock password; backend authentication, external key files, and machine-specific paths may still need attention.
- **Transactions and conflicts:** use the Section 6 shared-file policy and a same-user lock keyed to config identity. Runtime work uses the verified active binding; optional import/validation processes use explicit scoped paths and may not mutate the import source. Apply backup → mutate → validate → commit metadata → recover, with a fresh rclone view, conflict checks, and safe writer coordination. Account for external editors and token refreshes. Never restore an old full-file snapshot over newer state; defer unsafe operations. Detach and cleanup must not delete an external config or arbitrary files in its directory.
- **Encrypted credential recovery:** preserve a locked config and offer manual password recovery/re-registration. If keyring is unavailable, repair/retry the affected credential operation; other functions and any separately valid plaintext work remain usable. Verify a candidate password/reference before committing it. Never claim to remove encryption without unlocking the source, automatically downgrade protection on an error, or use a file/environment password fallback.
- **Encrypted password rotation:** use a recoverable multi-resource transaction, not a claimed atomic update of SQLite, Credential Manager, and `rclone.conf`. Store/read back a candidate, journal the operation without secrets, preserve old/new references, change the password through rclone, verify, then commit the active reference. Reconcile interrupted steps before deleting anything. Rotation remains encrypted throughout; it is not remove-then-enable encryption.
- **Backup credentials:** retain or explicitly retire the password generation each encrypted backup needs, even when the active config is now plaintext. A backup with no usable password/recovery path must be marked accordingly. Cross-machine encrypted recovery requires the corresponding password and consent-based local registration; copied UUIDs/settings do not carry credentials. Plaintext recovery must not demand a dummy credential. Report optional old-entry cleanup failures without blocking normal plaintext operation.
- **Existing implementations:** preserve current private or externally bound files, their protection, backups, profiles, and keyring identities. Migrate legacy private configurations to an explicit `MANAGED_PRIVATE` binding; do not auto-switch to rclone's discovered default or auto-decrypt. Inspect actual mode rather than assigning plaintext by default. If superseded DPAPI code remains, retain its data and use explicit password-based re-registration rather than a permanent legacy fallback.

### Changing configuration protection — P1, explicit and recoverable

Provide real `Enable configuration encryption` and `Remove configuration encryption` actions, with current/target protection, backup consequences, safe cancellation, and English/German confirmations. Only offer an action when the actual rclone capability has been verified; a label change is not a conversion.

For an externally shared active file, show its exact path and warn that other clients will need the resulting protection/password. Apply the same verified conversion service in place only after explicit consent and safe writer coordination; no implicit migration to a private copy. A protection change preserves the logical config UUID and does not transfer file ownership. Existing links/ACLs and destination-filesystem replacement semantics must be respected.

1. Validate the source, obtain consent, and record a nonsecret pending-operation journal containing source/target mode, file generation, candidate paths, and relevant old/new credential references. Before changing protection, safely quiesce all manager-owned config writers, including the config controller and mounts that may refresh tokens. Block new writes/launches; require user-approved graceful unmount where needed, preserving pending writes. Defer if writers cannot be safely quiesced; do not promise hot conversion or stop unrelated processes.
2. Preserve a verified source-mode recovery copy and prepare a restricted candidate. For plaintext → encrypted, establish/verify the candidate keyring entry first, then use supported rclone operations. A necessary plaintext candidate starts from deliberately unencrypted data and is allowed only as a tracked restricted transaction file; avoid additional copies where an already encrypted destination preserves all fields. Do not change the live mode until validation succeeds.
3. For encrypted → plaintext, unlock with the existing valid credential, warn that backend secrets will be stored without config encryption, and use rclone's supported removal operation on the candidate. `rclone config encryption remove` supports the old password-command path [R14]. Plaintext output is permitted **only after consent**. A missing password cannot be bypassed by selecting unencrypted mode. Do not use a plaintext stage for encrypted → encrypted rotation.
4. Verify actual target protection, all retained definitions, and a real load through the correct launch path: helper for encrypted, no helper for plaintext. Commit the validated candidate and metadata using tested replacement/rollback logic with ACL preservation, then reconcile interrupted steps on restart. Report `Changing protection` until the file and state agree. Preserve the last working config on cancellation/failure and never overwrite concurrent changes.
5. After a successful plaintext commit, set the active credential reference to `None`; do not delete old entries still needed by encrypted backups, recovery, or pending processes. Restart authorized workloads only with fresh mode-correct arguments. Clean only owned temporary candidates and report failures. Explain that enabling encryption now does not encrypt earlier plaintext sources/backups and deletion cannot guarantee secure erasure. The user controls retention/cleanup of those copies.

### Crypt-specific safeguards

- Model crypt remotes as normal rclone remotes with **additional relationship validation** and guarded editing UX. Password and salt are not interchangeable.
- `crypt` works with either config protection mode. In plaintext mode, its obscured passwords/salt remain sensitive within the authorized rclone config and mode-preserving backups; never describe them as securely protected or copy them into manager metadata. Changing config protection must not change crypt keys, filename settings, or remote content.
- Warn when choosing a nonempty target path that may contain existing **unencrypted** data. Never automatically migrate or overwrite such data.
- Include `cryptcheck`/verification capabilities later where useful, and clearly distinguish compatibility checks from end-to-end authenticity guarantees.

## 7. Rclone integration and process supervision

### Adapter contracts

Use a single `RcloneFacade` (protocol/abstract interface) exposed to the application services. Split actual implementation into:

- `ExecutableManager`: installed executable discovery, absolute-path selection, identity/version/capability validation, and external ownership handling.
- `ConfigLocator` / `ConfigBindingService`: rclone-led default discovery, explicit/private selection, source/ownership/access validation, stable config identity, shared-file reload/change detection, source switching, and immutable per-operation binding context. Discovery is real from Phase 3; do not scatter private-path constants or independent search-order logic across adapters.
- `SecretStore` / `WindowsCredentialStore`: a separate, lazily initialized credential boundary for encrypted-config security and its password helper, not an rclone backend or a prerequisite for ordinary plaintext use. Only the explicit Windows `keyring` backend may serve production Windows credentials; see Section 6.
- `ConfigRepository`: authenticated local RC config CRUD/read operations with secret-bearing JSON in memory, always scoped to a validated `ConfigBinding`; both-mode in-place or private-file lifecycle, current-file reload/conflict handling, and guarded protection/backup/restore through supported rclone operations. Preserve unknown fields, current tokens, and ownership; never hand-edit the internal format or classify plaintext from a failed encryption probe.
- `RcloneCommandRunner`: synchronous bounded commands with `subprocess` argument lists, `shell=False`, sanitized environment and outputs, timeouts, exit-code interpretation and cancellation.
- `RcloneRCClient`: local authenticated HTTP calls with JSON request bodies for secret-bearing operations; short connection/read timeouts, explicit API schema validation, error mapping, reconnect semantics.
- `MountSupervisor`: process tracking, desired-vs-actual state, readiness probe, retries, graceful teardown, mount collision/cache isolation, crash reconciliation.
- `TransferEngine`: Phase 9 real P2 jobs, structured measured progress and cancellation; do not add a fake production implementation before that phase.

Start a **separate, short-lived or supervisor-managed authenticated `rclone rcd` instance for remote configuration**, using the verified active binding at its actual path and protection mode: scoped password helper for encrypted mode, none for plaintext. Send backend passwords/tokens through authenticated loopback RC JSON, never secret-bearing CLI positional `key value` or `--result` arguments. Restrict/redact sensitive responses such as `config/get`/`config/dump` at the service boundary. Use documented provider metadata and noninteractive APIs for dynamic creation. OAuth, key files, and multi-step options need backend-aware validation and real tests. The generic wizard remains extensible without exposing raw config dumps. Encrypted mode must remain encrypted after writes/token refresh; plaintext mode must remain plaintext without spurious keyring access.

### Mount execution strategy

For 1.0 use **one supervised `rclone mount` subprocess per active mount**. This provides failure isolation, straightforward resource ownership and per-mount logs/cache paths. Windows foreground mount processes are expected; do not use the ineffective Windows `--daemon` assumption.

- Start subprocesses hidden (no flashing console window) and non-elevated, with a scoped environment and `--config` set to the immutable operation context's verified active path. Default path discovery occurs beforehand through rclone, never by copying to a private file. Build launch arguments from validated protection state: password helper for encrypted mode, no helper/password environment overrides for plaintext. Use this contract for configuration, tests, mounts, automount, and later transfer jobs; never blindly inherit an earlier mode's arguments.
- Treat `--rc` as **optional per-mount control endpoint** used only when needed for VFS status/refresh/queue inspection; never run an unrestricted RC service reachable on the LAN. Separately, the **P1 remote-configuration controller** uses an authenticated short-lived `rclone rcd` process because secrets must not travel in CLI arguments.
- If enabled, bind RC exclusively to `127.0.0.1` at a dynamically allocated/managed **unique port**. Require authentication. **Never use `--rc-no-auth`.** Prefer a per-session `--rc-htpasswd` file with restrictive ACL to avoid exposing an RC password in process arguments. Verify the chosen htpasswd format against the selected compatible rclone binary. Hold the client credential in memory only.
- If a secure authenticated endpoint cannot be initialized, do **not** start an unauthenticated endpoint as fallback. Degrade diagnostic/refresh features explicitly instead.
- Reserve and release drive-letter/mountpoint resources transactionally; verify that a drive is actually mounted and accessible before reporting success.
- Use bounded exponential backoff with jitter, a persistent failure counter and manual-reset option. Authentication failures and invalid configs require user action; do not hot-loop.
- Track process ownership explicitly. Never kill an arbitrary `rclone.exe` process merely because it has the same name; only terminate manager-owned processes or clearly identified adopted sessions after user approval.
- Unexpected exit must update status and schedule reconciliation; closing the main window must not accidentally stop the background mount supervisor.
- Read and drain stdout/stderr asynchronously into **bounded, redacted** logs; avoid pipe deadlocks, memory leaks, and unbounded buffers.
- Handle process restart/reboot reconciliation conservatively, especially when the VFS cache may contain pending writes. Do not delete VFS cache directories as part of crash recovery.

### Rclone capability differences and conservative behavior

- Maintain `BackendCapabilities` with values `SUPPORTED`, `UNSUPPORTED`, `UNKNOWN`. Never equate `UNKNOWN` to supported.
- Cache capabilities per rclone version and backend kind, then validate remote-specific capabilities where necessary.
- Polling options are presented only when supported; otherwise offer lower `dir-cache-time` (with performance caveat), manual refresh, or explicit status caveat.
- No guarantees of atomic replacement, server-side move, checksums, modtimes or directory semantics across all providers.
- For write-back caching, explain that the local close of a file does not necessarily mean the cloud upload has completed; report pending/failed writes when the API exposes them.
- Default read-write behavior should be documented and safe; offer explicit `Read-only` mode for unreliable backends and testing.

## 8. State, persistence and concurrency

### Persistent domain objects

Define immutable/typed models where practical:

- `RemoteDescriptor`: stable manager ID, owning config UUID, rclone name, backend, dependent remote IDs within that config, last validation result, and redacted metadata. Do not conflate same-named remotes from different source files.
- `MountProfile`: UUID, config UUID, remote ID/name, remote subpath, local target, mode, VFS settings, cache path, automount boolean, desired state. A binding mismatch requires revalidation/user action, not automatic retargeting.
- `MountRuntimeState`: UUID, immutable launched config/executable context, actual state, subprocess identity, RC endpoint descriptor, ready flag, last health check, last failure, retry count; never blindly trust transient state after restart or rewrite a running process's binding.
- `TransferProfile` / `TransferRun` / `JobSchedule`: P2 definitions bound to config UUID, with immutable execution context per run and separate desired state/history. Schedules never follow a same-named remote into a different config automatically.
- `AppSettings`: schema-versioned nonsecret preferences, language selection, external executable path, and dependency ownership/validation metadata.
- `ConfigSourceMode` / `ConfigBinding`: `RCLONE_DEFAULT`, `EXPLICIT_PATH`, or `MANAGED_PRIVATE`; stable config UUID; confirmed absolute path and last rclone-resolved path; external/private ownership; safe nonsecret resolution context and working directory; access status; observed generation; selection/impact consent; and pending source-change state. Preserve missing/unknown separately from ready. A binding is not a copy of rclone settings.
- `ConfigOperationContext`: immutable config UUID, verified absolute path, protection/credential reference, executable identity, sanitized environment policy, working directory, and observed generation for a single controller/mount/job. Do not persist secret environment values.
- `ConfigProtectionMode`: `PLAINTEXT` or `ENCRYPTED`, separate from validation/unlock/runtime state; unknown/invalid/missing is not plaintext.
- `ConfigSecurityState`: stable config UUID, requested and verified protection, observed file generation/hash, optional active credential reference, warning acknowledgment, and pending conversion/rotation/rebinding metadata. A ready plaintext config requires `active_credential_reference = None`; keep any old backup references separately. Never infer mode from whether a credential is present.
- `CredentialReference` / `ConfigBackupDescriptor`: nonsecret credential namespace/generation and backup path, verified protection, content generation/hash, optional required credential generation, and recovery availability. Never persist password values or application-managed password blobs.
- `DependencyAssessment`: observed dependency detection/compatibility, separate from whether a mount has been verified. No installation journal is read, created or resumed.
- `OperationProgress`: operation ID, observed stage, optional completed/total units, data timestamp, and terminal result. Optional metrics remain `None`/unknown when unavailable, not synthetic zero values.
- `DiagnosticEvent`: timestamp, level, component, sanitized summary, structured context without secrets.

Use SQLite for settings/profiles/history and migrations, not as a substitute for `rclone.conf`. Set foreign keys on, establish database backups before migrations, and handle corrupted SQLite via explicit recovery rather than replacing it silently.

### Concurrency rules

- **Only the main thread may create or mutate wx widgets.** Background services emit typed events; dispatch UI changes through `wx.CallAfter` or an equivalent explicitly tested UI queue.
- No blocking I/O, credential-store access, long-running subprocess wait, WinFsp discovery, directory scan, or network operation from a GUI callback.
- Serialize config writes, protection changes, and related credential-reference changes. Coordinate binding changes, credential creation/rotation/deletion, and backup retention through the same config-security operation lock without holding locks across a helper call that needs them. Block launches against an uncommitted protection state; quiesce writers before conversion as specified in Section 6. Lock mount profiles during start/stop transitions; use idempotent state transitions and cancellation tokens.
- Bound thread pool sizes, job queues and history retention. Use cancellation and deadlines consistently.
- Never auto-retry a non-idempotent or destructive transfer blindly. Avoid duplicate background jobs after app restart.
- Shutdown order: stop new commands → persist safe state → consider pending writes and desired mount persistence → stop controlled processes as specified → close IPC/RC endpoints → flush DB/logs.

## 9. Repository layout and maintainability

Target structure, added incrementally as its real implementations arrive (adjust modules when warranted, but preserve dependencies; do not create dozens of empty placeholders):

```text
btClone/
  README.md
  AGENTS.md
  docs/
    IMPLEMENTATION_PLAN.md
    ARCHITECTURE.md
    SECURITY.md
    ACCESSIBILITY.md
    BACKEND_COMPATIBILITY.md
    DEPENDENCIES.md
    CONFIGURATION_SOURCES.md
    LOCALIZATION.md
    PHASE_STATUS.md
    KNOWN_LIMITATIONS.md
    TESTING.md
    adr/
  pyproject.toml
  uv.lock
  babel.cfg
  compatibility/README.md
  CHANGELOG.md
  src/btclone/
    __main__.py
    bootstrap.py
    domain/
      models.py
      enums.py
      errors.py
      protocols.py
      validation.py
    application/
      remote_service.py
      mount_service.py
      crypt_service.py
      config_security_service.py
      config_binding_service.py
      event_dispatcher.py
      dependency_service.py
    infrastructure/
      rclone/
        executable.py
        compatibility.py
        commands.py
        config.py
        config_locator.py
        providers.py
        rc_client.py
        mount_process.py
      windows/
        credential_store.py
        winfsp.py
        startup.py
        single_instance.py
        paths.py
        trust.py
      dependencies/
        discovery.py
      localization/
        service.py
        formatting.py
        provider_labels.py
      persistence/
        sqlite_store.py
        migrations/
      security/
        password_helper.py
        redaction.py
        permissions.py
    ui/
      main_frame.py
      controllers/
      dialogs/
      panels/
      accessibility.py
      shortcuts.py
      tray.py
    resources/
      locale/
        btclone.pot
        de/LC_MESSAGES/btclone.po
  tests/
    unit/
    integration/
    security/
    accessibility/
    fixtures/
  scripts/
    verify-toolchain.ps1
    build.ps1
    smoke-test.ps1
    check_i18n.py
    compile_i18n.py
  .github/workflows/
```

### Coding standards

- Keep most Python source files below **300 logical lines**; if a file grows beyond **400 lines**, split it unless a documented exception exists. Avoid classes with many unrelated responsibilities.
- Keep UI controllers thin; business logic and OS APIs never live in event handlers or controls.
- Use type annotations on all public interfaces, service methods, boundary functions, and nontrivial data models; mypy should run in **strict mode** for core/domain/services.
- Document modules, public classes/functions, non-obvious invariants, Windows API ownership rules, security implications and concurrency assumptions with useful docstrings/comments. **Do not** add comments that merely repeat obvious code.
- Use explicit domain exceptions and map them to safe human-readable error messages; never swallow unexpected exceptions or use broad `except Exception: pass`.
- Prefer small pure functions and clearly named state transitions; avoid singleton-heavy design and implicit global state.
- Use `pathlib`, carefully handle Windows UNC/drive paths, Unicode, long filenames, case collisions, and filesystem permissions.
- Do not use Python `eval`, unsafe `pickle` for external data, shell interpolation, unchecked subprocess argument assembly or untrusted string formatting into shell commands.
- JSON and process output are **untrusted input**: validate types, sizes, encoding, schema and limits.
- Keep dependencies minimal, pinned, auditable and license-compatible. Never download or install external dependency code at runtime.
- Add accessible labels, shortcut mapping, Babel-extractable English messages, German translations, and corresponding tests **in the same phase** as each control or dialog. Do not postpone translation or real event handling to a cleanup phase.

### Codex-specific working agreement

Create or update the project-owned `AGENTS.md` to reflect this plan. Remove obsolete rules forcing every config into the private application path, treating adoption as mandatory copying, or discarding `RCLONE_CONFIG` during default-path discovery. Preserve existing working private data and add migration/source switching instead of auto-redirecting it. Retain the earlier corrections: no mandatory encryption, dummy plaintext credentials, direct-DPAPI/password blobs, bundled rclone, postponed German translation, or fake GUI workflows. Source selection/discovery, shared-file safety, and both-mode acceptance are requirements, not an optional future redesign.

1. Read this plan, the existing code, `docs/PHASE_STATUS.md`, relevant ADRs, and the matching dependency documentation before modifying code. Reuse working code; do not restart an existing project because the phase structure changed.
2. **One phase is the normal user-assigned work unit.** Finish its coherent end-to-end scope, including relevant backend, UI, persistence, localization, tests, and docs. Internal implementation steps are allowed, but they are not separate user approvals or excuses to stop after scaffolding. Do not implement all later phases in one pass.
3. Keep scope bounded by the phase's named deliverables and exclusions. Do not add speculative frameworks, future-feature screens, or placeholder services. If the repository already implements part of a phase, verify it and complete the missing work instead of duplicating it.
4. Before a large refactor, state the reason and preserve or explicitly migrate contracts. Do not alter unrelated working files or user changes. A practical implementation obstacle is resolved with a small real experiment, not a guessed API.
5. Write unit tests for domain/security behavior and real integration scenarios for introduced adapters. Exercise negative paths. Mocks belong in tests; never make the normal application silently substitute them when rclone, WinFsp, or Windows APIs are missing.
6. Run Ruff, formatting checks, mypy, unit tests, Babel/catalog validation, and the relevant integration/package checks before reporting completion. Report every command's real result and list environment-dependent checks not run. A green mock suite is not evidence of a working mount.
7. Keep dependency locks, runtime compatibility checks, crypt semantics, protection-mode invariants, and credential namespace/backend/persistence contracts stable unless justified and tested. Do not reintroduce forced config copies/private paths, hand-written default discovery, mandatory encryption, silent source/protection changes, or dummy plaintext-mode credentials. Do not treat user-installed rclone as a bundled pin or auto-update it.
8. Never suppress failures, remove safety assertions, insert unexplained `type: ignore`, or return artificial success to satisfy a test. Do not mark unfinished implementation as done with TODO comments.
9. Update `CHANGELOG.md`, phase status, relevant ADRs, `KNOWN_LIMITATIONS.md`, and an accessibility/localization impact note. A phase record distinguishes implementation complete, automated checks passed, real integration checks passed, and pending manual acceptance.
10. **Do not run `git commit`, `git push`, create a release/tag, or merge changes.** Leave changes available for user review. At the end of each completed change or phase, output a meaningful **English suggested commit message**, but do not execute it.
11. End with: what now works; files changed; security/accessibility/localization effects; actual commands and results; real manual scenarios exercised; remaining blockers or unverified checks; phase status; suggested English commit message. Do not claim to have tested NVDA/JAWS or Windows when those environments were unavailable.
12. Stop at the requested phase boundary. An unresolved security, data-loss, or critical accessibility failure is a blocker, not a reason to mark the phase complete and carry the defect into later phases.

## 10. Testing and quality gates

### Automated test layers

**Existing-config/discovery integration matrix — mandatory from Phase 3:** use real selected external rclone processes with disposable configs outside the manager's private directory. For each discovery fixture compare the manager's result to `rclone config file` in the same approved user/environment/working-directory context; do not use an application-written search algorithm as the oracle. Cover normal default, portable config beside the selected executable, legacy/XDG paths when selected by rclone, exact `RCLONE_CONFIG` override, present-empty/special memory-only override, explicit picker precedence, absent config, inaccessible file/directory, locked encrypted config, spaces/Unicode, relative input, and changed executable/default resolution. Do not require all fixtures simultaneously; isolate the intended precedence case.

- Verify direct opening in plaintext and encrypted modes creates no private live copy, changes no source bytes/ACLs/protection/password, and loads the actual existing remotes. Plaintext does not call keyring; encrypted direct use registers the existing password and works after restart. Discovering a locked path alone needs no password/helper.
- Verify real CRUD/backup/restore against the original selected path, preservation of unknown settings/current tokens, allowed write failures, independent CLI edits followed by Reload, stale-controller detection, conflicting writes/rollback, and external protection/password changes. Test manual/scheduled operations use the binding's original path, not a hard-coded app path. Mere file existence or a successful mocked lookup is insufficient.
- Verify parent-directory/reparse/relative-reference handling, source switching with same-named remotes, old-profile isolation, migration of an existing private installation without auto-switch, and preservation of external configs on detach/cleanup/cancellation. Default-resolution changes at login must block or request confirmation rather than redirect automount/jobs. Extend real mount/job acceptance when those phases implement them.
- Test that runtime launch pinning uses the path supplied by rclone, while the default-discovery probe supplies no manager `--config` and retains supported location inputs. Prove that secret/password-command/RC overrides remain sanitized. Do not test user files, execute an inherited password command, or create an empty config to make discovery tests pass.


**Unit tests — fast and deterministic:** validation, backend metadata, dependency graphs, mountpoint collisions, retry/backoff, mode-aware launch planning, protection/runtime-state separation, conversion transactions, backup-to-mode/password mapping, no-credential plaintext paths, redaction, filters, scheduler rules, dependency detection/selection, truthful progress, locale resolution, and error mapping. Use mocks/fakes of rclone/Win32 APIs **only in the test harness**; label this layer accurately.

**Windows integration tests:** real external rclone discovery/selection, changed-binary checks, existing-installation selection and WinFsp states, and real Windows `keyring` store/read/delete/type/persistence/fresh-login access with isolated cleanup. Exercise both plaintext/encrypted create/import/save/restart/backup/restore, both conversion directions, failed conversion recovery, and source/packaged helper access only where needed. Prove plaintext operation when the credential store is unavailable, with no helper/password prompts or store calls. Exercise actual provider CRUD, token refresh, crypt, mounts/unmount/VFS refresh, process supervision, and automount across both modes. Use disposable local fixtures and isolated backend test accounts, never production cloud accounts; driver installation/removal is outside btClone and is not an application acceptance workflow. Credential tests use per-run namespaces and report cleanup; mocks are not a Windows integration pass.

**Security tests:** scan logs/SQLite/arguments/environments/diagnostics and generated files for secrets; permit only exact authorized plaintext config/backup/export/transaction artifacts, validating recorded mode, contents, and cleanup. Verify restrictive ACLs for new application-owned sensitive artifacts and accurate permission assessment/consent for existing external files; opening a source must not silently rewrite its ACLs. Do not exempt entire directories or disable leak checks for plaintext mode. Exercise unknown/corrupt/locked config classification, protection mismatches, no automatic downgrades, missing/deleted/invalid credential references, unexpected backend/environment overrides, credential read/write/delete failures, wrong-user access, interrupted rotation/conversion/rebinding, backup credential retention, and conflict-aware rollback. Keep existing hostile name/path/JSON, RC authentication/loopback, command injection, executable identity/path discovery, selection and dependency audit coverage. Developer fixture download/hash/archive checks remain separate from product behavior. Encrypted-mode operations must not create unapproved decrypted snapshots.

**Accessibility tests:** automated assertions for assigned labels and shortcut bindings wherever possible, plus the **manual NVDA script** in Section 5. Record speech/focus failures as reproducible tickets, with environment/version metadata. JAWS validation when available.

**Localization and packaging tests:** English fallback; German selection on German and non-German Windows; system language resolution; persistence across restart; named placeholders and plural forms; extraction drift; no fuzzy/untranslated active application messages; locale-independent rclone arguments and JSON; translated accessible names; high-DPI German label expansion; packaged MO resource lookup; corrupt-catalog recovery; packaged Windows `keyring` backend/bindings and real helper retrieval; and build assertions excluding rclone/WinFsp payloads and test fixtures.

**No-fake-behavior tests:** launch the production composition root with real adapters. Missing dependencies/invalid credentials stay real failures; missing/rejected credential stores never select fake/fallback stores. A verified plaintext config still works without them or a dummy password. Confirm actual file protection and retained fields after creation, saves, token refresh, imports, and conversions; metadata changes alone are not evidence. Connection tests reach actual fixtures, mounted status requires a real mount, progress uses observed counters, and terminal states await confirmation. Enabled controls must do more than log clicks. Fake timers are test tools, never production progress sources.

**Backend matrix (representative):** local filesystem fixture, WebDAV test server, SFTP test server, FTP test server, an object-storage-compatible fixture, and `crypt` layered on two distinct backend types. Run shared config/CRUD/launch acceptance in **both protection modes**, with focused real OAuth/token-refresh, mount, automount, backup/restore, and later job regressions for each. Test protection changes with existing backend/crypt settings; never test destructive operations on production data.

**Chaos/recovery tests:** no internet, DNS failure, incorrect password, expired OAuth token, server returns 429/5xx, timeout, permission denied, drive conflict, full local cache disk, crash during write-back, Rclone process killed, manager process killed, Windows user sign-out, interrupted configuration write.

### Quality thresholds

- No release with failing lint, type checks, unit tests, applicable Windows integration tests, high-severity dependency/security alerts, or **critical NVDA failures**.
- Target **85%+ line coverage overall and 95%+ for security-sensitive/domain modules** (coverage is a metric, not a license for meaningless tests).
- All protection-mode/conversion/Windows-Credential-Manager/`keyring`/password-helper behavior requires negative-path tests: backend/storage/deletion failures, classification ambiguity, interrupted changes, no-credential plaintext operation, and recovery without silent protection changes.
- No unhandled exceptions during the accessibility acceptance flows and main mount lifecycle.
- Document and deliberately triage medium/low risk issues; never mislabel a known data-loss bug as a minor defect.
- Development, verification and builds are performed locally through manually invoked documented commands; no hosted automation is required. Local Windows x64 builds produce an application release manifest, SBOM, exact Python dependency versions, the external-dependency test versions and actual smoke-test results. Record the external rclone/WinFsp versions used in tests, **not a bundled rclone hash**. Assert that application artifacts contain neither rclone nor WinFsp binaries/archives/installers.
- All newly shipped application-owned strings have reviewed German translations, valid placeholders/plurals, and passing catalog/build checks. A deliberately untranslated upstream metadata fallback is documented separately and must not conceal untranslated application UI.
- Never relabel a skipped environment-dependent integration/manual test as passed. A missing-prerequisite release test verifies the correct blocked state; it does not prove the corresponding success path.

## 11. UX safety and error taxonomy

Model errors as predictable categories (`AuthenticationRequired`, `ConfigSourceUnavailable`, `ConfigSourceChanged`, `ConfigReadOnly`, `ConfigSourceUnsupported`, `InvalidConfiguration`, `ConfigProtectionUnknown`, `ConfigProtectionChanged`, `ConfigConversionFailed`, `ConfigWriteConflict`, `BackendUnsupported`, `NetworkUnavailable`, `MountpointOccupied`, `WinFspUnavailable`, `PendingWriteback`, `SecretUnavailable`, `CredentialStoreUnavailable`, `CredentialBackendRejected`, `CredentialWriteFailed`, `CredentialDeleteFailed`, `ConfigCorrupted`, `PermissionDenied`, `RcloneCrashed`, `UnexpectedError`). Show actionable explanations without revealing secrets. An explicitly selected valid unencrypted config is a supported state, not an error or an unsupported-security override.

- **Never delete a remote's cloud content** when removing only its *configuration*. The UI must explicitly differentiate these actions.
- Distinguish `Open existing configuration`, `Import a private copy`, `Reload`, `Restore over this file`, and `Detach configuration` in source-path confirmations. Opening is not permission to overwrite or relocate; detaching is not deleting. A changed default source must never redirect mounts/jobs without the binding checks in Section 6.
- Stop/unmount is not synonymous with clearing a cache. Never clear the cache to “fix” a mount without verification and user consent.
- Preserve the last-known-good config, its actual protection, and any required password reference; show what was restored. Never auto-downgrade encryption as recovery or label an unencrypted config as encrypted because a credential remains in keyring.
- Display truthfully whether a job is queued, running, uploaded, waiting for write-back, completed or failed.
- If user requests an action Rclone/backend cannot guarantee safely (e.g. atomic replace for all WebDAV servers), describe the limitation and refuse unsafe claims.
- Rate-limit toast notifications and accessibility announcements. Every failure remains available in a persistent Activity pane.
- Avoid auto-opening dialogs during keyboard editing. Present nonurgent messages unobtrusively.

## 12. Phases and Codex execution order

### Execution contract for every phase

Each phase is a **complete user-visible increment**, not a collection of empty architectural layers. It is the normal unit to give Codex in one instruction. Implement all listed scope before stopping; internal steps need not be assigned separately. Do not continue into a later phase merely because time remains.

For every phase, deliver the actual workflow, relevant persistence, user-facing failure/recovery states, native accessible controls, English source text plus German translations, meaningful tests, and updated documentation. Use the quality and security rules in the preceding sections; the phase summaries do not replace them.

**Gate policy:** fix failures before declaring the phase accepted or starting dependent work. If the environment lacks Windows, WinFsp, a real test account, or NVDA/JAWS, complete the implementable phase scope and available tests, then mark it `Implementation complete — acceptance pending` with precise unrun checks. This is not `Accepted`. Do not fabricate evidence or ask the user to approve every internal step. The user may explicitly authorize subsequent development with recorded outstanding manual checks, but release gates and known safety blockers remain mandatory.

Record explicit user acceptance as a dated phase decision without inventing test
scenarios or results. The user accepted Phase 8 on 2026-10-21; its historical
pending status is superseded for phase acceptance. Preserve unresolved evidence
and release gates separately. No phase acceptance permits a release before
completion and release acceptance of Phase 10.

`docs/PHASE_STATUS.md` must have one row per phase: scope status, automated result, real integration result, English/German result, NVDA result, packaging result where relevant, blockers, and evidence locations. No runtime app screen should display this development checklist as if it were actual transfer or installation progress.

### Phase 1 — Functional application, localization, and dependency discovery

**Priority:** P1. **Prerequisite:** none; inspect/reuse the existing repository first.

**Working outcome:** the user can launch a real native application in English or German, inspect real dependency state, select an existing rclone executable, and save working preferences. This is not an empty frame or a demonstration list.

**Implement as one phase:**

- Python/wx project baseline, `uv` lockfile, essential typed modules, manually invoked local Ruff/mypy/pytest checks, real application paths, SQLite settings with initial migrations, a same-user single-instance lock/activation path, sanitized logging, and project-owned `AGENTS.md` working rules. Add modules as needed, not as a forest of empty placeholders.
- A native main window with functional dependency status, Activity, Preferences, menu actions, and accessible error presentation. Add keyboard/menu alternatives and focus restoration from the beginning.
- Background discovery, real version/architecture probing, absolute-path selection, missing/invalid/ambiguous executable handling, and actual WinFsp presence/version checks. Explain when mount functionality has not yet been verified. Save and revalidate the selected rclone path on restart.
- The complete Babel/gettext foundation: source extraction, German catalog, translation service before UI creation, language preference, explicit restart-to-apply behavior, catalog validation, and resource lookup.
- A minimal PyInstaller onedir build/smoke command that opens these **working** screens and includes German resources but no rclone/WinFsp payload. It is an early packaging proof, not the full 1.0 release.

**Prove:** with and without an installed rclone, the application reports the real state and remains responsive; a chosen valid executable and language preference survive restart; a wrong/nonexistent executable produces a real failure; installed WinFsp is not inferred from a canned result; both language catalogs actually load. Run a keyboard/NVDA smoke test on the new screens and packaged artifact when Windows/NVDA is available.

**Boundary:** no remote CRUD, crypt, mounting, transfers, or fake future-feature tabs. Missing dependencies can be browsed/rechecked or explained through official instructions. No Install action is part of this or any later phase.

### Phase 2 — Dependency detection and selection

**Priority:** P1. **Prerequisite:** Phase 1. **Scope revised:** 2026-10-27; replaces the historical installation phase without renumbering later phases.

**Working outcome:** users can detect installed rclone/WinFsp, select one of the detected rclone installations, browse for an existing `rclone.exe`, review evidence and check again after external changes.

**Implement as one phase:**

- Native keyboard-accessible selector with labelled list, paths/versions/states, Use selected rclone, Browse, Check again, Details and Close. Keep startup/recheck behavior and predictable focus restoration.
- Real safe executable discovery, PE/x64/version/identity validation, persistent absolute-path selection and saved-executable revalidation. Never switch versions silently or accept an invalid candidate.
- Independent read-only WinFsp detection; absence blocks only mounting. Missing rclone keeps its dependent operations unavailable and explains external setup.
- Preserve existing executables and evidence; ignore obsolete installation databases. Never resume installation, change `PATH`, download dependencies, launch installers or elevate.

**Prove:** detect real existing installations, choose among candidates, browse/select a valid executable, cancel the file picker without changing selection, reject missing/invalid/changed executables, preserve selection across restart, report missing/failing WinFsp honestly, and show no installation or maintenance actions in either language. Check native labels, keyboard/focus behavior and packaged discovery. No dependency installation/UAC/reboot workflow is part of acceptance.

**Boundary:** detection and existing-rclone selection only; no downloads, installer/update/repair/rollback services, bundled payload, remote setup or mount workflow yet.

### Phase 3 — Existing configurations, both protection modes, credentials, and recovery

**Priority:** P1. **Prerequisite:** Phase 2 and a selected external rclone compatible with the relevant operation.

**Working outcome:** the user can let rclone find an existing config and use it **directly in place**, or choose another file, with either protection mode. Optional private create/import, real save/reload/backup/export/restore, and verified protection changes also work. Plaintext needs no unlock password/helper/keyring; encrypted use retains its existing password through the specified backend. No mandatory import or path migration.

**Implement as one phase:**

- The real `ConfigLocator`/`ConfigBindingService` and the complete source/discovery contract in Section 6: `rclone config file` without a manager path override for default discovery, safe location-environment preservation, parsed/validated result, explicit picker, optional private setup, stable identity, migration, and immutable runtime context. Include missing/read-only/special paths, changed defaults, guarded switching, real Reload, and external-write conflicts; no home-grown search order or fake result.
- Ownership-aware active/staging/backup paths, new-artifact ACLs and existing-file permission inspection, explicit protection/validation states, bounded noninteractive detection, real initialization in both modes only after consent, mode-aware launch arguments, serialized writes, and conflict-aware backup/restore. A failed encryption check, bad password, unreadable file, or missing credential is never valid plaintext.
- The real typed `SecretStore` / `WindowsCredentialStore`, explicit `WinVaultKeyring`, verified same-user local persistence, immutable credential generations, and packaged helper. Initialize them only for required credential operations; no fallback backend, dummy password, or plaintext-mode keyring prerequisite. Retain encrypted rotation/rebinding and recoverable credential/config transactions.
- Accessible source-first setup: `Use rclone configuration` (default), direct file selection, optional private create/import, and full selectable path/status. Existing files retain their protection/password and remain byte-unchanged on opening; no forced copy. New files offer `Encrypted (recommended)` / `Unencrypted`. Translate source/ownership/shared-write warnings, mode choices, errors, and recovery in this phase. Preserve unknown fields, token values, and external references using supported rclone operations.
- The minimal real authenticated loopback RC controller for secure import/read/write in both modes, with JSON validation, output redaction, timeouts, cleanup, and no unauthenticated fallback. Verify empty-config initialization and failed operations before building the complete dialogs. Phase 4 extends this controller rather than replacing a stub.
- Mode-preserving automatic backups, user exports, verified restore, and recovery instructions. Plaintext backups need no config-unlock password; encrypted backups track the required credential generation. Handle missing/deleted/wrong credentials without changing protection. Optional password recovery/re-registration remains scoped to encrypted material.
- Real `Enable configuration encryption` / `Remove configuration encryption` actions with confirmation, source-mode backup, private candidate, safe writer coordination, actual target-mode/field validation, commit/rollback journal, and cancellation/crash recovery as specified in Section 6. Do not change crypt secrets, lose tokens, delete needed old backup passwords, or leak a decrypted copy when rotating an encrypted password.
- Source and PyInstaller tests for both paths, including spaces/Unicode, lazy backend availability, no-GUI encrypted helper access, process restart/fresh login, and no-secret diagnostics. No rclone/WinFsp bundling. Credential tests create and clean only their own entries.

**Prove:**

1. With a real existing plaintext config outside application data, rclone-led discovery → consent → load → exit/restart → load works without copying, changing source bytes on opening, or calling keyring/helper. After explicit edits, confirm that rclone reloads the changes from that same original path; prove backup/restore. Also test direct picker use and the retained optional private create/import path with an unavailable credential store.
2. The equivalent existing encrypted path uses the original file/password through real Windows keyring and source/packaged helpers, without automatic rotation/relocation. Include fresh-login retrieval, credential persistence, missing/wrong/deleted entries and failed store/read/delete. Retain encrypted private create/import tests. Discovery alone does not request the password; use/validation does. All states are truthful and accessible.
3. Plaintext → encrypted → plaintext preserves definitions, crypt settings, and backend credentials. Test failed conversion, permission/full-disk/conflict/cancel/crash paths, metadata/file reconciliation, retained encrypted-backup passwords, and restore across modes with explicit downgrade confirmation. Never treat a changed UI label as completion.
4. Negative detection tests do not confuse locked/corrupt/unreadable/missing configs with plaintext. Leak scans find no secrets outside exact authorized plaintext artifacts; those files have verified permissions and cleanup/retention records. Plaintext mode does not relax RC authentication or logging protections. Report real keyboard/NVDA and both-language checks, and list unavailable Windows tests as unrun.
5. Complete the Section 10 discovery/source matrix with real CLI evidence, including `RCLONE_CONFIG`, portable/default/manual paths, absent/read-only sources, an external edit and reload, a conflicting write, changed default resolution, same-name remote isolation, and legacy private-config migration. Prove source switching never redirects workloads silently and does not delete external files or required old credentials.

**Boundary:** no placeholder remote manager. Source discovery/direct reuse, optional private setup, both protection modes, recovery, and redacted existing-remote metadata are usable now; interactive backend creation/editing follows in Phase 4. Existing-file use and both protection modes are requirements of this same phase, not postponed extras. No simultaneous multi-config feature expansion.

Phase 3 close-out: on 2026-10-13 the user accepted its live tests and NVDA
behavior. Unrecorded/deferred Windows gates are preserved in the phase evidence.

### Phase 4 — Dynamic remote configuration and safe basic CRUD

**Priority:** P1. **Prerequisite:** Phase 3.

Implementation complete on 2026-10-13; the user confirmed NVDA acceptance on
2026-10-14 and authorized Phase 5 under the agreed scope. Unrecorded manual
release gates remain explicit. Actual source/package checks: [Phase 4 verification](PHASE4_VALIDATION.md).

**Working outcome:** real remotes can be created, edited, tested, duplicated, renamed, and removed where the operation is dependency-safe, using native provider-driven forms rather than hard-coded demo providers.

**Implement as one phase:**

- Discover provider/option metadata from the actual selected rclone version. Implement typed fields, defaults, validation, secrets, choices, advanced options, and the documented noninteractive continuation state machine over authenticated RC JSON.
- Present remote setup as a native Name / Remote settings / Review and save assistant. Keep advanced settings collapsed initially; track direct field edits automatically, preserve unchanged secrets and concealed unsupported values, and provide intentional removal through on-demand field details. Loaded password fields additionally support deliberate clearing as specified below. Back retains input and Cancel never submits changes.
- Populate existing `IsPassword` values directly in native protected password
  fields masked with asterisks, without a separate saved-password display.
  Preserve unchanged/reverted values and save real replacements. Clearing a
  loaded optional password removes it; required passwords remain validated.
  Decode in the worker, retain values only in memory for protected editing, and
  exclude them from repr, review, diagnostics, logs and application persistence.
  Unknown/unsupported values remain blank and preserved with explicit guidance.
- Use native non-editable dropdowns for suggested values, including Vendor. Preserve existing/custom defaults; allow nonexclusive custom values through labelled field Details without adding an edit field to the dropdown.
- A functional Remotes view, create/edit dialogs, redacted details, read-only diagnostics, real safe connection tests, and correct error distinctions. Preserve untouched fields and existing secrets when editing; do not overwrite a secret with a mask or blank field by accident.
- Backed-by-tests create/read/update/delete and duplicate/rename services using actual supported commands/APIs, **mode-preserving transactional backups**, config-scoped persistent manager IDs, the active binding's original path, current-file conflict checks, and partial-write protection. Do not invent a `config/rename` API, force encryption during edits, or decrypt an encrypted config to simplify a mutation.
- Backend-aware verification for local, WebDAV, SFTP, and FTP fixtures, including credential/key-file handling and meaningful server responses. TLS and SSH checks must follow secure defaults; do not disable verification merely to pass a test.
- Conservative existing/imported-wrapper/dependency detection sufficient to **block** unsafe renames/deletes until Phase 5's complete dependency-aware workflow exists. Never claim a remote has no dependents merely because its wrapper metadata is not yet understood.
- German application text plus curated common-field translations, with explicit original-English fallback for unknown upstream metadata.

**Prove:** in both config protection modes and with external in-place and private bindings, create/edit/test/restart/reload/duplicate/rename/delete disposable independent remotes, including real WebDAV/SFTP/FTP fixtures and keyboard-only UI. Bad credentials genuinely fail; supported empty remotes succeed; cancelled continuations leave no unintended changes; untouched settings/secrets and the chosen protection survive edits. Plaintext operations use no keyring or helper; dependent/uncertain mutations are blocked safely.

**Boundary:** no mounts, transfers, or pretend OAuth completion. Provider discovery remains dynamic; a setup flow not yet implemented must report that limitation honestly, not fabricate a remote or authorization result. Crypt and browser authorization are completed next.

### Phase 5 — Crypt, OAuth, and dependency-aware remote changes

Implemented on 2026-10-14; accepted under the agreed development-phase scope on
2026-10-16 after the user's green NVDA/real-account OAuth confirmations and the
corrected full quality gate. Deferred release checks remain separate. See the
[current native test and acceptance follow-up](NATIVE_TEST_STABILITY_VALIDATION.md).
Actual results: [Phase 5 validation](PHASE5_VALIDATION.md).

**Priority:** P1. **Prerequisite:** Phase 4.

**Working outcome:** the advanced P1 remote-management requirements are complete: genuine crypt remotes, browser authorization/re-authorization, and guarded changes to dependent remote graphs.

**Implement as one phase:**

- A `crypt` workflow selecting an existing underlying remote/path, supported filename/directory options, password/password2, validation, and warnings about nonempty/unencrypted targets and loss of access after key/filename-setting changes. Keep configuration encryption and cloud-content encryption clearly separate. Rclone owns backend option semantics via authenticated HTTP RC; do not add blanket bans for valid Crypt settings or duplicate backend allowlists. Warn and require explicit acknowledgement for creation and changes to content/integrity protection (`no_data_encryption`, `pass_bad_blocks`) as well as keys/path/filename settings, including actual candidate changes before publication. Preserve existing values during unrelated edits and report backend errors without secrets. See [the clarified option-authority decision](adr/0005-crypt-oauth-and-dependencies.md).
- Graph-based relationships for the wrappers exposed by the selected binary, including tested crypt/alias/chunker cases; nested dependencies, cycles, rename propagation, delete restrictions, profile references, and consistent rollback. Unknown dependency semantics block destructive changes rather than guessing.
- Complete the provider-driven multi-step/OAuth flow using documented mechanisms, real browser authorization and reauthorization, cancellation/timeouts, and token-safe diagnostics. Do not claim provider login pages are accessible solely because the native app is accessible; record provider-specific limitations.
- Cover crypt edits, clone/rename/delete, credential preservation, backend extensions, and shared-file concurrent changes **in both config protection modes**, with in-place source bindings as well as private configs. Do not require config encryption merely to create/use crypt. Tests verify unrelated fresh tokens/fields survive failures, config protection is preserved during token refresh, and plaintext mode does not access the config-unlock store.

**Prove:** crypt over at least two fixture backends, including WebDAV, writes encrypted remote content and reads it back through rclone. Run crypt configuration/read-write regression in both config protection modes; converting config protection does not change keys or existing content. Wrong secrets fail, unsafe edits warn, and dependency changes preserve references or block safely. Real OAuth test-account flows complete/cancel/expire/reauthorize; token persistence preserves protection. Store no test tokens in the repository. Record keyboard/NVDA acceptance.

**Boundary:** no file-manager GUI, offline engine, or browser-UI replacement. Where a live OAuth test account is unavailable, leave that acceptance item explicitly unverified; a mocked OAuth callback is not its replacement.

### Phase 6 — Real mounts, VFS settings, and safe unmounting

**Priority:** P1. **Prerequisite:** Phase 5 and usable WinFsp.

**Working outcome:** the user can create mount profiles and actually mount/unmount them as independent drive letters or valid folders. All displayed status is derived from real process/filesystem/API evidence.

**Implement as one phase:**

- Functional Mounts view, profile persistence, real preflight, target reservation/collision checking, fixed/network mode for drive letters, fixed-only folder mounts, and correct same-user/unelevated behavior.
- One supervised foreground external-rclone subprocess per mount; hidden console, scoped environment, the immutable verified binding's original absolute config path and mode-correct helper policy (encrypted: helper; plaintext: none), owned-process identity, bounded pipe draining, real ready/failed/stopping/stopped transitions, and background-safe UI events. Plaintext mounts need no config-unlock credential-store access.
- Validated VFS `off`/`minimal`/`writes`/`full` settings, unique cache hierarchy, limits and presets, and remote-specific polling capability checks. Implement settings together with their real command/API effect, not as unused form fields.
- Secure per-mount RC where supported/needed, actual manual directory refresh, actionable sanitized logs/details, `Open in Explorer`, and authenticated status/queue inspection needed for safe stopping. If secure RC is unavailable, disable only those diagnostics/actions and show uncertainty; do not start no-auth RC.
- Start/stop/remount, bounded graceful stop, pending/failed/unknown write-back handling, safe cancellation, and explicit warned force-stop. Never equate process termination with successful cloud upload or clear caches during stop.
- A simple, safe explicit Exit policy immediately: ask before stopping active mounts, retain the application if stop is blocked/cancelled, and preserve caches. More desktop preferences arrive in Phase 8, but shutdown safety is not postponed.

**Prove:** mount disposable local, WebDAV/SFTP, and crypt fixtures using both protection modes and an existing external config; verify the launched config path, real Explorer access, a test write at the backend, independent mounts, both drive modes, and folder mounts. Plaintext mounting works without the unlock store/helper. Reject folder/network combinations and collisions; test failed starts/blocked unmounts, report unknown queue data honestly, and verify every state against observations. A fixture-backed GUI screenshot is not a mount test.

**Boundary:** retry/reboot reconciliation is completed in Phase 7. Until then, failures remain truthful and manually recoverable; do not add simulated `Recovering` loops. No separate transfer-job UI yet.

User-requested focused follow-up on 2026-10-16: persisted profiles now support
explicit, warned manual resume after an interrupted manager, using the original
reserved target/cache and fresh configuration validation. Automatic restart,
adoption and retry/reboot policy remain Phase 7 work. See
[restart verification](MOUNT_RESTART_VALIDATION.md).

User-directed recovery policy revision on 2026-10-18: backend definitions,
tokens and their compatibility are handled by rclone using the reviewed current
configuration. Do not gate resume on historical definition/token/executable
fingerprints, and do not require missing historical identity for schema-v1 runs.
Preserve their profiles, recorded target and cache; learn optional actual cache
paths from rclone. A supported, revalidated rclone update must remain usable for
pending-write recovery without a new profile, cache deletion or database edits.
Retain affected-rename guards and checks against actual cache/queue/handle
evidence so a different empty namespace cannot falsely complete a run with
recorded prior cache paths. Old runs without those observations rely on rclone's
cache reload. See [current update/recovery verification](MOUNT_RCLONE_UPDATE_VALIDATION.md).

### Phase 7 — Mount resilience, recovery, and external-dependency changes

**Priority:** P1. **Prerequisite:** Phase 6.

**Working outcome:** mount supervision handles actual failures and restarts without uncontrolled retry loops, unrelated process termination, lost profiles, or discarded pending writes.

**Implement as one phase:**

- Desired-versus-actual mount state, `Degraded`/`Recovering`/`Needs user action`, measured health, bounded exponential backoff/jitter, persistent retry accounting, manual retry/reset, and authentication/config failures that require user intervention.
- Automatic recovery is an explicitly chosen, durable per-profile preference,
  editable while mounted, stopped or awaiting retained-write review. Apply it to
  each regular mount or confirmed resume without repeated activation. Each new
  run has at most five attempts; automatic relaunches retain consumed attempts.
  Saving the preference never starts a mount, adopts a process or authorizes
  replay after a manager restart. Interrupted writes still require explicit
  reviewed resume. Existing profiles default to disabled without rewriting or
  migrating previous session flags. This user-directed revision (2026-10-20)
  does not introduce Phase 8 startup/automount behavior.
- App/rclone crash and restart reconciliation, PID reuse/ownership checks, stale target handling, suspended/offline sessions, full cache disk, and preserved VFS write-back state. Reconcile live manager-owned processes conservatively; never kill arbitrary rclone instances by name.
- Safe external executable-change detection before new launches, invalidated capability/provider caches, compatibility re-probing, and explicit behavior when a configured binary disappears or becomes unsupported. Running mounts retain their current process identity; do not force a global restart.
  A supported update, after executable validation and fresh capability probes,
  must not block retained-write recovery merely because the executable path,
  SHA-256 or version changed. Existing schema-v1/v2 profiles/runs continue through
  the regular recovery flow; no historical launch fingerprint is required.
- Re-run rclone-led discovery after executable/context changes for a default binding; pause new starts when its file identity/path is unresolved or different. Handle external config edits, removal, replacement, password changes, and stale controllers without silently changing the active source or overwriting newer data. Existing mounts retain their original operation context and need deliberate reconciliation, not name-based retargeting.
- Coordinate active-profile edits and configuration/protection/password changes with mounted workloads. Safely quiesce config writers and obtain consent for any required graceful stop/restart before a protection change; defer if pending writes or other writers make this unsafe. Preserve backup credential generations. Never silently apply a new cache path, remote, key, mode, or binary to a running process; after conversion, rebuild launches from verified mode instead of reusing stale helper arguments.
- Structured diagnostics and practical recovery actions for the above cases, without automatic cache deletion or optimistic zero-pending-write claims.

User-directed focused revision (2026-10-20): before presenting a mount config
conflict, attempt bounded read-only validation of the same approved source through
rclone. Normal OAuth access-token/expiry renewal under an unchanged authorization
grant and unchanged mounted settings may be reconciled without restarting the
process. Verify the owned process's actual config readback as well as a fresh
controller; do not assume an RC response proves a successful file reload.
Source/context/protection changes, changed grants/keys/options, unresolved reads
and remaining health/write failures still require action. Keep launch contexts
immutable, retry budgets unchanged and retained-write consent explicit. No
persistent compatibility fingerprint or automatic transaction replay is added.

**Prove:** in both protection modes, kill an owned mount process, interrupt network access, invalidate backend credentials, crash/restart the manager, fill a test cache volume, remove/replace the external binary, and interrupt write-back on disposable data. Exercise protection changes with active mounts, blocked quiescence, and post-change restart; plaintext recovery must not require an old unlock credential. Confirm bounded retries, ownership, cache retention, accurate stale/unknown status, and verified recovery where possible.
Also prove a real supported rclone version update at the same selected path with
queued writes, for both protection modes and schema-v1/v2 retained runs: revalidate
the new executable, resume using the preserved cache, read the exact uploaded
payload at the backend and clear recovery only after a verified normal stop.

**Boundary:** no autonomous dependency updater, scheduled transfers, or promise of conflict-free offline files. Login startup and complete tray behavior follow in Phase 8.

### Phase 8 — Desktop integration and diagnostics

User-directed desktop addition (2026-10-21): a configurable global window-toggle
shortcut, default Ctrl+Alt+Shift+C, follows btText's parsing/recording/apply
pattern. Save through native Preferences, retain the previous binding across
conflicts or failed saves, report unavailable registration, and preserve modal,
shutdown, tray and pending-write safety. No later-phase work is included.

**Priority:** P1. **Prerequisite:** Phase 7. **Status:** accepted by the user on 2026-10-21. **Release checkpoint:** none; first release follows Phase 10.

**Working outcome:** a complete native English/German remote/mount manager operates at login, from the main window or tray, and from the portable packaged build.

**Implement as one phase:**

- Per-user login startup and selective automount use the persisted source choice and config UUID. Resolve default bindings through rclone in the actual login environment; revalidate explicit/private paths. Changed/missing sources must not auto-switch or recreate a file; offer explicit pinning for shell-only location settings. In both config protection modes: plaintext uses no unlock prompt, helper, or credential-store prerequisite; encrypted uses the verified keyring/helper path. Integrate existing single-instance activation with hidden/tray state, keyboard-accessible tray/menu parity, close-to-tray preference, explicit Exit/restoration, and no focus stealing.
- Define 1.0 lifetime precisely: hiding the window keeps the same application's supervisor running. Explicit Exit gracefully stops its owned mounts or lets the user cancel; do not promise mounts survive full app exit unless a separate supervised service architecture is deliberately designed and tested. No such service is in 1.0 scope.
- Consolidated real Activity/log viewer, settings, mode-aware recovery guidance, dependency/version/compatibility details, and cache/remote-change limitations. Diagnostics exclude unredacted configs/backups **in either mode**, credentials, RC auth material, and private file content. Show config protection as nonsecret metadata, never dump the file to prove it.
- PyInstaller onedir/portable development packaging, migration/recovery validation, release manifest/SBOM/licenses, and clean-machine setup preparation. Final release packaging and the complete clean-machine release gate belong to Phase 10. Include the helper, pinned `keyring` Windows backend/bindings, and compiled German catalog; exclude external rclone/WinFsp payloads. Portable refers to deployment, not Windows credential portability. Encrypted config recovery on another computer/user requires its password and local registration; an unencrypted config needs no unlock credential, though backend keys/paths may require adjustment. A runtime credential-store failure must not prevent normal plaintext use.
- Full regression/quality matrix and NVDA acceptance on the packaged app in English and German; JAWS smoke where available; scaling/high-contrast checks; dependency-selection accessibility; documented known limitations and rollback/recovery guidance.

**Prove:** clean Windows with neither dependency, existing-dependency machines, external setup followed by rechecking and file-picker cancellation, **direct reuse of discovered/manually selected plaintext and encrypted configs plus optional private setup/import**, changed-default startup recovery, real remote/crypt management, drive/folder mounts, both-mode login automount, second-instance activation, keyboard tray restoration, pending-write shutdown, backup/restore/protection changes, and safe language switching. Include normal plaintext startup/automount with the credential store unavailable. All P1 paths work end-to-end; no fake/demo substitutes.

**Boundary:** no release in this phase. Phase 8 acceptance completes the desktop development milestone; it does not certify the first release. Continue with Phase 9 only when assigned. Preserve outstanding release checks for the Phase 10 close-out; the first 1.0 release is the final portable build.

### Phase 9 — Real transfers, previews, and destructive-operation safety

**Priority:** P2. **Prerequisite:** accepted Phase 8 (confirmed by the user on 2026-10-21). This is required development before the first release, not post-release work.

**Status:** Accepted by the user on 2026-10-27; preceding acceptance tests reported
passed. Historical [verification](PHASE9_VALIDATION.md) retains its original scope.
Unrecorded deferred release scenarios remain separate from phase acceptance.

**Working outcome:** real copy, move, and one-way sync jobs can be prepared, reviewed, executed, monitored, cancelled, and inspected afterward.

**Implement as one phase:**

- Actual transfer engine/jobs use config-scoped profiles and an immutable validated binding, never a same-named remote from a newly selected file. Apply the same protection-mode launch policy: plaintext needs no unlock store/helper, encrypted uses the scoped helper. Implement local/remote paths, profiles/history, filters, limits/concurrency, backup/versioning, and backend-aware integrity checks; config protection must not remove transfer features.
- The Transfers view appears now, connected to real rclone operations. Show only observed counters, throughput, totals and ETA when available; scope metrics to the correct job. Unknown totals remain unknown. Reflect retries, cancellation, partial completion, failure, and final results faithfully.
- **Size display (user clarification, 2026-10-24):** automatically choose decimal
  KB/MB/GB (1,000/1,000,000/1,000,000,000 bytes) for measured transferred and total
  sizes in lists, review and history details. Show units after each number, with
  unit-free column captions and exactly two localized fractional digits, rounded
  half up. Promote rounded 1,000 KB/MB to the next unit. Throughput uses the same
  format per second. KB is the minimum and GB the maximum display unit. Preserve
  unknowns, byte-based stored counters and precise saved bandwidth/input units.
- **Size unit preference (user clarification, 2026-10-24):** General preferences
  offers Standard (automatic), Bytes, KB, MB and GB. Store a locale-independent
  selection with an additive, backed-up settings migration. The default retains
  automatic units; fixed units never promote. Successful OK/Apply immediately
  updates measured sizes and rates in lists and subsequent review/history details.
  Cancel and failed saves retain the last applied display; preserve existing
  preference values, raw byte counters and precise bandwidth settings.
- Mandatory safe preview/review flow for destructive move/one-way sync, deletion/overwrite information, explicit confirmation, and conservative defaults. A dry-run is not a transaction or an immutable snapshot: detect invalidated settings and explain that remote data may change before execution.
- **Preview preparation (user clarification, 2026-10-24):** omit the stationary
  indeterminate gauge and animation timer when comparison totals are unknown.
  Keep persistent English/German status, selectable observed counts and safe
  cancellation that waits for observed completion. Do not invent percentages.
- **Readable review (user clarification, 2026-10-23):** omit internal UUIDs from
  displayed transfer summaries. Place deletion counts at the end of their
  file-count section, clearly distinguishing preview estimates and actual results.
  Preview summaries describe planned size/files and source removals with future
  wording; omit runtime speed/ETA and completed-transfer counters from previews.
  Actual transfers retain measured progress and completion results.
  Omit process exit codes from the review window; keep actionable errors visible
  and retain exit codes in history and internal failure detection.
  A validated preview shows Ready to transfer; explicit start consent remains
  required. Retain paths, limits, settings, measured results and error details in
  compact English/German text with native selection and safe defaults.
- **Review simplification (user clarification, 2026-10-24):** omit the separate
  Preview status input and redundant ready/loading start guidance. Keep the
  explicit Start button in the same dialog, with Cancel as the default. Explain
  actual invalid/expired previews with a text warning and retain all start guards.
- **Preview items (user clarification, 2026-10-24):** include a searchable native
  virtual list with Name as the first column and explicit affected Source or
  Destination for every operation. Filter/sort without GUI-thread I/O and expose
  selectable per-item details. Show affected directory groups separately from
  actual directory operations reported by rclone. Include reported file
  modification-time and metadata updates even when content compares equal;
  distinguish file and directory property changes in the item details. Require
  matching property evidence and rows before execution. Bound private temporary
  disk storage, validate structured operation evidence and refuse incomplete lists.
  Expired previews remain readable; explicit refresh runs a new dry-run and
  requires fresh confirmation. This does not introduce bidirectional sync.
- **Preview file sizes (user clarification, 2026-10-24):** add a Size column to
  planned-change rows using the saved size display preference and selected
  language. Use structured dry-run byte evidence, distinguish incoming content
  from old destination/backup sizes, and leave unavailable sizes unknown.
  Directory groups do not claim recursive byte totals.
- **Rclone tuning defaults (user clarification, 2026-10-22):** new profiles show
  bandwidth, transfer/checker concurrency, deletion and checksum defaults read
  dynamically from the selected rclone's public metadata on a worker. Numeric
  fields are filled and required; no hardcoded replacement values. Save stores
  the shown values, so later upstream changes affect new profiles. Empty
  filters/backup match rclone defaults. Remove fixed low-level retries,
  connection/idle timeouts, backlog and deletion timing. Explain the upstream
  origin, `-1` (unlimited) and `0` (block deletions) in English/German. Preserve explicit
  saved values and finite deletion enforcement. Mandatory preview, confirmation,
  single-attempt job policy and observable move reports remain safety requirements.
- Safe cancellation and retry, retained partial-result information, job locking and collision prevention, and no automatic destructive retries. Deleting a remote configuration remains distinct from deleting its content.
- **Failure dialogs and retention (user clarification, 2026-10-24):** failed
  previews and transfers open a selectable native error dialog. Retain safe
  preparation/start errors and completed results even when later readback fails.
  Preserve redacted errors across retries, profile removal, restart and history
  pruning. Page older retained errors with bounded reads; clean successful runs
  may still be pruned. Keep secret redaction and diagnostic bounds explicit.
- **Last profile result (2026-10-26 correction):** resolve each saved profile's
  latest run independently of history pagination and retain it through pruning.
  Preserve native status/counters/details and selection during paging and size
  preference updates. Recover retained old previews on restart without replay.
  Back up additive storage upgrades and show No recorded run when historical
  results are unavailable, including records already pruned by earlier versions.
- **Automatic configuration checks (user clarification, 2026-10-23):** remove
  Check configuration from transfer menus and the page. Reuse same-source
  read-only recovery automatically for blocked configuration or related operation
  failures on the active Transfers page. Defer during transfers/modal input;
  bound automatic attempts and open existing recovery only when needed. Keep
  deliberate F5/Ctrl+R retry and fresh explicit transfer review/start authority.
- **Concurrent mounts (user clarification, 2026-10-22):** allow profile edits,
  previews and transfers with existing mounts. After explicit review, warn only
  when an owned mount process is running; require Yes for that start, with No as
  the default. Explain pending-upload/open-file conflicts, possible data loss and
  delayed mount visibility. Recheck at execution; preserve configuration mutation,
  single-transfer, endpoint and new-mount/recovery guards.

**Prove:** disposable uploads/downloads/remote-to-remote jobs with both config protection modes, empty/changing destinations, deletions, network failure, cancel/retry, partial errors, unavailable counters, and final backend verification. Plaintext jobs never acquire a dummy config credential; encrypted jobs fail safely when theirs is missing. Keyboard/NVDA exposes genuine progress without excessive speech; German/package checks cover new UI.

**Boundary:** no scheduler or bidirectional sync in this phase. No simulated job progression when a backend cannot report a total.

### Phase 10 — Scheduling, controlled maintenance, and first accepted 1.0 release

**Status:** accepted by the user on 2026-11-04. Current work is limited to
general bug fixes and preparation for the first beta test. See
[dated Phase 10 candidate evidence](PHASE10_VALIDATION.md),
[ADR 0010](adr/0010-scheduling-maintenance.md) and [usage](SCHEDULING.md).
The full automated gate and portable package results in that report describe
their recorded source/artifact, before subsequent changes. They do not certify
a new beta package or publish the first 1.0 release.

**Priority:** P2. **Prerequisite:** Phase 9. **Release checkpoint:** first release, version 1.0, only after this phase is complete and all blocking release gates pass.

**Working outcome:** saved jobs run under defined scheduling rules without unintended overlap or unapproved destructive behavior, dependency detection and existing-rclone selection respect ownership and accessibility, and the portable application meets the first-release gates.

**Implement as one phase:**

- Persistent scheduler with supported login/time/interval/event triggers, collision/deduplication locks, history, missed-run/restart policy, local Windows time/DST tests, and explicit automatic-execution consent. **Local-time clarification, 2026-10-27:** remove per-schedule time-zone selection; daily HH:MM uses current Windows yearly/DST settings. Recalculate future deadlines when those settings change and when migrating old zones, without executing an overdue deadline from the old zone. **User clarification, 2026-10-27:** the checkbox authorizes unattended COPY/MOVE/SYNC, including overwrites, moves, deletions and execution alongside mounts. Explain those effects briefly in EN/DE. Successful automatic runs need no human review; internal previews and safety validation remain. Only errors, interruptions or invalidated settings require intervention. Former additions-only consent must not silently grant this broader authority. Revalidate each job's bound config UUID/path and its current protection at execution time; pause a missing/changed source rather than following a new default; plaintext jobs have no unlock-store prerequisite and encrypted credential failures require action, not a downgrade. Pause launches during protection changes. In-process schedules run only while the app/tray supervisor runs; any OS scheduler integration must be explicitly implemented and separately tested.
- Richer real VFS queue/cache and capability diagnostics, notification preferences/quiet mode, and safe supported cache actions. Never synthesize an empty queue when the API cannot supply it.
- **Scheduled authority correction, 2026-10-28:** automatic consent pins all
  selected remote/wrapper dependency settings. Persist only the approved file
  revision and retain semantic comparison evidence in memory. Changed selected
  settings or a changed revision without prior session evidence after restart
  require explicit reapproval. Verified access-token renewal and unrelated edits
  remain compatible in session; existing unsealed automatic plans pause once.
- **Atomic completion correction, 2026-10-28:** terminal occurrence history,
  active-claim release and required schedule pause commit in one SQLite
  transaction. Failed writes retain unfinished intent for startup recovery;
  failure-persistence errors suspend dispatch and retain process ownership.
- **Manual review release correction, 2026-10-28:** discarded manual reviews
  release only their matching run's authority on the worker, including declined
  or failed start checks. Expired manual authority cannot block idle scheduling;
  fresh reviews and occurrence-owned deferred automatic previews retain their
  guards. Dismissal preserves readable preview/history data and never starts a job.
- Revalidate the selected external rclone and detect WinFsp without modifying either. Selecting a different existing executable remains explicit and workload-coordinated. Dependency installation, maintenance, repair, update and rollback are outside product scope.
- Portable application upgrades preserve source bindings, external configs, mount/transfer profiles, credential references, and existing entries; they do not force a private copy or redirect an old private configuration to a new default. Retain passwords still needed by configs/backups; any credential removal is explicit, recovery-aware, and limited to exact application-owned entries.
- Final portable onedir/ZIP release candidates covering all ten phases. Run the full regression/quality/security matrix, source/protection and migration/recovery checks, English/German packaged NVDA acceptance, JAWS smoke where available, scaling/high contrast, actual login, and clean-machine portable/dependency-discovery acceptance. Resolve recorded earlier failures and deferred release checks; historical phase acceptance and isolated counterchecks do not replace current successful release evidence. Refresh manifests, SBOM/licenses, compatibility evidence, known limitations and rollback guidance for the final artifacts.

**Prove:** schedules in both protection modes survive restart without duplicate destructive runs, use the current validated mode after conversion, and distinguish plaintext readiness from encrypted missing-credential failures. Test missed triggers/timezones, outages/pending writes, ownership protections, missing/invalid/changed-dependency recovery, and the complete English/German/NVDA regression on the final portable 1.0 build. The first release requires accepted outcomes for all ten phases and successful blocking release gates.

**Boundary:** P3 features are not included. Prepare separately approved designs/phases for bisync, an actual offline sync engine, the Rust Explorer COM extension, extended file management, and other operating systems.

## 13. Decisions, defaults, and unresolved validation experiments

| Topic | Decision / required proof |
|---|---|
| Main GUI | Native wxPython, never embedded web UI |
| wxPython baseline | 4.3.2 as requested on 2026-10-15; pin the exact release and verify NVDA/packaging |
| Rclone version | Use an existing compatible external binary; record tested API baselines, not a bundled pin; no implicit update |
| Configuration file | One active `ConfigBinding`; default discovered by rclone and used in place, explicit file used in place, or optional private setup/import. Both protection modes supported; no mandatory copy |
| Default discovery | Selected executable + `rclone config file`, no manager `--config` during discovery; preserve supported location inputs including exact `RCLONE_CONFIG`; validate the result, no guessed search order |
| Runtime config path | Explicit verified absolute path from the active binding, frozen per operation; default mode is re-resolved at startup/context changes, never silently switched |
| External config ownership | Reuse without moving/taking ownership; original edits/refresh disclosed, existing permissions respected, no deletion on detach/cleanup, conflict-aware shared-file recovery |
| Source switching | Safe idle boundary, explicit confirmation, config-scoped profiles/credentials, no implicit merge/retargeting or overwrite |
| Credential storage | P1 Windows Credential Manager via explicit `WinVaultKeyring` for encrypted unlock passwords only; no fallback/password blobs, no keyring access for normal plaintext operation |
| Credential persistence | Explicit `persist = "local machine"` / `CRED_PERSIST_LOCAL_MACHINE`; current user across logins on this computer, not machine-wide access or enterprise roaming |
| Credential recovery/rotation | Separate generations, verified re-registration, recoverable transitions, and retention of credentials required by encrypted backups even if the active config is plaintext |
| Protection conversion | P1 explicit enable/remove, validated candidate and target state, safe writer quiescence, mode-aware backup, rollback/reconciliation, no automatic downgrade |
| Config backups | Same-mode by default; plaintext backups do not require keyring; encrypted backups record required credential generations; export/restore downgrade requires consent |
| Crypt | Full configuration and dependency validation, P1 |
| Windows mount mode | Both fixed/disk and network for drive letters; folder only fixed/disk |
| Process model | One supervised foreground rclone subprocess per mount |
| RC security | Loopback only, authenticated, unique endpoint, no `--rc-no-auth`; secret-bearing remote config operations use RC JSON, not CLI args |
| Config password delivery | Encrypted: scoped Windows keyring/password-command helper; plaintext: no password, active credential reference, helper, or password environment override |
| Mount lifecycle | Safe reconciliation, no unbounded retries, preserve pending cache writes |
| Tray | Optional convenience, never the only way to perform an action |
| Offline files | Not claimed for VFS cache; real offline sync needs new design |
| Explorer dynamic menu | P3 native Rust DLL + IPC; not Python in Explorer |
| Shipping | First release is 1.0 only after Phase 10: final portable standalone ZIP; earlier builds are development artifacts; application artifacts exclude rclone/WinFsp |
| Missing rclone | Offer detected-executable selection, Browse, Check again, official instructions or Close |
| Missing WinFsp | Report missing runtime and external-setup guidance; recheck; only mounting is blocked |
| Localization | Babel catalogs and Python gettext; English source plus German per completed phase |
| Language switching | Persist System/English/Deutsch; apply at a safe user-controlled next startup |
| User-facing progress | Actual measurements or explicitly indeterminate stages; never fabricated percentages |
| Codex work unit | One complete phase, with all its applicable implementation/test/docs obligations |
| Git changes | No automatic commits/pushes/tags; output a meaningful English suggested commit message |

**Experiments to run early (do not skip):**

1. Verify wxPython 4.3.2 with CPython 3.15 on Windows x64: native labels/lists/dialogs, focus, menu keys, English/German resources, and a working standalone build. Pin the actual tested versions in the locked environment. Complete tray-specific checks when Phase 8 implements tray behavior.
2. In Phase 3, first prove actual rclone-led discovery and direct existing-file use via the Section 10 matrix, plus manual selection, changed defaults, and private-config migration without copying or silent switches. Then verify real Windows keyring store/read/delete, local persistence, unavailable/missing paths, fresh-login access, and source/packaged password helper behavior with external rclone. Separately prove that ordinary plaintext create/load/save/restart never needs backend initialization, a credential entry, or helper invocation, including when the store is unavailable. Test spaces/Unicode, override sanitization, and no fallback backend.
3. In Phase 3, verify empty-config initialization and import/backup/export/restore in both protection modes; imports preserve source mode unless conversion is explicit. Verify both conversion directions and interrupted-state recovery using actual rclone operations, complete field preservation, and mode-aware leak/ACL checks. A failed encryption check is not proof of plaintext. Encrypted password rotation must never create a plaintext intermediate; deliberately authorized plaintext output is tracked separately.
4. Verify authenticated RC `config/create`/`config/update`/`config/password` and crypt continuations in both config modes. Secret-bearing input belongs in protected JSON/process memory, not CLI arguments, ordinary stdout/logs, or diagnostics. Persistence is limited to the chosen rclone config and authorized mode-aware files; the helper's private password pipe is the encrypted-only exception. Test config protection preservation during backend token refresh.
5. Verify authenticated per-mount RC with htpasswd and dynamic ports against the selected compatible external rclone version; provide a controlled no-RC mode if support is missing.
6. Verify native directory mount behavior, fixed/network modes, healthy mount readiness, and unmount under pending write-back on Windows 11 with WinFsp.
7. Verify the PyInstaller package includes wx dependencies, `keyring` and its Windows backend/bindings, the credential-retrieving password helper, license notices, and the compiled German catalog, but **neither rclone nor WinFsp**; it must work with user-installed external dependencies and accurately report missing dependencies with external-setup guidance and rechecking.
8. Verify real dependency discovery and existing-rclone selection on clean Windows and existing-dependency machines, including missing/invalid/changed executables, multiple candidates, file-picker cancellation, restart persistence and WinFsp runtime states. Confirm that no dependency download, installation, update, repair, rollback or elevation action is exposed. Recheck after external setup; no timer-based success states.
9. Verify discovery and operation with multiple external rclone versions, an invalid explicit path, a replaced executable, and no global PATH change. Record a proven minimum API baseline instead of inventing one.
10. Verify Babel extraction/update/compile and the additional validation script catch untranslated/fuzzy application strings, broken placeholders, plural mistakes, missing package resources, and locale-dependent command serialization.

These are **verification gates**, not invitations to skip required P1 features. If an experiment disproves an assumption, update an Architecture Decision Record and implement a safe supported design while preserving the functional/security requirement.

## 14. Definition of done and Codex instructions

A phase is **accepted** only when its implemented behavior, tests, documentation, English/German catalogs, accessibility, and recovery match its criteria and relevant earlier requirements still pass. From Phase 3 onward, applicable workflows must support **existing configurations in place and optional private configs, each plaintext or encrypted**. Rclone-led discovery, manual selection, ownership/conflict safety, and source identity are acceptance gates. Forced private copies, guessed discovery paths, silent source switches, mandatory encryption, or dummy plaintext credentials are regressions. The app must work from its documented entry point without test fixtures or undocumented config/database edits. Checkboxes, screenshots, mock suites, success logs, and animated gauges are not evidence of a working backend.

Each phase report must separate these results:

- **Implemented:** named workflows connected to actual adapters and persisted state where needed.
- **Verified automatically/in integration:** commands executed and observed results, with actual dependency versions and disposable fixtures used.
- **Verified manually:** exact keyboard/NVDA/JAWS/packaged-language scenarios actually performed.
- **Pending or blocked:** missing environments, credentials, unresolved failures, or incomplete implementation, without representing any of these as passed.

If implementation is complete but a required manual gate could not be run, use the status `Implementation complete — acceptance pending`. Do not state "all tests pass" when that statement omits required checks. Known security/data-loss defects are blockers even if the current automated suite is green.

### First phase instruction

```text
Read docs/IMPLEMENTATION_PLAN.md, the existing repository, and any existing
AGENTS.md, architecture decisions, and phase-status records.

Implement Phase 1 completely and only Phase 1. Reuse working existing code.
Deliver a real native Python/wxPython application with persisted settings,
actual external rclone/WinFsp discovery, working executable selection,
English-source/German UI via Babel and gettext, and a standalone packaging
smoke path without bundled rclone or WinFsp.

Complete all Phase 1 code, applicable negative paths, tests, translations,
and documentation. Do not stop after scaffolding. Do not add fake data,
placeholder services, invented progress, or screens for later features.

Run and report available checks. Explicitly list Windows/NVDA/package checks
that could not be performed; do not mark them passed. Update phase status.
Do not commit, push, or tag. End with a meaningful English suggested commit
message. Stop after Phase 1.
```

### Subsequent phase instruction

Replace `N` with one phase number from Section 12:

```text
Implement Phase N completely from docs/IMPLEMENTATION_PLAN.md. Inspect the
existing code and phase evidence first, preserve working behavior, and verify
the prerequisites. Do not implement later phases or restart the project.

The phase includes all its real adapter/service/UI/persistence behavior,
error and recovery handling, accessibility, Babel-managed English/German
text, relevant tests, and documentation. No production mocks, fake progress,
no-op handlers, or later-feature screens. Treat unknown state honestly.
For applicable phases, preserve both plaintext and encrypted configuration
support. Use existing files in place and delegate default discovery to rclone;
do not force a private copy, reimplement the search order, silently switch
sources, force encryption, or access keyring for ordinary plaintext use.

Run all available relevant checks and record their actual results. Report
unrun checks and blockers separately; do not silently reduce scope to make
the phase look complete. Update docs/PHASE_STATUS.md.
Do not create a Git commit or push. Provide a meaningful English suggested
commit message and stop at the phase boundary.
```

For an existing repository, the current implemented phase is determined from code **and evidence**, not the old M0–M7 labels. Map existing work to the new phase outcomes and complete only the gaps. There is no requirement to throw away working earlier implementations.

## 15. Authoritative documentation and constraints

The supplied **Keyring + Config Modes revision** remains the basis for retained product, accessibility, backend, phase, localization, and optional-encryption requirements. The 2026-10-27 scope revision removes all product dependency-installation and maintenance requirements. **This revision implements the user's new specification in the plan:** existing configurations are usable directly, and default-path discovery is delegated to the selected installed rclone. It supersedes the mandatory private-path/copy-based adoption rule, not the established safety or keyring requirements. Binding/ownership, source switching, shared-write handling, and tests are application design decisions, not claims that code exists or Windows tests ran. References [R16–R18] and the relevant general rclone documentation/source were checked on 2026-10-13 for discovery and shared-file behavior. The original CPython 3.14/wxPython 4.3.1 baseline was confirmed on 2026-10-13; the user's 2026-10-15 request supersedes it with CPython 3.15/wxPython 4.3.2 as described in Section 2. Other references and version choices are retained from prior revisions, not independently reverified here. Codex must inspect the matching selected versions and produce actual integration evidence; documentation is not acceptance.

**References for additions and changed integration choices:**

- [R1] Rclone installation, Windows external executable and WinFsp prerequisite: <https://rclone.org/install/>
- [R2] Rclone release signing and authenticated release checksums: <https://rclone.org/release_signing/>
- [R3] Official WinFsp runtime/driver distribution: <https://winfsp.dev/rel/>
- [R4] Windows WinVerifyTrust: <https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust>
- [R5] Babel catalog workflow: <https://babel.pocoo.org/en/latest/messages.html>
- [R6] Babel command-line extraction/init/update/compile: <https://babel.pocoo.org/en/latest/cmdline.html>
- [R7] Python 3.15 gettext runtime: <https://docs.python.org/3.15/library/gettext.html>
- [R8] Rclone encryption-set/password-command rotation behavior: <https://rclone.org/commands/rclone_config_encryption_set/>
- [R9] Python `keyring` API, backend configuration, and error behavior: <https://keyring.readthedocs.io/en/latest/>
- [R10] Official `keyring` Windows backend (`WinVaultKeyring`), persistence property, and required bindings; consult the tag matching the project lockfile: <https://github.com/jaraco/keyring/blob/main/keyring/backends/Windows.py>
- [R11] Windows `CREDENTIALW`, generic credentials, and persistence semantics: <https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw>
- [R12] Windows Credentials API user-context read/write/delete behavior: <https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credreadw>, <https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew>, and <https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-creddeletew>

- [R13] Rclone encryption check, including the nonzero result for both plaintext and failed decryption: <https://rclone.org/commands/rclone_config_encryption_check/>
- [R14] Rclone configuration-encryption removal and old-password helper: <https://rclone.org/commands/rclone_config_encryption_remove/>
- [R15] Rclone configuration storage, obscured passwords, and optional config encryption: <https://rclone.org/docs/#configuration-encryption>
- [R16] Rclone default/configured path query: <https://rclone.org/commands/rclone_config_file/>; optional path diagnostics: <https://rclone.org/commands/rclone_config_paths/>
- [R17] Rclone configuration-location selection, portable/default paths, write requirements, and replacement/link handling: <https://rclone.org/docs/#config-string>; environment inputs/precedence: <https://rclone.org/docs/#environment-variables>
- [R18] Official rclone config path implementation and config commands; use the tag matching the selected binary when verifying behavior: <https://github.com/rclone/rclone/blob/master/fs/config/config.go> and <https://github.com/rclone/rclone/blob/master/cmd/config/config.go>

**Retained component references:** read the matching version before working on its component.

- Rclone configuration encryption and password-command: <https://rclone.org/docs/#configuration-encryption>
- Rclone encrypted-config management: <https://rclone.org/commands/rclone_config_encryption/>
- Rclone noninteractive backend setup: <https://rclone.org/commands/rclone_config_create/>
- Rclone backend option discovery: <https://rclone.org/commands/rclone_config_providers/>
- Rclone crypt, including the limitations of obscured passwords: <https://rclone.org/crypt/>
- Rclone Windows mounts, WinFsp, disk/network differences, VFS caching: <https://rclone.org/commands/rclone_mount/>
- Rclone RC, security warnings, config, VFS and job APIs: <https://rclone.org/rc/>
- Rclone bidirectional sync warnings: <https://rclone.org/commands/rclone_bisync/>
- wxPython `wx.Accessible` and Windows accessibility support: <https://docs.wxpython.org/wx.Accessible.html>
- Windows 11 Explorer extension API for later P3 integration: <https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/integrate-packaged-app-with-file-explorer>
- wxPython release history: <https://www.wxpython.org/pages/changes/>

**Final rule:** Deliver a real native Windows application, not a convincing simulation. It must be practical with NVDA, work in English and German, use separately installed dependencies, and use existing rclone configurations in place with rclone-led default discovery and optional encryption. Private copies remain a choice, not a requirement. Changed paths, shared-file edits, network errors, crashed processes, invalid backends, missing dependencies, or lost credentials must not silently switch source/protection, corrupt configuration, lose pending files, invent success, or cause uncontrolled background behavior.
