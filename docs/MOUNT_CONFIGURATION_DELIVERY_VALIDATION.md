# Configuration delivery after unmount — 2026-10-17

## Finding and correction

The last clean unmount already revalidated rclone's final configuration and saved
its current revision. Its returned `ConfigView` was discarded. If rclone had
rewritten the configuration while mounted, visible remote rows still carried the
previous revision: the next Details action correctly refused them as
`remote_stale`. Without a rewrite, the revisions matched, explaining the
intermittent trigger. This code path is established; an actual Dropbox token
refresh in the reported session has not been independently observed.

The mount service now exposes one consumable public configuration view from that
reload. The serialized worker captures it with its operation result; the GUI
queue renders it before the completion/error callback. The standard renderer
updates configuration status, remote identities/revisions, revision-bound test
validity and mount names together. Existing UUID selection and focus survive.
Reload states such as locked/changed/unavailable revoke remote readiness. An
unexpected reload exception supplies an unavailable view and retains its safe
error; the mount stays correctly stopped and its cache remains preserved.

The same delivery covers ordinary stop, remount, Exit and later failure within
a compound worker action. There is no extra read, delayed retry, stale-selection
rebinding or weakening of source/protection/revision/credential checks. An old
editor still fails as stale. Forced/blocked stops and stopping one of several
active mounts do not accept configuration changes. Production configuration
files, credentials and cloud data were not used for verification.

## Verification

Verified local runtime: CPython 3.15.0 x64, wxPython 4.3.2 / wxWidgets 3.3.4 and
external rclone 1.75.2 on Windows 11. Version probing inside the sandbox failed
with a uv cache access error and an rclone system-DLL launch error; the approved
host-side probes succeeded. No dependency was installed or updated.

The focused command is:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_native.py tests/test_mount_restart_native.py tests/test_mounts.py tests/test_mount_restart.py::test_clean_stop_survives_final_configuration_read_failure tests/test_config_overview.py tests/test_remote_safety.py
```

The command passed **787 fast tests** in **29.64s** and **72 selected tests** in
**816.61s (13:36)**, with no failures or skips. Ruff lint/format, strict Pyright
(zero errors/warnings), rclone policy, validation/compilation of all **518 German
messages** and Bandit passed. Bandit reported zero medium/high findings and
12 low findings. The native matrix uses real external
rclone and WinFsp mounts with disposable local backends, all three source modes,
both protection modes and English/German. It forces a real mode-preserving rclone
rewrite while mounted, checks the new revision and preserved selection/focus
after unmount, opens the actual redacted Details workflow, rejects the captured
old editor and verifies another rewrite through remount and Exit. Plaintext
fixtures reject keyring access. Fifteen focused negative/ordering cases cover
nonready views, unexpected reload failure, failure after stop, queue consumption
and no reload for blocked/forced/nonfinal stops.

After the final test-only refinement of the nonfinal clean-stop case,
`uv run --locked python scripts/check.py --quick` passed again: **787 fast tests
in 29.07s**, with all static/policy/catalog/Bandit stages green. Production sources
were unchanged after the 72-case integration/native run. `git diff --check` passed.

Native labels, dialogs and English/German messages are unchanged. Existing
redaction and focus restoration remain in use; no new catalog strings are needed.

The unchanged full coverage/dependency-audit gate, a fresh package, live Dropbox
OAuth refresh, physical keyboard, NVDA/JAWS, scaling/high contrast and clean-machine
acceptance are not established by this focused change. Existing phase acceptance
is unchanged: Phase 6 remains **Implementation complete — acceptance pending**.
