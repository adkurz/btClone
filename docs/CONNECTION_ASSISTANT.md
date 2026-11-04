# Connection assistant

The native assistant has three steps: Name, Remote settings, Review and save.
Back retains input, Next validates, and only the final Save submits to the existing
serialized service. Provider selection and continuation use simpler application
guidance. English application text uses Remote/Remotes consistently; German uses
Verbindung/Verbindungen. This includes create/edit commands, the primary button,
provider selection, review, help and test results.

Inputs have persistent native labels. Text fields stay editable; suggested values
use native non-editable dropdowns. Unchanged values are
omitted from writes; reverting to the initial value preserves the original.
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
The review lists changed
and removed field names, never option values or credentials. Additional provider
questions are an advanced creation option. Cancelling the form submits nothing;
cancelling a continuation still invokes the existing candidate-abort service.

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

## OAuth, Crypt and acceptance

Crypt setup uses an explicit underlying remote and dedicated-directory/key-loss
warning. Dependency review covers exact crypt/alias/chunker references; unknown
or cyclic relationships block unsafe changes. OAuth questions/browser sign-in
remain inside the assistant before final review. Optional client IDs/secrets and
tokens belong to advanced settings. Provider metadata determines support.

On edit, the read-only name remains selectable and receives focus on entry and
Back/Next. Crypt settings initially focus the underlying-remote choice;
checkbox-only settings pages focus the advanced-settings checkbox. Cancelling
field Details preserves pending removals and restores the initiating control.

Save authorizes writing to the selected binding without another path prompt.
Configuration UUID/revision checks, same-mode backup, private draft validation,
external-change rejection and recoverable publication remain required.
Back/Cancel never publishes the draft or skips candidate cleanup.

For architecture boundaries see [dynamic remotes](adr/0004-dynamic-remotes.md)
and [Crypt/OAuth](adr/0005-crypt-oauth-and-dependencies.md). Follow the
[current manual procedure](TESTING.md#manual-checks-and-recording-results) for
both languages, native protected fields, read-only names, advanced controls,
browser authorization, cancellation, error selection and packaged focus/speech.
