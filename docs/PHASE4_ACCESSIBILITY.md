# Phase 4 native and manual acceptance

Date: 2026-10-13. The user accepted the previous live tests and NVDA behavior.
This closes Phase 3 and the prior installation layout under that stated scope;
the new Phase 4 view/forms require their own manual acceptance.

Real wx tests exercise both languages and protection modes: provider-driven
forms, create/edit, real worker connection tests, duplicate/rename/delete,
redacted details, native adjacent labels/password styles, typed row selection,
menu/context parity and focus. Injected user choices replace no production
services or adapters. They do not establish screen-reader/physical-keyboard
acceptance.

## Manual procedure

Use disposable configurations, protocol fixtures/test accounts and the fresh
Phase 4 Onedir build, never production cloud data.

1. Select ready default, explicit and private configurations. Review source/path
   and configuration protection separately from remote content encryption.
   Check plaintext with unavailable unlock storage and encrypted restart.
2. Use Ctrl+N/Remote > Add connection for local, WebDAV, SFTP and FTP.
   In German, confirm the "Verbindungen" tab, "Verbindung" menu and
   "Verbindungstyp wählen" dialog with its connection-type instruction.
   Check "Verbindung" wording in context actions, configuration lists, Details,
   help and validation errors. Confirm the picker label/name and focus after Cancel.
   Traverse Name, Connection settings and Review and save using Back/Next, Tab/Shift+Tab
   and Enter. Toggle "Schow advanced settings" / "Erweiterte Einstellungen anzeigen"
   with Space. Confirm checkbox role, name and checked/unchecked state, retained
   focus, hidden fields skipped by Tab, and preserved input after showing them again.
   Check persistent field
   labels, role/state/value, German expansion and explicitly English field Details.
   Vendor and other suggested-value fields must expose a native dropdown without
   an edit field. Use arrows and Alt+Down to select values and Use default.
   Where upstream permits custom values, enter one through Details / Custom value
   (German: Eigener Wert), cancel and confirm it, and check selection/focus retention.
3. Exercise direct edits, reverting to the initial value, field Details removal
   and its reversal, and Ctrl+E. Existing passwords appear masked directly in
   native protected fields, with no separate saved-password display. Verify
   partial edits, unchanged/reverted preservation and clearing with required-field
   validation. Tokens/private keys and unsupported passwords remain blank;
   ordinary speech, Activity and errors never repeat them. Confirm preservation
   through real backend behavior, not spoken raw dumps.
   On the Name step when editing, Tab and Shift+Tab must reach the name field
   rather than announcing only a panel. Confirm NVDA announces the persistent
   remote-name label, edit role, existing value and read-only state. Select/copy
   the name; typing must not change it. Next/Back must restore name focus.
   Repeat in English/German and the fresh package; Add retains an editable name.
   Include upstream-sensitive host/user identifiers and ordinary endpoint URLs:
   their exact stored values must populate labelled native edit controls, with
   readable value and no password state. Credential/signed URLs remain blank;
   leaving them blank preserves their hidden values and a safe replacement works.
   Review shows changed/removed field names without values or passwords. Back
   retains input, Cancel never submits, and invalid advanced fields select the
   checkbox and reveal the section with selectable, value-free errors. Field Details cancellation must
   preserve any existing removal decision and restore focus predictably.
   For read-only files, verify disabled mutations and available Details/test/reload.
4. Complete and separately cancel step-by-step setup. Cancellation preserves live
   bytes. Review selectable validation errors and safe retry messages. Crypt/
   browser setup reports the boundary honestly. A crash requires reconciliation.
5. Test empty remotes, bad credentials, invalid TLS/unknown SSH host trust,
   missing paths and unavailable servers. Each completed user-requested test must
   immediately open a selectable result dialog naming the connection, its outcome
   and safe explanation. In German, check "Ergebnis des Verbindungstests" and
   "Erfolgreich", "Fehlgeschlagen" with the failure category or "Nicht unterstützt".
   Dismiss with the keyboard and confirm focus returns to the connection list.
   The Validation column must show the actual outcome, never merely that a result
   is available. Reloading must not repeat the dialog. Review timestamp/revision in
   Details; changed configuration/remote identities or revisions must appear untested.
6. Duplicate/rename/delete independent definitions, reviewing quiet-writer consent
   and backups. Cloud files remain unchanged. Wrappers/unknown dependencies block
   unsafe actions. An external edit while a form waits must reject stale writes.
7. Confirm the Connections tab has Add connection and Details buttons only.
   Compare the connection menu in the menu bar, right-click, Shift+F10 and Menu,
   including Reload with no selected connection and with a read-only configuration.
   During worker operations the same commands must be disabled in both menus.
   Empty-space actions never use
   old selections. Enter opens Details; Delete requires consent. F5/Ctrl+R reload
   the current view; native text editing retains its keys. Ctrl+L/Ctrl+, still work.
   F1 and Help provide the Remotes shortcuts and connection/backup guidance.
8. Check both languages at 100/150/200%, high contrast, keyboard scrolling,
   selection, close/reopen and predictable focus. Record NVDA and, when available,
   JAWS versions/results. Repeat relevant workflows in the packaged build.

## Pending evidence

Phase 4 physical-keyboard NVDA/JAWS, scaling/high contrast, fresh Windows session
and clean-machine acceptance are not reported as run. Earlier disposable driver/
installer gates stay deferred under the existing user decision. No mounts,
OAuth account authorization or crypt cloud-content acceptance is claimed.
