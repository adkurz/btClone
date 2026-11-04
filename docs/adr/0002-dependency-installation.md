# 0002: External dependency detection and selection

Status: Accepted scope revision. Date: 2026-10-27. Phases: 1, 2, 10.
Supersedes the 2026-10-13 assisted-installation decision at this path.

## Decision

At the user's request, btClone only detects external rclone and WinFsp. Keep
safe PATH/registry/legacy-record discovery, validation, explicit selection of a
detected rclone installation, browsing for an existing executable, and rechecking.
The native selector retains labelled paths/versions/states, selectable Details,
keyboard/context actions and focus restoration in English and German.

Remove installation/download consent and progress, installer workers and launch
helpers, MSI/UAC execution, rclone update/rollback and WinFsp maintenance actions.
Missing dependencies require external setup followed by Check again. Help retains
official instructions. Missing WinFsp blocks mounting only; a detected runtime is
not proof of mount readiness. All normal app/rclone operations stay unelevated.

Preserve selected executables, configurations, credentials, caches, legacy
journals and staging. Open an existing installation journal read-only for rclone
path hints; create no journal on a fresh start, resume no old operation and perform
no installer reconciliation/cleanup. Every hinted executable still passes normal
validation and must be explicitly selected. No global PATH changes or bundling.

The 2026-11-01 correction separates saved-choice revalidation from explicit
discovery. Startup continues to check only the saved choice. Check again / F5 /
Ctrl+R while Installations is visible searches PATH and the existing discovery
sources anew, even if the saved executable is missing, invalid or still ready.
Include its current assessment once beside newly validated alternatives; never
select a replacement automatically. The selector owns rechecks regardless of the
underlying main-window tab and restores its initiating control's keyboard focus
after completion while focus remains in that dialog. EN/DE guidance describes
the explicit Use selected rclone step. Search still uses the process's inherited
PATH and never modifies system or user environment settings.

The 2026-11-04 cleanup removes the obsolete developer downloader, artifact
manifest and MSI/WinTrust/helper chain, including their exclusive tests. Only
the reviewed older-rclone ZIP validator is needed by real retained-write
upgrade regressions; it lives in `tests/rclone_archive.py`, outside the
application package. Its pinned size/hash, bounded complete-layout validation,
cancellation and exclusive extraction remain tested. Dependencies and test
archives are obtained externally; the repository has no dependency downloader.
Legacy installation metadata/read-only discovery and shared held-file/pipe
adapters remain unchanged.

The focused journal cleanup on 2026-11-04 makes `InstallationStore` an
unconditionally read-only discovery adapter. SQLite uses `mode=ro` and
`query_only`; the adapter cannot create a journal, write records or interpret,
resume, complete or prune old installer runs. Remove the writable mode and
production run/stage models. Disposable historical databases are constructed
directly by `tests/legacy_installation_helpers.py`. Keep existing schema/identity,
size, record-count, field and unsafe-leaf checks; existing journals, staging,
executables and preferences are preserved. See the
[focused verification](../archive/2026-11-04-readonly-installation-journal.md).

Historical installer evidence in PHASE2_VALIDATION.md and PHASE1_2_COMPLETION.md
keeps its date and original scope. Installer/UAC/reboot acceptance is no longer
required by this product; current discovery/selection, packaged keyboard/NVDA,
clean-machine and actual mount checks remain required.

## Verification

See [current testing](../archive/TESTING_THROUGH_2026-11-04.md#dependency-detection-only) and
[phase status](../PHASE_STATUS.md). No historical installer or package pass
certifies the revised application.
