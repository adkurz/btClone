# VFS preset editor correction — 2026-10-17

## Cause and behavior

The mount editor unconditionally selected Custom for every existing profile.
The saved numeric/Boolean settings were present, but their matching preset was
never recognized. A native regression reproduced the original failure: a saved
Conservative profile opened with selection 3 instead of 0.

`MountForm.apply_vfs` now derives the selection from equality of the complete
validated `VfsSettings`. It fills cache mode, read-only and all nine numeric
controls without emitting user-edit text events. Preset changes use this same
path. An absent selection is ignored rather than indexing the last preset.
Individual edits continue to mark Custom. Selecting Custom preserves the current
values; reopening recognizes any exact preset match, regardless of how the
values were entered. Nonmatching custom combinations remain Custom.

Persisted values remain the sole authority. Existing SQLite schema-v1 profiles
work in place without migrations, duplicate preset metadata or altered defaults.
The normal validated Save, worker, profile identity, active/uncertain mount guards
and rclone argument serialization remain in use. Source configurations,
credentials, retained caches and running mount settings are unaffected. Changes
take effect on the next launch.

## Verification

Runtime verified locally: CPython 3.15.0 x64 and wxPython 4.3.2 / wxWidgets 3.3.4.

The new `tests/test_mount_presets_native.py` uses real wxPython controls and
modal Save, with disposable native SQLite state accessed on one worker. It
covers English/German, every directed preset transition, custom-to-preset
replacement, every individual VFS control, focus preservation, reconstructed
stores/reopened forms, custom-value persistence, invalid-save rejection,
cancellation and absent selections. Stored values also retain their exact
validated rclone arguments. These are native automated checks, not physical
keyboard or screen-reader acceptance.

Executed before the correction:

```powershell
uv run --locked pytest -q --no-cov tests/test_mount_presets_native.py -x
```

Observed the expected original preset-selection failure. The first corrected
selection passed 30 native cases; two custom-save/invalid-cancel cases were then
added to the final selection below.

Broad focused gate:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_presets_native.py tests/test_mount_native.py tests/test_mount_boundaries.py tests/test_mounts.py
git diff --check
```

Results: Ruff lint/format, strict Pyright, rclone policy and all 518 German
messages validated/compiled; **787 fast tests passed in 29.32s**. The selected
run finished with **125 passed, one failed in 644.71s**. All 32 new preset cases,
all profile boundary cases and all real mount backend cases passed. The existing
`test_native_mount_profile_worker_and_exit[explicit_path-encrypted-de]` failed
at line 193: after clean stop and validated configuration delivery,
`wx.Window.FindFocus()` was `None` rather than the mount table. The preset
assertions earlier in that case passed. The broad gate stopped at this failure,
before Bandit; it is not recorded as green. The exact cause of the focus loss
was not established and no focus assertion, deadline or production mount code
was changed to conceal it.

The selection includes real rclone/WinFsp workflows across all configuration
sources, both protection modes, native English/German delivery,
fixed/network/folder targets, WebDAV/Crypt, actual cache-mode/read-only
enforcement and mount safety failures. Production configuration/cloud data
are not used. No new messages are introduced; existing translated native
labels and input order are retained.

Unchanged targeted repeat, including the new presets before the failed case:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_presets_native.py 'tests/test_mount_native.py::test_native_mount_profile_worker_and_exit[explicit_path-encrypted-de]'
```

Results: **787 fast tests passed in 28.80s; all 33 selected native tests passed
in 45.51s**. Ruff lint/format, strict Pyright (zero errors/warnings), policy,
all 518 German messages validated/compiled, and Bandit (zero medium/high
findings) passed. `git diff --check` passed. No application/test code changed
between the broad failure and this repeat. The single focus loss was not
reproduced; this passing focused repeat does not retroactively make the broader
failed run green.

## Acceptance boundary

The full coverage/dependency-audit gate, fresh standalone build, live cloud
accounts, physical keyboard, NVDA/JAWS, scaling/high contrast and clean-machine
checks were not rerun for this focused editor correction. Phase 6 remains
**Implementation complete — acceptance pending**; no later phase is implemented.
