# Phase 3 keyboard, screen-reader and recovery acceptance

User close-out (2026-10-13): live tests and NVDA behavior were accepted.
The retained detailed results/checklists below do not turn unrecorded manual
JAWS/scaling/clean-machine checks into passed tests. New Phase 4 acceptance is
recorded [separately](PHASE4_ACCESSIBILITY.md).

Automatic native tests verify both languages, persistent labels before source
details/remote lists, selectable read-only paths, worker delivery and stable focus.
They do not establish NVDA/JAWS acceptance. Run this script on the **packaged**
build using only disposable configs and isolated test credential targets.

Focused initial-focus refinement (2026-10-13): opening and reopening configuration
management focuses the read-only current-configuration details. Native regressions
cover the empty and active selection, selectable text, and focus preservation on
details/remote-list controls during worker updates, in English and German.
`uv run --locked pytest -q tests/test_config_native.py` passed all four tests.
`uv run --locked ruff check .`, `uv run --locked ruff format --check .`,
`uv run --locked pyright`, `uv run --locked python scripts/translations.py check`,
`uv run --locked python scripts/translations.py compile`, and
`uv run --locked bandit -r src -ll` passed (374 catalog messages; no medium/high
security findings). No new UI messages or credential/storage changes were needed.
The full quality gate, fresh package, and manual keyboard/NVDA/JAWS/scaling/high
contrast checks were not rerun for this refinement; phase acceptance is unchanged.

1. Select an external rclone through Tools > Installations. Open Tools >
   Configuration by keyboard. Confirm initial focus is on the read-only current
   configuration details, including after closing and reopening the dialog.
   Verify its label, path/source, actual protection, access and approved location
   context are reviewable/copyable. Tab to the actions; background refreshes must
   preserve the user's focus.
2. Use rclone configuration: review/consent to its original path. Test plaintext
   without any unlock prompt, then encrypted with the existing-password consent.
   Verify masked role/state/value without password leakage in ordinary speech.
3. Select a different existing file. Cancel acceptance and confirm the original
   binding remains. Accept and confirm matching remote names retain distinct UUIDs.
   Verify Shift+F10/Menu and right-click expose the same configuration actions.
4. Reload an external edit using F5/Ctrl+R in the configuration dialog. Selection
   is preserved where possible; deleted names disappear rather than retargeting.
   Reopen after a changed default/HOME context or missing file: new work is paused,
   the previous path is preserved, and explicit selection/recovery is available.
5. Create external/private plaintext and encrypted configs. Test generated and
   entered passwords, matching confirmation, cancellation and validation errors.
   Import a same-mode private copy and both explicit conversions; confirm the
   source is unchanged. `RCLONE_CONFIG_DIR` imports must explain safe deferral.
6. Create a backup, export to a new file, and restore with both protection modes.
   Verify timestamp/config-ID selection, shared-writer confirmation and plaintext
   warnings. Delete only a selected manager backup through retention; no live
   config, external original or cloud content may be deleted.
7. Enable/remove encryption and rotate a password with independent writers stopped.
   Confirm status, backup consequences and retained password generations. Repeat
   with a missing/deleted credential: no downgrade or empty replacement occurs.
   Re-register active or backup passwords; test store unavailable, repair and retry.
8. Interrupt disposable transactions. Reconcile exact known bytes, then test an
   unknown partial/newer file. It must stay blocked until a deliberately chosen
   backup restore; newer/damaged bytes are retained in `.incomplete`. A missing
   active leaf may be restored from backup but cannot be recreated as empty setup.
9. Test explicit recovery-password reveal. Only that warned selectable dialog may
   speak/show its value; ordinary Activity, statuses, error details and paths must
   exclude it. Close and verify focus returns predictably.
10. Repeat in English/German with NVDA at 100/150/200% scaling and high contrast.
    Review long paths/text expansion and error copying. Check JAWS when available.
    Verify source/package password access after a fresh same-user Windows login.

Not performed by the agent: physical keyboard/NVDA/JAWS acceptance, fresh login,
other-account access, clean-machine acceptance and elevated native symlink fixtures.
Earlier Phase 1–2 user accessibility acceptance does not accept this new UI.
