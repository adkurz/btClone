# 0002: External dependency detection and selection

Date: 2026-10-27.
Supersedes the 2026-10-13 assisted-installation decision at this path.

## Decision

At the user's request, btClone only detects external rclone and WinFsp. Keep
safe PATH/registry discovery, validation, explicit selection of a
detected rclone installation, browsing for an existing executable, and rechecking.
The native selector retains labelled paths/versions/states, selectable Details,
keyboard/context actions and focus restoration in English and German.

Remove installation/download consent and progress, installer workers and launch
helpers, MSI/UAC execution, rclone update/rollback and WinFsp maintenance actions.
Missing dependencies require external setup followed by Search again. Help retains
official instructions. Missing WinFsp blocks mounting only; a detected runtime is
not proof of mount readiness. All normal app/rclone operations stay unelevated.

Preserve selected executables, configurations, credentials, caches and unrelated
files. Historical installation journals are ignored. There is no installer
compatibility adapter or fixture generator; create no journal, resume no old
operation and perform no installer reconciliation/cleanup. Every detected
executable still passes normal validation and must be explicitly selected.
No global PATH changes or bundling.

The 2026-11-01 correction separates saved-choice revalidation from explicit
discovery. Startup checks the saved choice first. Search again / F5 /
Ctrl+R while Installations is visible searches PATH and the existing discovery
sources anew, even if the saved executable is missing, invalid or still ready.
Include its current assessment once beside newly validated alternatives; never
select a replacement automatically. The selector owns rechecks regardless of the
underlying main-window tab and restores its initiating control's keyboard focus
after completion while focus remains in that dialog. EN/DE guidance describes
the explicit Use selection step.

The subsequent 2026-11-07 correction automatically searches the existing
candidate sources when saved-choice validation reports a missing executable,
including at startup. The missing saved choice remains visible alongside freshly
validated alternatives; no Search again action is needed to find a relocated
installation. A ready, invalid or failed saved choice still needs an explicit
rescan to search alternatives. Selection authority, bounded worker execution and
search-error reporting remain unchanged.

The 2026-11-07 correction reads the current Windows user/system PATH for every
candidate search through `CreateEnvironmentBlock` with the current user's token
and inheritance disabled. Windows merges and expands the installed environment,
so changes made after btClone started are visible on Search again without a
restart. Do not append stale inherited entries or modify process, system or user
environment settings. A Windows environment-read failure reports a failed search
rather than silently searching stale values. Saved-choice revalidation, safe
local-path filtering, bounded discovery and explicit selection remain unchanged.
See [CreateEnvironmentBlock](https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createenvironmentblock).

The 2026-11-04 cleanup removes the obsolete developer downloader, artifact
manifest and MSI/WinTrust/helper chain, including their exclusive tests. Only
the reviewed older-rclone ZIP validator is needed by real retained-write
upgrade regressions; it lives in `tests/rclone_archive.py`, outside the
application package. Its pinned size/hash, bounded complete-layout validation,
cancellation and exclusive extraction remain tested. Dependencies and test
archives are obtained externally; the repository has no dependency downloader.
Shared held-file/pipe adapters remain in use.

The user's subsequent 2026-11-04 clarification removes installer compatibility
entirely. This supersedes both the former read-only journal-hint requirement and
the intermediate reader-only cleanup: remove `InstallationStore`, its models,
fixture generator and exclusive tests. PATH/Windows registration, saved-path
revalidation and native file browsing provide current discovery/selection.
Existing files remain untouched.

## Verification

Follow [Testing](../TESTING.md) for discovery, selection and mount integration tests.
