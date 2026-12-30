# 0008: Desktop lifetime, explicit login mounting and reviewable Activity

Date: 2026-10-20.

## Nonblocking save-result delivery — 2026-11-08

Deliver queued results before unrelated desktop/supervisor polling.
Queue the original operation result before starting Activity file I/O. A single
daemon writer owns each Activity batch (at most 20 events); the thread-safe
queue retains at most 200 nonsecret events and the existing five-second failure
backoff and overflow warning. It never receives configuration, credential,
subprocess or widget objects. All application/service work remains serialized
on the original worker. This narrow logging exception supersedes the earlier
worker-only logging decision below; it adds no second application executor.

Handler I/O uses a separate nonblocking gate so existing mount-transition writes
fail safely into their retry queue when the Activity writer is busy. Neither
normal close nor Python logging.shutdown waits for a stalled writer. Exit gives
ordinary writes 200 ms; unwritten session events may be lost, as before. No
timeout is claimed for an individual Windows filesystem call.

Readback/render errors remain separate from the completed operation. Publish
an unavailable configuration before dependent callbacks when readback fails;
invalidate UI readiness if rendering fails. Deliver terminal callbacks despite
action-enablement errors, and invoke modal cleanup if success presentation
raises. Use safe issue codes only, with no automatic write replay or rollback.

The transfer editor exposes a labelled, selectable read-only status outside
its scrolling form only while saving. Its label and field start hidden and
hide again after failure. During Save, focus moves to that enabled status
while draft inputs and dismissal are frozen. Failure restores the draft and
name focus. Success closes directly without re-enabling the doomed widgets.
Provide English/German status text and retain the native modal/FIFO lifecycle.

User-directed revision (2026-10-27): remove the separate Desktop and recovery
guidance Help entry, dialog and associated English/German application texts.
The remaining Help commands and operational recovery workflows stay available.

## Installer-owned login startup — 2026-11-09

Following btText's Inno Setup definition, the localized `autostart` task is
unchecked on first install and adds a shortcut to the current user's Startup
folder. Only that shortcut passes `--login`. Updates retain the previous task
selection and remove the shortcut when the task is deselected. Uninstall
removes the shortcut with the installed files.

Setup also removes a former per-user Run value when it matches the legacy
command for the installed executable and default state directory. Select the
new task explicitly to continue autostart when upgrading from the application
preference. Source and custom state registrations are outside this migration.
Preferences schema v7 drops the retired field after backing up the original
database. Per-profile automount and scheduled-login consent remain in their
respective stores.

## Preferences, hotkeys and automount

On 2026-10-21 the user moved preferences out of the main notebook into a
resizable native dialog, reachable through Tools > Preferences... / Ctrl+, and
the tray menu. Only OK saves the settings through the existing worker and
closes the dialog on success. Failed saves retain the draft. Cancel discards
the draft across all pages. Prevent dismissal while saving and restore focus
to the invoking control afterward. Reopen from saved values. Language changes
still require a user-controlled restart.

The platform-specific `wx.PreferencesEditor` owns the dialog and its five pages.
General inherits its localized caption and any platform icon from
`wx.StockPreferencesPage` with `Kind_General`. The other four pages use
`wx.PreferencesPage` with btClone translations. Both page types use the same
scrollable panel and expose the caption returned by `GetName()` as the MSAA
property page name. On Windows, wx builds the pages before
`EVT_INIT_DIALOG`. At that point btClone loads the draft, enables resizing,
adds the shared status and binds the standard buttons to the
existing save and dismissal handlers. Keep the editor alive through the modal
`Show` call and release the frame's view reference on return. A later opening
creates new controls from the saved settings. When upgrading wxPython, verify
the Windows notebook, stock buttons and modal lifetime with the native tests.

