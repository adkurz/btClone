# Phase 2 disposable Windows and accessibility acceptance

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Status: **Accessibility accepted by the user; disposable installation integration
explicitly deferred**, 2026-10-13, because no VM is available. Deeper accessibility
tests will follow. See [completion](PHASE1_2_COMPLETION.md) for the scope decision.
For the deferred tests, execute in disposable Windows 11 x64 environments with
snapshots, ordinary unelevated user accounts and NVDA; record JAWS when available.
For a new manual run, use the entire unsigned development directory from
`dist/btclone-rename-2026-10-15/btClone`; record that new run separately.
Never remove production WinFsp/rclone or use production configurations to prepare
these tests. Record OS/dependency versions, artifact hash, tester/date, language,
screen reader, actual outcome and unresolved defects for each scenario.

1. Test English and German at 100/150/200% scaling and high contrast. Traverse
   Dependencies with Tab/Shift+Tab and keyboard only. Verify persistent labels,
   role/name/value/state, buttons, selectable progress/error text, F5/Ctrl+R,
   instructions, browsing, menus, predictable focus and no speech interruptions
   from repeated byte updates. Test narrow-window/German expansion and error copy.
2. Start without rclone/WinFsp. Check again reports actual absence; application
   remains usable. Open both consent dialogs, review exact version/official URL/
   destination/hash and restart/UAC information. Default Not now, Escape and
   window close produce no download/installer/settings change. Open instructions
   and cancel the native file picker; verify focus restoration.
3. Install missing rclone after explicit consent. Confirm actual measured download,
   verification/extraction/probe stages and separate local Programs destination.
   The completed file reports the offered x64 version. Selection changes only
   after Use selected rclone; reopen and confirm its exact path and ownership.
   Preserve an existing external install and prove there is no download/update.
4. Cancel/offline/interrupted downloads and injected hash/ZIP failures using only
   test fixtures. Confirm no executable/MSI launch, no existing file overwrite,
   settings preserved, safe selectable error and owned staging cleanup. Retry
   through normal controls, not hidden-state edits. No TLS/trust bypass is offered.
5. Snapshot a VM without WinFsp. Accept its offer, inspect the real signed full
   Windows Installer/license UI, and approve UAC there. The manager and rclone
   remain unelevated. Installer progress has no invented percent. Successful
   exit plus actual registry/runtime/version evidence is required. Missing WinFsp
   never prevents rclone selection; mounting is unavailable in this phase.
6. Restore the missing-WinFsp snapshot. Decline UAC; confirm a safe error and no
   false success. Start again and cancel in the original MSI UI; confirm actual
   cancellation and re-detection. Verify no process is terminated by name.
7. Exercise actual installer failure/rollback and 3010 restart-required cases in
   disposable environments. Confirm visible/selectable restart state survives
   application restart, no automatic reboot, and it clears only after an observed
   Windows restart plus valid runtime re-detection. Presence is never mount readiness.
8. Close/crash the manager before/during UAC and while MSI is running. The owned
   helper may stop; MSI is not forcibly killed. Reopen, check the retained journal/
   staging and blocked repeat-install offer. Finish/cancel the original installer,
   restart Windows if required and Check again. Unknown outcomes must remain
   unknown when authority is unavailable. Never manually delete evidence as a repair.
9. Test existing manually installed/package-manager dependencies and inaccessible/
   invalid destinations. Assisted installation must preserve them and offer repair
   through their original owner, browsing, instructions or recheck. Compare settings,
   configuration bytes, global PATH and existing components before/after failures.
10. Verify bad signature/publisher/revocation/offline trust blocks launch. Use
    test-only fixture injection for altered trust data; production source policy
    must remain intact. Preserve all real failure evidence and record findings.

Record actual external MSI/UAC/license screen-reader behavior separately from the
manager's controls. Automated native tests and screenshots do not replace speech,
driver-installation, restart or clean-machine acceptance. Known security/data-loss/
critical accessibility failures block acceptance. Phases 3–10 remain out of scope.
