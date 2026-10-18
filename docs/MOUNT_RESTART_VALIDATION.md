# Mount-profile restart correction — 2026-10-16

The current [rclone recovery/update policy](MOUNT_RCLONE_UPDATE_VALIDATION.md)
preserves schema-v1/v2 profiles and runs and permits their ordinary confirmed
resume without historical definition/token/executable fingerprints. Actual
rclone-reported cache paths and write-back evidence govern clean completion.
The results below are dated evidence; current update tests are linked above.

## Finding and behavior

Read-only inspection of the reported installation found one saved mount profile
with matching active configuration and remote UUIDs, one uncertain launch record,
no pending configuration transaction, and different current/stored config hashes.
The user confirmed an interrupted exit (crash, Task Manager or Windows restart).
The profile was intact; the previous implementation had no supported path to
resume its retained cache. Mount names also remained stale when profiles rendered
before the separate configuration result. Mount confirmation calls additionally
passed four arguments to a three-argument helper, which test callbacks accepting
arbitrary arguments had concealed.

Mount now performs a fresh configuration read and explicitly asks before resuming
an interrupted profile. It keeps the same UUIDs, saved settings, recorded target
and exact cache. An automatic drive must reuse its recorded letter. Existing
target/cache reservations and a negative native cache-handle observation are
required. Missing cache data, conflicting targets/reservations, unknown handles,
wrong configurations/remotes and failed launches preserve the original intent.
An ordinary start still refuses interrupted intent. A clean stop alone clears it.

