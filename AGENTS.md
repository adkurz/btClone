# AGENTS.md — btClone

Repository-wide instructions for Codex. The detailed product specification and phase acceptance criteria belong in `docs/IMPLEMENTATION_PLAN.md`; this file defines the working rules and invariants that must remain true throughout development.

## 1. Read first and keep the scope bounded

- Before editing, read the current implementation plan, `docs/PHASE_STATUS.md`, relevant architecture decisions in `docs/adr/`, and the affected code and tests. Inspect the working tree and preserve existing user changes.
- Use the revised ten-phase plan that includes direct use of existing configurations, optional configuration encryption, Windows Credential Manager through `keyring`, external dependencies, and Babel localization. Do not restore superseded requirements from older plans.
- When assigned a phase, implement its complete end-to-end scope: backend, native UI, persistence, error handling, localization, tests, and documentation. Internal steps do not require separate approvals. Stop at the phase boundary; do not stop after scaffolding or implement later phases without authorization.
- For a focused fix or smaller change, complete that request without expanding it into an entire phase. Reuse working code rather than restarting the project or adding speculative abstractions.
- Explain significant refactors before making them. Verify unfamiliar APIs against the selected dependency versions or a small real experiment. Record unresolved conflicts or blockers instead of guessing or weakening requirements.

## 2. Git: suggest commit messages, never commit

**Do not run `git commit`, amend commits, push, merge, create tags or releases, or otherwise publish changes. Leave the changes for the user to review and commit.**

- Do not reset, discard, overwrite, or clean unrelated user changes. Inspect diffs before finishing.
- After **every completed logical change**, provide a meaningful **English suggested commit message**. This includes small fixes, tests, translations, documentation changes, and complete phases; do not reserve messages for phase completion.
- A logical change is a coherent deliverable, not each individual file save. Report its message when that deliverable is complete without pausing an assigned phase for approval. When several independent changes are reported together, provide a distinct message for each.
- Use a specific imperative subject describing what actually changed. Add a short body when necessary to explain behavior or scope. Never imply that tests or acceptance gates passed when they did not. For partially completed work, describe only the changes actually made.

## 3. Technology and maintainability

- Use CPython 3.15 x64 (3.15.2 pinned in `.python-version` after the authorized 2026-10-26 dependency refresh) and wxPython 4.3.2, native Windows controls, `uv`, SQLite, and PyInstaller onedir packaging. Pin the selected exact wxPython version in `uv.lock`. Verify native accessibility and packaging with that version; subsequent dependency updates require explicit lockfile changes and regression evidence.
- Keep domain logic, application services, rclone integration, Windows adapters, persistence, and UI separate. Controllers stay thin. Use typed protocols, dataclasses/enums, and explicit dependency boundaries without a heavy framework.
- Add type annotations to public interfaces and nontrivial models. Keep strict mypy checking for core/domain/services. Aim for fewer than 300 logical lines per Python module; split modules above 400 unless a documented exception is justified.
- Write useful docstrings and comments for public APIs, invariants, security decisions, concurrency, and Windows resource ownership. Avoid comments that merely repeat the code. Prefer clear names, focused functions, and explicit error types.
- Only the GUI thread may modify wx widgets. Keep filesystem, network, credential-store, and subprocess work off that thread; dispatch UI updates through the established queue or `wx.CallAfter`. Bound workers, queues, logs, waits, and retries.
- Do not hide exceptions, insert unexplained type suppressions, remove safety checks, or weaken tests to obtain a green result. Preserve data through explicit migrations and recoverable transactions.

## 4. Accessibility is a release requirement

Use standard native wx controls, dialogs, menus, and file pickers. Do not replace them with web views, custom-drawn primary controls, or pointer-only interactions.

- Every input needs a persistent label and a verified accessible name, role, state, and value. Password values must not leak through ordinary status or error announcements.
- Provide complete keyboard navigation, predictable focus restoration, and the shortcuts defined in the plan. `Shift+F10` and the Menu key must expose the same contextual actions as right-click. All tray actions also need a main-window alternative.
- Keep errors selectable and actionable. Status changes must remain reviewable without stealing focus or repeatedly interrupting speech. Never rely solely on color, icons, hover, or drag-and-drop.
- Check German text expansion, scaling, high contrast, first-run setup, and recovery dialogs. Test relevant workflows with NVDA on Windows and the packaged build; retain JAWS compatibility and record JAWS checks when available. Automated label tests do not replace screen-reader acceptance.

## 5. Production behavior must be real

