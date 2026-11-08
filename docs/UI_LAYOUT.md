# Native UI layout

## Configuration workflows

Tools > Configuration shows source, protection, active path and readiness.
Change file (Set up configuration on first use) groups default discovery,
existing file selection, creation and private copy. A recovery button appears
next to the relevant status, including the offer to adopt an older private
file. Backups has a native selection list with explicit create, restore,
export and delete actions. Restore from the list is limited to the active
configuration identity. Encryption shows actions for the current protection
mode and opens separate management for unused passwords. Technical details
holds selectable source diagnostics and the explicit file rewrite action.
Manage remote definitions in the main Remotes view.

## Active configuration location — 2026-11-04

The main-window title includes the adopted configuration's filename. Tools >
Configuration exposes its complete absolute path in a labeled read-only field
that remains reachable with Tab. Copy path copies only that path through the
native clipboard; Open folder asks Explorer to open its parent directory using
the existing background worker. The configuration itself is never opened in an
editor or modified by either action. Clipboard/folder failures use selectable,
localized error dialogs with recovery guidance.

Location actions require an adopted binding and are disabled during work/Exit.
They remain available for missing, locked or changed active files, independently
of rclone availability. A newly discovered default path does not replace the
confirmed one. Inspection and legacy-adoption candidates are marked as
previews and do not populate the active field or window title. Cancelled or
failed source changes retain the previous active location; successful source selection
updates it. Full source/protection details remain in the existing selectable
configuration information. No persistence migration or new credential access is
needed. English/German catalogs include the new labels and error guidance.

## Dependency selector

Tools > Installations shows the saved rclone above a native version/state/path
list. The saved row has a text marker, and the path column expands with the
window. Search again preserves the highlighted executable while its path remains
in the results. Use selection, Choose rclone.exe, Details, independent WinFsp status and
Close. Browsing uses a native file picker; rechecking refreshes actual discovery.
Dependencies are installed externally. Missing WinFsp blocks mounting only.
Selection stays explicit; old installer journals are ignored. All checks use
the serialized worker and preserve focus on completion.

## Native light/dark appearance (2026-11-02)

Preferences has a third, scrollable Design page, following btText's native
`wx.RadioBox` with System setting, Light and Dark. The persistent Appearance group
label and all choices/restart instructions are translated into German. Native
Tab/arrow navigation and OK/Cancel/Apply use the existing worker save and focus
restoration. Saving freezes the group; a failed save keeps the draft editable.
Cancel discards only changes since the last successful Apply. No theme changes
occur in the active session.

The composition root calls `wx.App.SetAppearance` with
`wx.PyApp.Appearance.System`, `.Light` or `.Dark` immediately after constructing
the application, before any windows. This is the same API and startup behavior as
btText, with no custom palettes, Windows registry manipulation or owner-drawn
controls. wx owns native colours and high-contrast behavior. System mode reads
the Windows app appearance at startup; changing either preference requires a
user-controlled exit/restart. No automatic restart interrupts mounts or transfers.

Settings schema v6 adds a constrained, nonsecret appearance value, defaulting to
System. Upgrades from v1–v5 retain a protected original database backup and all
existing values. No rclone configuration, credential or dependency changes are
involved. See [Testing](TESTING.md) for native and package verification.

## Separate preferences dialog (2026-10-21)

The current main notebook contains Remotes, Mounts, Transfers, Overview and Activity.
Preferences now opens through Tools > Preferences... / Ctrl+, or the notification
area, in a separate resizable native dialog inspired by btText. General contains interface language,
size display unit, Windows login startup and close to
notification area. The global shortcut field, Record shortcut, Use default
shortcut and shortcut status have their own Keyboard shortcuts tab (German:
Tastenkürzel). Left/Right changes pages with focus on the native tab headers;
Tab enters page controls and Shift+Tab returns to the headers. Ctrl+Tab retains
native behavior. Leaving a page cancels recording; drafts survive page switches.
Validation and registration errors reveal the shortcut page and focus the field.
The editable shortcut uses translated key names in the running interface
language, such as Strg+Umschalt+Alt+C or Strg+Bild auf. Opening, recording and
resetting use the same names; manual input accepts these and portable names.
The labeled size-unit choice (2026-10-24) offers Standard (automatic), Bytes,
KB, MB and GB. Successful OK/Apply immediately updates measured transfer sizes
and rates; fixed units never switch automatically. The selection is nonsecret,
stored in settings schema v4 and retained after restart. Upgrades keep a protected
original database backup. Native label/choice order, tab navigation and the
existing failure/draft handling apply to this choice too.

