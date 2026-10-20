# Actionable mount diagnostics — 2026-10-20

The subsequent [automatic configuration refresh](MOUNT_CONFIG_REFRESH_VALIDATION.md)
supersedes the generic unmount requirement for safely reconciled live changes.
The diagnosis and checks below remain evidence for the earlier UI correction.

## Read-only diagnosis

The user's local activity history records a successful mount operation at
15:54:53 CEST followed immediately by `mount_attention / config_conflict`.
The selected configuration was modified at 15:54:52 CEST. Dropbox's current
token expiry metadata is 19:54:52 CEST, consistent with a token refreshed
four hours earlier at exactly that modification time. Together these observations
strongly indicate rclone's ordinary OAuth token refresh triggered the live
configuration-change guard. The historical launch's exact file bytes are not
available, so the diagnostic cannot attribute every changed byte to that writer.
It is not evidence of a cloud-content conflict or a failed Dropbox password.

When inspected, no retained launches remained and the current configuration's
digest matched the active binding. The previous safe issue remained in recovery
history. These findings describe the diagnostic snapshot, not a later live state.
Production configuration, credential, process and cache state was not changed.
Only safe metadata and changed option names were inspected; no token/password
values were printed, logged or included here. No production cloud call was made.

## Implemented workflow

The supervisor deliberately compares a live mount against its immutable launch
observation. Reloading a configuration does not apply its settings to that process.
The problem was therefore made harder by the old generic instruction to reload
and retry, without explaining the need for safe unmount before a fresh launch.

Mount > Resolve problem is available in the main and mouse/keyboard context
menus. A persistent selected-profile hint makes background faults discoverable.
The resizable native dialog and Details lead with concrete, localized actions,
then retain selectable observations, write-back measurements and safe codes.
The dialog routes to existing status, safe-unmount, reviewed-retry, profile-edit,
configuration, remote and installation workflows. Navigation is deferred until
the modal and context menu have finished restoring focus; menu state, selection
and closing/busy state are rechecked at dispatch. I/O remains on the existing
serialized worker.

Instructions distinguish a changed live config from an inactive source mismatch,
locked/missing/invalid configs, transaction recovery, missing dependencies,
failed/pending uploads, low space, retained writes, occupied targets, unhealthy
RC/readiness, state storage and unsupported remote settings. Windows permission,
disk-space and unelevated-session steps are explained where external action is
needed. Upload failures are not guessed to be authentication failures. If
reauthorization is needed but safe unmount is blocked, the guidance explicitly
identifies the separately confirmed force-stop/cache-retention/resume sequence.

No new automatic retry authority, destructive repair, token acceptance rule,
cache deletion, credential fallback or changed source identity is introduced.
The new modules keep guidance and modal routing outside the existing controller's
documented size exception. Phase 8 is outside this correction.

## Verification

Catalog extraction, update, validation and compilation were run with
`uv run --locked python scripts/translations.py <command>`. The German catalog
contains 558 validated messages, with no missing/fuzzy entries.

The broader quick gate passed **1,097 fast cases and 141 selected cases**
(overlapping counts), with the selected layer taking 484.91 seconds. It covered
the real native mount rewrite/conflict/safe-stop/remount matrix in all three
source modes, both protection modes and English/German, plus Phase 7 consent and
native cache/status cases:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_actions_native.py tests/test_mount_menu_native.py tests/test_mount_native.py tests/test_phase7_native.py tests/test_mount_recovery_details.py tests/test_mount_status.py
```

After the final deferred-focus correction and German terminology review, the
final-source quick gate passed **1,097 fast cases and 141 selected cases**
(overlapping counts), with the selected layer taking 75.64 seconds. This includes
both main/context problem-dialog paths, every offered action, changed-selection
rejection, native menu states, localized Details/status and two repeated real
mount workflows (explicit plaintext English and default encrypted German):

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_actions_native.py tests/test_mount_menu_native.py 'tests/test_mount_native.py::test_native_mount_profile_worker_and_exit[explicit_path-plaintext-en]' 'tests/test_mount_native.py::test_native_mount_profile_worker_and_exit[rclone_default-encrypted-de]' tests/test_mount_recovery_details.py tests/test_mount_status.py
```

Both gates passed Ruff lint/format, Pyright (zero errors/warnings), rclone policy,
558-message catalog validation/compilation and Bandit (zero medium/high findings).
`git diff --check` passed. The first sandbox gate was blocked by uv cache access;
the successful gates ran through the approved host-side boundary. Logs:
`target/mount-actions-check-host-final-2026-10-20.log` and
`target/mount-actions-check-final-focus-2026-10-20.log`.

The full gate (including coverage/dependency audit), package rebuild, physical
keyboard/NVDA/JAWS, scaling/high-contrast and real Dropbox acceptance were not
rerun for this bounded UI correction.
Automated native tests do not establish those manual checks. Phase 7 retains its
existing acceptance limits; no new phase acceptance is claimed.
