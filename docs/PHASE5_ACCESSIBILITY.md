# Phase 5 manual keyboard and screen-reader acceptance

Status: Pending. Preceding Phase 4 NVDA acceptance was confirmed by the user on
2026-10-14; it does not establish acceptance of these new workflows.

Use isolated disposable configuration/backend fixtures and an explicitly
authorized test OAuth account. Repeat in English and German with the new
Onedir package. Record Windows, NVDA/JAWS, rclone, scaling and contrast settings.
Automated native tests use real controls/services but inject user/browser peers;
they do not establish physical-keyboard speech or provider-page acceptance.

1. Add a Crypt remote using only the keyboard. Move through Name, Remote settings,
   Review and save. Verify that the underlying remote dropdown receives initial
   settings-page focus and has a persistent accessible name/role/value. Review
   the directory, filename/directory options and masked password/salt. Back keeps
   input and Cancel saves nothing. Advanced settings remain optional.
2. Save with the dedicated-empty-directory/key-loss warning. Confirm the separate
   configuration/content protection terminology. Edit without changing passwords:
   existing values stay blank and are retained. Deliberate key/path changes warn.
   Duplicate warns that it shares the existing target and keys.
3. Through the menu and both Shift+F10/Menu/right-click, review Dependent remotes.
   Rename an underlying remote with nested crypt/alias/chunker references. Read
   the affected names, cancel once, then confirm. Verify stable selection and
   reference propagation. Attempt deleting a referenced definition; read and
   select the error and recovery guidance. Unknown/cyclic graphs remain blocked.
4. For an OAuth test account, keep advanced settings collapsed; optional client
   IDs, client secrets and tokens must not require entry. Check the labelled
   automatic browser-sign-in preference and its explanation. Next from settings
   must start preparation and supported browser authorization without a Save or
   review action first. Repeat with advanced settings expanded. Clear the
   preference once: verify that the explicit Sign in with browser/manual-token
   choice appears only when rclone requests local browser authorization. Provider
   questions stay in the same setup dialog.
   Read the native status without password/token/code announcements. The browser
   opens its provider page; record any provider-specific accessibility limitation
   separately. Use Open authorization in browser to reopen the same active flow.
   Complete sign-in, return to the app and verify Review and Save: the bound file
   must still be unchanged. Cancel once after completed sign-in; verify no saved
   remote. Repeat and use Back: user input stays, the draft is discarded and Next
   starts fresh preparation. Save explicitly; no additional configuration-path
   confirmation appears. Verify the selected configuration's saved state and list
   focus. External edits before Save must still block publication.
   When the provider requests more details after authorization, verify native
   labels, keyboard choices, masked private input and predictable focus in the
   same dialog. Use the explicit manual-token alternative once and cancel it;
   private generated commands/defaults must not be displayed. Required non-OAuth
   credentials must remain available, including when named token or client_id.
5. Repeat with Cancel/Escape/window close, denied consent and an expired setup.
   Cancellation is announced as requested until the owned worker finishes;
   original definitions and protection remain preserved before saving starts.
   Once saving starts, Cancel/reopen are disabled and the dialog awaits the verified
   save outcome without repeated status announcements. Reauthorize an existing
   account and check its identity. Private token/code input must have a persistent
   label and password state; generated credential-bearing commands are not shown.
6. Repeat on plaintext and encrypted configurations used directly in place, plus
   an optional private configuration. Test missing unlock credentials and an
   independently changed original; check that selectable recovery text appears,
   the new state is preserved and there is no automatic downgrade or rollback.
   Check German text expansion, 100/150/200% scaling and high contrast. Record JAWS
   when available. Preserve the prior agreed deferred Windows-machine gates.

Actual source/native/integration/package results are separate in
[Phase 5 validation](PHASE5_VALIDATION.md).