OK saves on the serialized worker and closes after success. Apply saves and
keeps the dialog open; Cancel, Escape and the window close button discard changes
since the last successful save. Reopening reads authoritative saved values. A
failed save leaves the draft editable and displays a localized error owned by
the dialog. Save/dismissal controls prevent overlapping saves or closing while
one is pending. Save status is visible below every selected page. Background
mount observation can finish before the queued save;
foreground work temporarily disables saving. Existing registration compensation
and explicit mismatch repair remain in effect.

A fresh native dialog is used on each opening. The native language label precedes
its choice in child/layout order; checkboxes label themselves. Focus starts on
the language choice and returns to the invoking control. OK/Cancel/Apply use a
standard dialog button sizer, unique English/German mnemonics and Enter/Escape.
Scrollable content and DPI-aware minimum sizing retain access on small windows.
No configuration, credential, remote or mount-cache policy changes are involved.

## Remote list without repetitive notes (2026-10-17)

The native remote list omits the repetitive Notes column in both languages.
The remaining columns show name,
backend, validation and content encryption. Native row selection, focus and
menu actions retain their existing behavior. Removal confirmations and service
safety checks are unchanged. The obsolete messages are removed from the Babel
template and German catalog; the runtime catalog is recompiled.

## Connections-tab menu actions (2026-10-13)

The Connections tab now has only Add connection and Details buttons. The
connection menu in the menu bar and the native context menu already include
Reload; both retain the same worker handler and availability checks. F5/Ctrl+R,
right-click, Shift+F10 and Menu remain available. Removing the two extra buttons
reduces tab stops without removing a command. Both languages retain the existing
menu labels; obsolete button messages are removed from the active Babel catalogs.
Configuration/credential storage and security policy are unchanged.

## Saved rclone selection at startup (2026-10-13)

The saved executable is revalidated on the serialized worker at every launch.
An absent choice opens Installations immediately; a missing, invalid or failed
saved-executable check opens it after the result. A ready saved choice leaves
the main window and focus alone. Startup discovery runs independently of the
active Remotes tab. Selection remains explicit, persists through SQLite, and
never falls back to a different PATH candidate. Missing WinFsp alone leaves the
selector hidden; its unavailable status remains in Overview and Details.
Dismissed dialogs stay dismissed during later rechecks, and Tools can reopen them.

## Selectable overview information — 2026-10-28

The Overview tab now presents rclone/WinFsp status, dependency setup guidance
and configuration status in one native multiline read-only edit field. The
persistent Installation status label also supplies its English/German accessible
name. Tab reaches the field before Installation details; text can be selected
and copied like the details dialog. The field expands with the window and
scrolls longer content. Background updates preserve focus and selection bounds
and do not emit text-edit events; unchanged updates leave the field untouched.
Setup guidance appears only when rclone is unselected/missing or WinFsp is
missing. Initial checks and ready installations omit it, without empty paragraphs.
Discovery and rclone selection update it immediately. Other dependency errors
retain their specific status instead of implying a missing installation.

Detected WinFsp reads Installed/Installiert in summaries and details. This is
installation presence only; actual mount readiness and failures remain governed
by the existing checks. No configuration, credential or execution policy changes.

## Native control labels — 2026-11-08

Use preceding same-parent `wx.StaticText` controls in creation order to label
native fields and lists; checkboxes use their own visible labels. Do not copy
these captions into wx window names. This applies to configuration paths,
installation status/selection, provider search/selection, transfer profile/history
lists, SSH identity review and schedule controls. Field-specific Details button
context remains separate. Automated native tests check the label order and
nonempty captions; these structural checks do not establish screen-reader output.