The 2026-11-02 user-directed appearance addition follows btText: the Design
page provides a native RadioBox for System (default), Light and Dark. Persist
nonsecret keys in schema v6 with protected, transactional upgrades from v1–v5;
retain every existing value and original backup. Apply the saved mode through
`wx.App.SetAppearance` with `wx.PyApp.Appearance.System`, `.Light` or `.Dark`
before creating windows. Appearance,
like language, takes effect after a user-controlled exit/restart. wx owns native
colours and high contrast; there is no custom palette or global Windows-setting
change. See [native appearance](../UI_LAYOUT.md#native-lightdark-appearance-2026-11-02).

The native scrollable tabs are General, Design, Mounts, Transfers and Keyboard,
in that order. Keyboard contains the global shortcut field, recording/default actions
and shortcut status. General contains language, size display unit and close
behavior.
Native Left/Right switches pages while retaining tab-header focus; Tab enters
page controls and Shift+Tab returns to the headers. Do not assign focus from
page-change notifications. Ctrl+Tab retains native behavior. Switching pages
cancels recording without discarding drafts. OK and Cancel act on all pages.
Save status remains visible below the notebook.
Shortcut validation/registration errors select their page and focus its field.

The Mounts preferences page has an optional default parent folder with a native
directory picker. Schema v8 adds the path with an empty default after backing up
the original preferences database. After OK, new mount profiles use it
as an editable suggestion when the folder target is selected. Existing profiles
open with their own saved target.

Settings schema v2 introduced close-to-tray and the former login-startup flag.
The user-directed 2026-10-21 global shortcut adds schema v3 with a nonsecret,
locale-independent `toggle_window_hotkey` value, default `CTRL+SHIFT+ALT+C`.
Upgrades from v1/v2 retain one protected backup of the original database before
the additive transaction; existing preferences, revisions and executable
selection remain authoritative. Accept btText-style names, function/special/OEM
virtual keys and German modifier aliases; reject malformed/duplicate modifiers,
unmodified keys, modifier-only keys and debugger-reserved F12.

The 2026-10-24 size-unit preference adds schema v4 with locale-independent
`size_unit` values: automatic (default), bytes, kb, mb and gb. A protected original
backup precedes the transactional additive upgrade from v1/v2/v3; retain every
existing preference, revision and executable selection. Corrupt/unknown units
fail with the existing storage error rather than being silently reset. The
native labeled General choice participates in the existing draft/worker save
transaction. Saving with OK updates transfer rows immediately and subsequent
review/details use the same selection, including after restart. Fixed units never
promote. Pending saves disable the choice; errors retain drafts and the previous
display. No rclone configuration, credential or profile storage change is needed.

Shortcut presentation uses Babel key-name translations for the running interface
language, including modifiers and supported special keys. The editable field
accepts these names and existing portable syntax, then returns the canonical
value before registration or persistence. Opening, recording and resetting use
the same formatter. Language changes still require a user-controlled restart;
formatting alone must not mark an unchanged shortcut as a settings change.

Use Windows RegisterHotKey on the GUI thread, not a keyboard hook. Reserve two
window-local IDs below 0xC000 to keep the old registration until the serialized
settings save succeeds. Release only the candidate on failure. Handle
WM_HOTKEY through wx.EVT_HOTKEY; MOD_NOREPEAT prevents held keys from repeatedly
toggling visibility. Register once at startup and release at frame destruction;
Preferences and Activity show any startup failure. Choosing OK retries the
registration even when the shortcut is unchanged. Recording also recognizes
the currently registered combination through its hotkey event. Native virtual-key
registration requires no temporary unregistration or layout polling.
Escape cancels recording. Tab ends recording and moves focus.
Drafts never persist before OK. Native labels precede
the editable shortcut field, and English/German mnemonics remain unique.
Capture key-down on the recording field and native scroll-panel navigation as
well as dialog/scroll-panel char-hook events: posted native keys can reach the
control without a char hook, while Tab can arrive as navigation instead of a
key-down. Recording focuses the labeled field; successful capture returns focus
to Record shortcut, including capture through WM_HOTKEY. Tab then reaches Use
default shortcut. Ordinary editing/navigation retains native behavior when
recording is inactive.

Restore the last available child focus and request foreground activation only
on explicit restore commands; respect a Windows denial with the existing
attention indicator. Do not attach foreign input threads. A minimized frame is
restored by the hotkey. Any open modal dialog prevents hiding; no shutdown,
mount-stop or cache policy changes are authorized by a toggle.
API contracts: [RegisterHotKey](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey),
[SetForegroundWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow)
and [wx hotkey events](https://docs.wxpython.org/wx.Window.html#wx.Window.RegisterHotKey).

For v1, validate the database and retain a nonsecret SQLite recovery backup before a
transactional additive migration. SQLite backups preserve logical database state,
not identical file-header bytes. Bound backup waiting to three seconds and retain
failed backup/migration evidence. Revision compare-and-swap remains enforced.

Automount is an independent optional MountProfile JSON field, default false for
old profiles. The batch runs once when btClone starts with `--login`.
Revalidate the selected executable and reload the approved source in the actual
inherited login environment before selecting profiles by config UUID. The usual
services recheck remote identity, target/cache, mode and credentials at launch.
Keep the existing default binding's approved working directory for relative path
semantics; never replay saved environment variables to conceal a login mismatch.
Confirm a changed default path and report missing files. Use the actual
protection mode at the approved source as described in [ADR 0003](0003-configurations-and-recovery.md#current-configuration-reads-and-routine-saves).
Retained launches are rejected even when automount and automatic recovery are
both selected. Only a regular clean start grants the existing bounded, session
scoped recovery policy. No arbitrary processes are adopted or stopped.
Hold the launch-lifetime scope across login validation and the complete batch,
including before a PID exists. One failed profile does not start a retry storm or
prevent independent clean profiles from being considered. Cancellation is checked
between profiles and remains set through launch. No scheduling feature is added.

File > Hide to notification area leaves the same GUI, serialized worker and
mount supervisor alive. The native wx notification icon exposes Show, Activity,
Preferences, per-profile Mount/Unmount/Remount/Details and explicit Exit.
MountController supplies one availability function to the main/context/tray
menus. Tray dispatch rechecks the profile by UUID and its permissions after
popup presentation. Mount actions
leave the main window and its selection alone, including when minimized or
hidden. Required confirmations and requested details appear in their own native
dialog when the main window is minimized or hidden. Restore occurs only
on a user action or explicit second launch. Background observations leave the
window in place and follow the [mount notification preferences](0010-scheduling-maintenance.md).
Duplicate login launches stay quiet. Initial login
errors remain in reviewable Activity/config/mount status without surprise dialogs.
The same rule applies when the main window is minimized or hidden: operation
failures retain status and Activity without opening a modal dialog over another
application.
Defer initial keyboard focus on the Remotes list until the main window is first
shown. Assigning focus during construction can activate the hidden native frame
and announce it to a screen reader during login startup.
When the icon cannot be installed, show the window and retain normal safe close.
Hide modeless configuration/installation windows together with their main window,
preserving their state for the existing Tools actions; do not leave floating child
windows or reinterpret close-to-tray as application Exit when a child is open.

Alt+F4 uses the saved close preference. File > Exit application, its Ctrl+Q
accelerator and tray Exit use the same measured safe-stop workflow. When a
transfer is active, a native Yes/No dialog asks whether to cancel it. Yes pauses
new launches and continues Exit once the worker releases the transfer. Scheduled
work initializes its cancellation event under the same gate that admits dispatch
before validation. A confirmed cancellation survives the rest of that launch.
No is the default and leaves btClone and the transfer running.
Running uploads block normal Exit. Pending, failed or uncertain writes keep a
recovery record. On Windows session end, btClone receives the query ahead of
its rclone children. The query pauses
new transfer dispatch and vetoes while a transfer or an admitted scheduler
dispatch is in progress. The native blocker explains why. After Windows cancels
the session end, the same confirmation is available even from the notification
area. Yes requests cancellation, and the application continues polling the
result. The user retries Windows shutdown after the transfer stops. Resume
dispatch when Windows has cancelled the query and the blocker has cleared.
An open transfer review pauses Start and Refresh, including when the query
arrives in the older-preview confirmation. The worker checks the same launch
gate before consuming the review. After Windows cancels shutdown, keeping an
open review releases its shutdown blocker and restores both actions. Starting
still requires explicit confirmation.
Observe cancellation messages on the GUI thread because wx emits an app-wide
query but only emits an end event for committed session end. Keep graceful
mount stop checks on the serialized worker. A normal Windows query allows up
to 30 seconds for a verified stop, including rclone's 1.5-second delay before
running its exit hooks. btClone registers a localized native reason before
waiting, including when hidden, so Windows can display what btClone is doing.
A critical query retains the half-second wait. If the stop takes longer,
btClone vetoes with a localized native reason and finishes the attempt in the
background.
[rclone 1.76.0 core/quit](https://github.com/rclone/rclone/blob/v1.76.0/fs/rc/internal.go#L288-L305) ·
[Windows shutdown timeouts](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/mpc/application-shutdown-changes-in-windows-vista#default-timeouts-change-in-windows-vista)
A verified mount stop completes the shutdown check. Reopening the configuration
through rclone is deferred until Windows cancels session end. A blocked mount
opens a selectable explanation after cancellation, with a safe retry after
the user closes files and waits for uploads. A detected active upload blocks
automatic unmount. An unknown open-file status alone allows the stop to
proceed. For a writable cached mount, verified idle counters and a successful
exit allow the [post-stop cache check](0006-real-mounts.md) to clear the
recovery record. Writes can be lost on mounts in cache mode `off` or `minimal`.
After a veto, the user starts Windows shutdown again. Forced session end and
crashes can still interrupt writes and leave recovery records.
Keyboard restoration uses Windows' native notification-area menu or launching
the same application again, which uses the existing authenticated activation pipe.
The icon's default activation invokes Show btClone through the same guarded
restore path as double-click and the localized menu command; a double-click is
not required. Native regressions cover hidden-window restoration, selected page,
focus and refusal to reopen during shutdown in English and German.

Activity reads the bounded validated current log and two rotations. It accepts
only safe codes, never raw process output or exception messages. Configuration,
backup, transaction, RC-auth, key and cache files are not read for Activity.

Activity delivery revision (2026-11-08): operation results and measured mount
observations are independent of Activity persistence. A failed write cannot
invoke a successful action's failure callback or roll back the live hotkey; a
failed action retains its original safe issue. Configuration readback still
precedes continuations. `OperationActivity` owns one shared queue of at
most 200 safe events with original observation times. A separate daemon writer
attempts at most 20 writes per batch and waits five seconds after a handler
failure; the GUI timer requests batches without occupying the application
worker. Filesystem/logging calls never hold the queue's state lock. Exit waits
at most 200 ms for ordinary writes; handler close and logging shutdown do not
wait for a peer's stalled write. Pending session events may be lost on exit.

`MountActivity` coalesces measured faults/recovery on the serialized application
worker and admits them to that same queue, without performing file I/O. Advance
a profile's last reported state only on admission; a full queue retains earlier
evidence and retries the latest measured transition, also after the last mount
exits. Deliver admitted transitions immediately to native Activity, independently
of durability. The shared English/German storage warning remains reviewable
without focus changes or repeated modal errors. Queue overflow retains a
session-long warning. Explicit history reload merges pending events; uncertain
writes can appear twice on disk but identical history entries are deduplicated.
No action or mount is replayed because logging failed.

On 2026-10-21 the user removed support export from the product scope. Its ZIP
writer and the technical report appended to desktop guidance are removed;
Activity, installation details and localized recovery guidance remain available.

The Inno Setup executable uses the locked onedir/helper/catalog policy and
includes license notices. Setup provides Start menu, optional desktop and
optional per-user startup shortcuts. Portable ZIP builds are temporarily
disabled. Keep the build manifest and artifact checksum with local evidence.
Keep incomplete outputs for diagnosis. See [Testing](../TESTING.md) for package
verification. Portable deployment does not migrate Windows credentials.

The existing controller/module-size exceptions remain: lifecycle ownership and
native continuation delivery stay together. New desktop, startup, login,
Activity and migration modules remain small; no additional executor is added.
