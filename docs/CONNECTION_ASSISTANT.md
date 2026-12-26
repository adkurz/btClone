# Connection assistant

For a new remote, enter a unique name, then select a provider. Filter the native
provider list by rclone abbreviation or displayed name. Editing opens Remote
settings with the existing name and provider visible. **Next** validates the
fields and starts rclone setup directly in the selected configuration. When
rclone finishes, btClone reads the file and updates the remote list. English
application text uses Remote/Remotes. German uses Verbindung/Verbindungen.

Inputs have persistent native labels. Enter your own values, including server
URLs such as Seafile's, directly in the settings fields. When rclone supplies
suggestions, select one from the adjacent dropdown to fill the field. Exclusive
choices use dropdowns. Each Yes/No field is a labelled checkbox that shows the
saved setting or the rclone default. Unchanged values are omitted from writes.
Reverting to the initial value preserves the original.
Saved server addresses, usernames and ordinary endpoint URLs populate their
native fields; `Sensitive` is a diagnostic-redaction flag, not password input.
Blank saved secrets and credential-bearing/ambiguous URI values are retained.
Clearing an optional visible nonsecret stored value removes it; choosing Use default removes a stored
choice or omits a new field. Required values/defaults still undergo validation.
Compact field Details expose selectable English upstream help and explicit
saved-value removal/reversal. Pending removal is shown beside the field.

Advanced settings start hidden behind a native Windows checkbox, labelled
"Schow advanced settings" in English (the user-requested spelling) and
"Erweiterte Einstellungen anzeigen" in German. Toggling preserves values and
keeps focus on the checkbox. Invalid advanced input selects the checkbox,
reveals the fields and names the failing field in a selectable, value-free error.
Additional provider questions are an advanced creation option. Before choosing
**Next**, you can discard the form without writing any changes. During setup,
rclone can save fields before asking a question. Cancelling a running setup
stops the continuation and reloads the selected file. Definitions and changes
rclone already wrote remain visible in Remotes.

## Saved password masks

Editing populates the existing password directly in its native protected field,
masked with asterisks. There is no separate saved-password display or extra
keyboard stop. Unchanged/reverted values submit nothing; partial edits and new
values submit the actual password. Clearing a loaded optional password removes
it; required passwords still need valid input. Native Windows UTF-16 masking
and editing semantics apply. Existing empty/absent and unsupported passwords
receive English/German guidance. An unsupported value stays blank and preserved
unless explicitly replaced or removed through Details. Only rclone's
`IsPassword` metadata selects prefilled password controls; tokens/private keys
and other concealed values remain hidden.

## OAuth and Crypt

Crypt setup uses an underlying remote or local path. Select the underlying
remote and choose **Choose underlying folder...** to
[browse its directories](manual-en.md#choose-a-directory-on-a-remote).
With **Local path**, the same button opens the Windows folder picker.
The settings explain the
risks of using a directory with existing data and changing keys or filename
settings. Inspect references with the dependent remotes action. Rclone handles
rename and deletion and retains references in other definitions as entered.
The assistant presents OAuth questions and browser sign-in when the provider
requires them. Optional client IDs, secrets and tokens belong to advanced settings.

The settings page focuses the first visible editable control on entry.
Crypt settings focus the underlying-remote choice. Settings pages without
visible backend fields focus the advanced-settings checkbox. Cancelling field
Details preserves pending removals and restores the initiating control.

The creation form is bound to the selected configuration ID. Before creating
the remote, btClone checks the requested name again in the live file. A setup
failure keeps the assistant open with a selectable error and reloads the live
file so you can inspect changes already saved by rclone.

For architecture boundaries see [dynamic remotes](adr/0004-dynamic-remotes.md)
and [Crypt/OAuth](adr/0005-crypt-oauth-and-dependencies.md).