- Every enabled action must invoke working services and real adapters. Settings must affect subsequent operations. Do not ship no-op handlers, sample remote lists, simulated mounts, fake installers, or success-only stubs.
- Mocks, fake clocks, recorded responses, and injected failures belong in tests only. Missing dependencies must produce an honest unavailable state, never activate a simulated production backend.
- Introduce future screens only when their workflows are implemented. Temporarily disable implemented actions when prerequisites are missing, with an accessible explanation.
- Derive status and progress from actual process, filesystem, API, or byte-count evidence. Unknown totals remain unknown; use descriptive text or an explicitly indeterminate indicator. A started process is not a mounted filesystem, a completed download is not an installed dependency, and requested cancellation is not completed cancellation.

## 6. External rclone and WinFsp

- Never bundle rclone or WinFsp in application artifacts. Discover and validate an existing compatible rclone executable, support manual selection, and use its confirmed absolute path. Revalidate executable changes without silently switching versions or disrupting existing mounts.
- Only detect dependencies and offer selection of detected rclone installations, browsing for an existing rclone executable, and rechecking. Dependencies are installed and maintained outside btClone. Do not implement dependency downloads, installation, update, repair, rollback, installer elevation, or global `PATH` changes. Preserve old binaries and installation evidence without reading historical installation databases or providing legacy installer compatibility.
- Detect WinFsp separately. Its absence blocks mounting, not configuration management or non-mount transfers. Keep the app and rclone unelevated; never launch or elevate an external installer. Preserve externally owned installations during cleanup and uninstall.

## 7. Existing configuration files and source identity

Support `RCLONE_DEFAULT`, `EXPLICIT_PATH`, and optional `MANAGED_PRIVATE` sources, with one active `ConfigBinding`. Source, ownership, protection, and readiness are separate concepts.

- For default discovery, run the selected rclone's `config file --ask-password=false` without supplying `--config`. Let rclone decide the location; do not reproduce its search order in Python or create a file to make discovery succeed.
- Preserve approved location inputs, especially the exact `RCLONE_CONFIG` variable and relevant profile/home/AppData/XDG context. Distinguish unset from empty. Strip inherited password commands, password values, and unapproved backend/RC/debug overrides. Never execute shell profiles to discover a config.
- Use existing files **in place**. A native file picker must also support explicit selection. No mandatory import, copy, relocation, encryption, or password rotation is allowed. Opening alone must not alter file contents or permissions; private creation/import is a separate optional workflow.
- After validation and consent, pass the same confirmed absolute `--config` path to all related controllers, mounts, automounts, and jobs. Rediscover default sources at the specified boundaries; do not silently follow a changed path or replace a missing file with an empty config. Preserve relative-path context.
- Bind profiles and credentials to stable config UUIDs, not just remote names or paths. Source switching requires validation and safe workload coordination. Preserve existing private installations on upgrade; detaching or uninstalling must not delete an external configuration.
- Reload through rclone and detect external edits, stale controllers, and token updates. Preserve unknown fields and current credentials. Application locks do not control independent writers: defer unsafe writes/restores rather than overwrite newer state or claim universal atomicity. Do not silently rewrite external ACLs.

## 8. Configuration protection and credentials

- Treat unencrypted and encrypted configurations as equally supported choices across all source modes and applicable features. Plaintext operation must not initialize/probe keyring, request an unlock password, create a credential entry, or invoke a password helper.
- For encrypted unlock passwords, use the explicit `keyring.backends.Windows.WinVaultKeyring` adapter behind `SecretStore`, with the plan's verified same-user local persistence. No automatic backend selection, plaintext/null fallback, direct DPAPI implementation, or application-managed password blobs.
- Preserve an existing encrypted file's password. Validate and register it only with consent. Use stable credential references and immutable password generations; retain those needed by backups or recovery. Missing credentials require recovery, never silent decryption or replacement.
- Supply unlock secrets through the scoped `--password-command` helper and its private stdout pipe, never process arguments, environment values, logs, SQLite, or temporary password files. Use the same verified backend policy in source and packaged helpers.
- Backend secrets remain in rclone's configuration. Authorized plaintext configs and mode-aware backups/exports/transaction files are narrow storage exceptions, not permission to log secrets or create dumps. Restrict new application-owned sensitive artifacts and exclude secret-bearing files from diagnostics.
- Use rclone's supported operations for encryption, rotation, and removal. Require confirmation, mode-preserving backup, writer coordination, validation, and recoverable commit logic. A failed unlock does not prove plaintext. Config protection changes must not change `crypt` keys or cloud content; `rclone obscure` is not secure encryption.

