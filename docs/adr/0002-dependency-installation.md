# 0002: External dependency detection and selection

Date: 2026-10-27.

## Decision

Users install and maintain rclone and WinFsp outside btClone. Help provides
official instructions. btClone detects and validates existing installations.
The native selector offers explicit rclone selection, browsing for an existing
executable and rechecking. It provides labelled paths, versions and states,
selectable Details, keyboard/context actions and focus restoration in English
and German. Missing WinFsp blocks mounting. Mount readiness is checked
separately. Normal btClone and rclone processes stay unelevated.

Startup revalidates the saved executable directly. A candidate search runs
automatically when there is no saved choice or its executable is missing.
Search again, F5 and Ctrl+R in Installations refresh candidates regardless of
the main-window tab or saved-choice state.
Show the saved choice's assessment once beside validated alternatives and
require explicit selection before using another executable. Restore focus to
the initiating control after completion if focus remains in the selector.

Candidate searches use safe local PATH entries and Windows registration.
Read the current user/system PATH through `CreateEnvironmentBlock` with the
current user's token and inheritance disabled. Windows merges and expands the
installed environment so changes appear on the next search. Report environment
read failures. Keep discovery bounded and preserve process, user and system
environment settings.
See [CreateEnvironmentBlock](https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createenvironmentblock).

Detection leaves executables, configurations, credentials, caches, old
installation records and staging files untouched. Ignore historical journals
during discovery. Application artifacts exclude rclone and WinFsp.

## Verification

Follow [Testing](../TESTING.md) for discovery, selection and mount integration
tests. The retained-write upgrade regressions use a reviewed external rclone ZIP
validated by `tests/rclone_archive.py` against its pinned size, hash and archive
layout. See [fixture prerequisites](../TESTING.md#real-integration-and-packaging).