Rclone owns VFS cache readback and pending-upload resumption. Its
[mount documentation](https://rclone.org/commands/rclone_mount/#vfs-file-caching)
states that retained uploads resume with the same settings and forbids overlapping
instances sharing a cache. The confirmation warns about incomplete interrupted
writes and overwriting newer cloud content. This change does not merge conflicts
or claim successful upload merely from process exit. Existing schema-v1 journals
remain usable in place; users must review the current remote/location because
those records contain target/cache only, without historical backend settings.

After the last clean stop, normal configuration validation records rclone's final
file view so token updates do not produce a false changed-hash startup. Source,
protection, credentials, executable and fresh-file validation retain their existing
rules. Mount labels refresh on configuration delivery without I/O or focus changes.
Confirmation calls use the actual helper signature; recovery modals are deferred
out of the worker-result timer.

## Executed verification

The new crash regression launches a separate real manager process against a
disposable local backend, writes through an actual WinFsp mount, observes a pending
VFS upload and calls `os._exit(0)` without stop/finalization. A newly constructed
repository/configuration/mount service verifies the persisted profile/UUIDs and
blocked ordinary start. Real rclone configuration rewrites cover changed hashes
in both protection modes. Explicit resume must reuse the recorded cache and
deliver the pending file with exact content, then stop normally. A further real
rclone rewrite before clean stop must permit the next validated startup.

Initial runs passed 14 restart/negative cases (208.72s), including the six
source/protection folder scenarios, and four native English/German cases (61.85s).
The expanded negative selection passed 16 cases (5.92s), including held native
cache reservations, occupied automatic-drive targets, changed UUIDs and corrupt
records. The 17-case negative/lifecycle selection passed in 6.14s after adding
the deferred-close guard and keeping failed resumes actionable. The final combined
run below includes all 25 restart/negative cases at that point, including eight
real interrupted manager scenarios and the four English/German native resume cases.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_restart.py tests/test_mount_restart_native.py tests/test_mounts.py tests/test_mount_native.py tests/test_mount_launch_failures.py tests/test_mount_boundaries.py tests/test_mount_status.py tests/test_config_overview.py
```

Passed: **771 fast tests in 26.69s and 172 selected cases in 911.29s (15:11)**,
including actual source/protection and fixed/network/folder mounts, pending writes,
WebDAV/Crypt, all VFS/read-only modes, native workflow/focus and configuration
overview boundaries. Counts overlap. Ruff lint/format, strict Pyright, compatibility
policy, 518-message catalog validation/compilation and Bandit passed (zero
medium/high findings). Log: `target/mount-restart-final-check.log`.

Final review then moved publication of the verified stopped observation before
the last configuration read. A failing metadata/configuration read is still
reported, but cannot leave a stale running observation for subsequent inspection
or clear retained cache data. The added fault test checks stop/inspection state,
removed clean-stop intent and preserved cache while the read raises.

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_native.py tests/test_mount_restart_native.py tests/test_mount_restart.py::test_clean_stop_survives_final_configuration_read_failure
```

Passed on the final sources: **772 fast tests in 26.78s and all nine selected
cases in 119.19s**, including both native workflows in English/German and both
protection modes. Ruff/Pyright/policy/catalog checks and Bandit passed again with
zero medium/high findings. Log: `target/mount-restart-stop-final-check.log`.
`git diff --check` passed. The broad 172-case run predates only this final
observation-publication ordering correction and its additional regression.

Native tests automate MessageDialog responses through the real confirmation
helper rather than replacing it with a permissive callable. They verify decline
and acceptance, preserved records after decline, refreshed names after the
configuration result, selection/focus, actual resumed mount readiness, and loading
order. The existing native mount test now uses a signature-checked confirmation
mock for regular stop/Exit paths. These are automated native checks, not manual
screen-reader acceptance.

One early test attempted to automate Windows' native MessageDialog via EndModal
inside the worker-result timer. It emitted COM exception `0x8001010d` and did not
finish its modal loop; that owned test session was interrupted. Recovery review
now uses the established `wx.CallAfter` modal pattern. Final automated tests
control dialog responses without depending on EndModal for Windows TaskDialog.
An earlier focused native run also observed transient missing focus; subsequent
final runs must retain the original focus assertions and are reported separately.

The first broad quick/selection run passed its 770 fast cases but was interrupted
after a long quiet selected-test interval; it has no complete selected-test or
final security result and is not reported as passed. The final repeat enables
unbuffered output, additional pytest verbosity and a 60-second faulthandler
diagnostic. Those options do not alter assertions, operation deadlines or retries.

## Fresh standalone package

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/mount-restart-2026-10-16
uv run --locked python scripts/package.py --check-only dist/mount-restart-2026-10-16/btClone
```

Both commands passed before the last observation-publication ordering correction.
The final rebuild and independent check are recorded below. The complete 1,982-file
Onedir at `dist/mount-restart-2026-10-16/btClone` excludes external rclone/WinFsp and
contains the compiled German catalog. Evidence at
`dist/mount-restart-2026-10-16/package-evidence.json` records two English/German
discovery starts, three catalog-recovery starts and the separate configuration
smoke evidence. These package smokes are not packaged-mount or screen-reader
acceptance. PyInstaller's optional hidden-import warnings did not prevent build,
smoke or the independent structural check.

Final rebuild on the exact sources checked by the last quick gate:

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/mount-restart-checked-2026-10-16
uv run --locked python scripts/package.py --check-only dist/mount-restart-checked-2026-10-16/btClone
```

Build and all documented smokes passed again. The final deliverable is the complete
Onedir at `dist/mount-restart-checked-2026-10-16/btClone`; its evidence is
`dist/mount-restart-checked-2026-10-16/package-evidence.json`. Keep its `_internal`
alongside the executable. The independent structural check passed with 1,982 files.

## Scope and acceptance limits

Production configuration/profile databases and caches were inspected read-only;
no production mount or pending cloud write was resumed by the tests. All actual
mount/write/crash scenarios use disposable files and isolated credential namespaces.
Plaintext cases reject keyring access; encrypted cases use the existing verified
Windows adapter and password helper. English/German messages use native controls;
there is no new password display or diagnostic output of configuration contents.

This is the user's focused interrupted-restart fix, not completion of Phase 7.
Automatic restart, retry/backoff, ownership adoption, authentication recovery,
login startup and full system-reboot acceptance remain outside this change.
Physical keyboard, NVDA/JAWS, scaling/high contrast, clean-machine and production
provider acceptance have not been rerun. A subprocess manager crash is not an
executed Windows reboot. Quick checks do not establish full coverage or dependency
audit evidence. Phase 6 remains **Implementation complete — acceptance pending**.
