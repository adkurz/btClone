# Native UI layout

## Configuration workflows

Tools > Configuration shows source, protection, active path and readiness.
Escape closes the dialog and returns focus to the previously focused control
when it is still available.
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

The scrollable Design page uses a native `wx.RadioBox` with System setting,
Light and Dark. The Appearance label, choices and restart instructions are
translated into German. Tab and arrow keys use native navigation. OK saves
through the worker and temporarily disables the group. A failed save keeps the
draft editable. Cancel discards the draft. The theme stays unchanged until
restart. Closing the dialog restores focus to the invoking control.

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

## Main-window navigation

The main notebook contains Remotes, Mounts, Transfer profiles, Queue, Transfer history,
Overview and Activity (Ctrl+L). The shortcut opens Activity. The Overview tab
has an Installation details button. The menu bar contains File, Tools and Help.
File offers New, Hide to notification area and Exit application (Ctrl+Q).

Remotes, Mounts and Transfer profiles are listed by name from A to Z. Case
differences do not affect the alphabetical grouping, and accented letters sort
with their base letters. Selection follows the entry when its position changes.

In Mounts and Transfer profiles, **Duplicate...** (Ctrl+D) opens the editor
with the title **Duplicate mount profile** or **Duplicate transfer profile**
and the proposed name selected. The shortcut belongs to the focused list.
Saving selects the new row. Cancelling leaves the original selected.

Transfer profiles shows the native list and status. Open profile actions from
the list context menu using right-click, Shift+F10 or the
Menu key. Create profiles through File > New > Transfer profile or Add
transfer in the list context menu, including when the list is empty. A blocked
prerequisite adds Configuration or Installations to the context menu, with the
same command also available under Tools.

For any profile selection the context menu starts with **Run directly**
(Ctrl+Enter), **Add to queue** (Shift+Enter) and **Show preview...**
(Ctrl+Shift+Enter).
Keep the shortcuts local to the list. Enter alone opens details.
Direct execution needs a compatible free slot and leaves the queue state
unchanged. Multiple selection preserves the focused row and allows queuing
in display order while disabling direct start, preview and single-profile
edits. The preview offers **Refresh preview**, **Run directly**, **Add to
queue** and **Cancel** (default). A deferred temporary draft can only be
released for its existing queue entry. History offers Add to queue again
for eligible runs.
The notification area offers Show queue and the same pause/resume actions
as the main window. The Trigger column distinguishes direct starts, manually
queued profiles, temporary transfers and the individual schedule triggers.
The Queue tab uses a native report list. Enter opens selectable
job details. Alt+Up/Down and Alt+Home/End reorder pending jobs, Delete removes
a manual job, and the context menu exposes these actions plus hold, release, draft
review and active cancellation as applicable. Pause and resume share a button.
Disable Pause on an empty list in both the tab and the notification area.
Keep Resume available even when the last row disappears during a pause.

## Preferences dialog

Tools > Preferences..., Ctrl+, and the notification-area menu open the
platform-specific `wx.PreferencesEditor`. On Windows, wx creates the modal
dialog, notebook and OK/Cancel buttons. btClone enables resizing and adds a
shared status message. The tabs are General, Design, Mounts, Transfers and Keyboard
(Allgemein, Design, Einbindungen, Übertragungen and Tastatur in German).
The General tab uses the stock wx caption in the active wx locale. The other
four tabs use captions from the btClone catalog.
Each scrollable page exposes its localized tab caption and the MSAA
`ROLE_SYSTEM_PROPERTYPAGE` role. This gives screen readers the page context
when Tab enters its controls. The controls retain their native labels and roles.
Transfers has a labelled job-count choice, a labelled bandwidth field and
checkboxes for pausing on failure and automatically resuming at startup.
Invalid bandwidth input reveals that page and selects the field for correction.
General contains interface language, size display unit, close to notification
area and notifications for mounts and transfers. Mounts contains the optional
default parent folder and its native picker. New folder mount profiles use the
saved parent as an editable suggestion. Keyboard contains the global shortcut
field, Record shortcut, Use default shortcut and shortcut status. Left/Right
changes pages with focus on the native tab headers. Tab enters page controls and
Shift+Tab returns to the headers. Ctrl+Tab retains native behavior. Leaving a
page cancels recording and preserves the draft.
Validation and registration errors reveal the shortcut page and focus the field.
The editable shortcut uses translated key names in the running interface
language, such as Strg+Umschalt+Alt+C or Strg+Bild auf. Opening, recording and
resetting use the same names; manual input accepts these and portable names.
The labeled size-unit choice offers Standard (automatic), Bytes,
KB, MB and GB. Saving with OK immediately updates measured transfer sizes
and rates; fixed units never switch automatically. The selection is nonsecret,
stored in settings schema v4 and retained after restart. Upgrades keep a protected
original database backup. Native label/choice order, tab navigation and the
existing failure/draft handling apply to this choice too.