## 9. Process and data safety

- Use validated argument lists, absolute executables, `shell=False`, bounded output, deadlines, and cancellation. Treat subprocess output, JSON, paths, and provider metadata as untrusted input.
- Discover backend options dynamically through supported rclone APIs. Send backend credentials through authenticated loopback RC JSON, not command-line values. Bind RC to loopback only, require authentication, and never use `--rc-no-auth` as a fallback.
- Supervise one foreground rclone process per mount with immutable launch context, isolated cache paths, readiness checks, and explicit ownership. Never terminate arbitrary rclone processes by name. Preserve pending writes during stop, crash recovery, and source/protection changes.
- Back up before manager-requested configuration mutations and avoid stale full-file rollback. Distinguish deleting a remote definition from deleting cloud data. Never clear caches as a generic repair. Do not claim VFS caching provides a complete offline synchronization engine.

## 10. English and German localization

- English is the source language and fallback; deliver German translations with each change. Use Python `gettext` at runtime and Babel for extraction, catalog updates, validation, compilation, and appropriate display formatting.
- Translate complete literal messages, interpolate named placeholders afterward, and use plural/context support where needed. Include labels, accessible descriptions, errors, warnings, and recovery text. Keep protocol values, option keys, paths, and persistence locale-independent.
- Update POT/PO files and compile/include MO resources. Check missing/fuzzy entries, placeholders, plurals, and extraction drift; compilation alone is insufficient. Keep documented English fallback for unknown upstream provider metadata. Language changes apply at a safe user-controlled restart, not by interrupting mounts.

## 11. Verification, documentation, and final report

Development, verification and builds are performed locally through manually invoked documented commands. Do not introduce GitHub Actions or other hosted automation unless the user explicitly requests it; hosted execution is not a phase requirement or blocker.

Use the repository's documented commands and locked environment. Run relevant Ruff lint/format checks, mypy, pytest, Babel/catalog validation, security checks, and integration/package tests. Do not invent script names or assume an unexecuted command passed.

- For a bounded focused change, use `uv run --locked python scripts/check.py --quick` for development feedback and add affected integration/native files or node IDs with `--tests`. Select workflows by behavioral impact, including applicable source/protection cases; native UI and packaged workflow tests run in English only. Retain English/German catalog, translation, fallback and locale-formatting tests; see `docs/TESTING.md`. Run the unchanged full `scripts/check.py` gate for final phase/release evidence, broad refactors, or changes whose impact cannot be bounded. Quick results do not establish full coverage, dependency-audit, package, or manual acceptance.

- Add regression and negative-path tests with each functional change. Use disposable files, isolated credential namespaces, and test backends, never production configurations or cloud data. Dependency/driver installation is outside product scope; test detection/selection without modifying existing components.
- Wording and terminology are developer decisions, not standalone test contracts. Do not add tests for pure text changes, copy paragraphs into expected values, or enforce catalog-wide word bans. Add text assertions only when they provide concrete functional, security, or accessibility value; retain technical catalog, placeholder, plural, fallback, and locale-formatting checks.
- From Phase 3 onward, cover applicable source modes and both protection modes, including direct-use preservation, external changes, missing credentials, and plaintext operation without keyring. Every phase requires real integration evidence appropriate to its scope, not only mocks.
- Record actual checks separately from unrun Windows, NVDA/JAWS, live-account, and packaging checks. Missing environments do not excuse fake implementations. Use `Implementation complete — acceptance pending` only when implementation is complete but required acceptance remains unverified. Known security, data-loss, or critical accessibility defects block acceptance.
- Update `CHANGELOG.md`, phase status, relevant documentation/ADRs, known limitations, and accessibility/localization impact notes as appropriate. Keep the documented entry point runnable without test fixtures or manual hidden-state edits.
- Keep documentation focused on current development needs. Consolidate verification procedures and unresolved blockers in `docs/TESTING.md` and `docs/KNOWN_LIMITATIONS.md`; record concise results in the changelog and detailed local evidence with the tested artifact. Do not create historical phase reports or documentation archives.

Finish each change report with what now works, the main files changed, security/accessibility/localization effects, actual commands and results, unrun checks or blockers, and phase status when applicable. Always include the required English commit suggestion, for example:

**Suggested commit message**

```text
Support existing rclone configurations without copying them
```

The message must describe the actual change being reported; do not reuse this example indiscriminately and do not execute a commit command.
