# Phase 1 manual accessibility acceptance

Status: **Accepted by the user**, 2026-10-13. The user confirmed that
accessibility acceptance is fulfilled and deeper tests will follow.
Automated native controls/focus/error tests also pass. No independent agent
speech verification or unspecified screen-reader/scenario result is inferred.
The following procedure is retained for deeper regression testing.

Record Windows version, Python/wx version, package identity, screen-reader
version, language, scale and high-contrast mode for each run. Use isolated state.

1. Launch the standalone executable by keyboard in English, then German. Hear
   main-window title, active tab and persistent labels/roles/states/values.
2. With rclone absent, hear the unavailable state and operate Browse, Check again,
   instructions, Activity and Preferences. Decline/cancel the picker; focus must
   return predictably. There must be no future remote/mount/transfer/tray screens.
3. Select a real x64 executable via the native picker. Review/copy its path,
   version and verification details. Restart and confirm the selection survives
   without a selection dialog or background focus change. Tools > Installations
   must still open it. Missing WinFsp alone must not summon the rclone selector.
4. Choose an invalid executable. Hear the translated error summary; select/copy
   details, close the dialog and verify focus restoration. Handle a saved path
   that disappears: startup must open the selector without silently switching
   programs. Dismiss it, recheck and verify it stays dismissed.
5. Navigate candidates with arrows/Home/End. Hear path/version/state/selection.
   Enter reviews details. Right-click, Shift+F10 and Menu must offer equivalent
   actions for the clicked/focused row; empty space must not target another row.
6. Use F5/Ctrl+R, Ctrl+L, Ctrl+,, F1 and Alt+F4 and native Alt-letter menus. While
   checking in the background, type/navigate in Preferences; focus must not move.
   Close during a check; cancellation must finish without orphaned owned processes.
7. Save System/English/Deutsch, hear the restart notice and restart voluntarily.
   Verify native dialogs as well as application text. Missing/corrupt catalog
   recovery must remain usable in English and leave a reviewable diagnostic.
8. Verify WinFsp's path/version and the explicit warning that presence does not
   prove mounting. Do not count this as a mount acceptance test.
9. Start a second instance and confirm restoration/activation of the first window.
10. Repeat important navigation and dialogs at 100%, 150%, 200% and high contrast.
    Check German expansion, wrapping, visible focus, and selectable error text.
11. Run a smaller JAWS pass when available. Record exact speech/focus failures as
    release blockers with reproduction steps, not cosmetic limitations.

Detailed regression log: deferred. User acceptance and current automated/package
evidence are recorded in [PHASE1_2_COMPLETION.md](PHASE1_2_COMPLETION.md).