OK saves on the serialized worker and closes after success. Cancel, Escape
and the window close button discard the draft. Reopening reads saved values. A
failed save leaves the draft editable and displays a localized error owned by
the dialog. Save/dismissal controls prevent overlapping saves or closing while
one is pending. Save status is visible below every selected page. Background
mount observation can finish before the queued save;
foreground work temporarily disables saving. Existing registration compensation
and explicit mismatch repair remain in effect.

A fresh native dialog opens with the General tab selected and its header
focused. Once visible, the dialog identifies the first tab in its MSAA focus
event unless focus has already moved. Right Arrow moves directly to Design.
Tab from General enters the language choice. Its native label precedes it
in child and layout order.
Checkboxes label themselves. Closing restores focus to the invoking control.
OK and Cancel use a standard dialog button sizer, unique English/German
mnemonics and Enter/Escape.
Scrollable content and DPI-aware minimum sizing retain access on small windows.
No configuration, credential, remote or mount-cache policy changes are involved.

## Remotes list and actions

The native list shows name, backend, validation and content encryption.
At startup it contains a focused loading row before the main window appears.
The initial read replaces it with the remote rows, a message that no
  configuration is active, a changed-configuration notice, or a load error.
  The changed-configuration notice directs users to Configuration. For a new
  revision of the same file at startup, the status directs users to Reload.
  Status rows have no remote actions.
A changed message receives row focus. When the list fills, focus goes to the
first remote or returns to the previous selection after same-source recovery.
These updates leave keyboard focus on its current control.
The Remotes tab provides Add and Details buttons. Reload is available through
the native context menu and F5 or Ctrl+R on the Remotes tab. Right-click,
Shift+F10 and the Menu key open the same context menu. Reload stays available
after a configuration load error while the selected rclone is ready and the
application is idle.

## Remote directory picker

The [picker](manual-en.md#choose-a-directory-on-a-remote) opens on the
path in the invoking field. A labelled path field, filter, single-selection
native report list and polite status region share one resizable dialog.
Enter opens a row, Ctrl+Enter accepts the open directory and the row's
context menu selects that child directly. Right-click targets the row under
the pointer. Right-clicking empty space clears the selection and opens no
menu. Shift+F10 and the Menu key target the focused row when a selection
exists. Cancelling leaves the original field unchanged. Selection and
cancellation both return focus to that field.

The serialized application worker holds one authenticated RC session at a
time for the dialog. It applies the connection test's remote dependency checks, reads
one level with `operations/list` and checks `CanHaveEmptyDirectories` before
offering folder creation. Only a confirmed child name can issue
`operations/mkdir`. Recheck the target before the write and verify the
result with a fresh listing. A provider can refresh credentials while browsing.

The worker keeps a session-keyed fingerprint of the original remote and its
checked dependencies. A running rclone can reload its configuration while
still using an older filesystem. Check for configuration changes before
serving cached listings and after listing. Compare a fresh independent read
against the opening fingerprint before creating a folder or returning a
selection. A changed target ends the session and leaves the invoking field
unchanged. Unrelated remote edits and SFTP shell detection are harmless.
Changes to credentials in the selected chain require a new selection because
the picker cannot establish that the account is unchanged.

Keep one outstanding request and at most one newer navigation destination.
Only the latest successful navigation updates history. If opening a path
from the field fails, keep the exact input for correction and retain the
last successful listing and selection. Preserve path and filter edits made
after the latest request, including on failure or stop.
Apply the current filter to the returned list. Selection and folder creation
stay disabled while the entered path differs from the open directory.

Stop loading and Escape interrupt a blocked listing or capability request
by ending the picker's own rclone process. The worker waits for cleanup
before reporting completion. Stop keeps the last displayed directory.
Before reconnecting, check the original binding and dependency fingerprint
even when the user immediately accepts that directory. Folder creation and
its verification cannot be interrupted by these actions.

Up to 50 listings share an 8 MiB in-memory cache for up to 60 seconds each.
F5 bypasses the cache. Closing drops it and stops the picker process on the
worker. Directory entries stay out of Activity and persistent application state.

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

In the standard wx About dialog, the License and Developers headers serve as
visible labels. Each expandable section's read-only field uses its localized
header as its accessible name. The native test checks the names through MSAA
after expanding the sections.
