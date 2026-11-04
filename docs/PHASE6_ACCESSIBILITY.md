# Phase 6 accessibility and localization

The 2026-11-01 manual drive-letter selector uses a native `wx.Choice` with a
persistent preceding label and keyboard-accessible refresh button. Only manual
mode shows the letter list; folder mode shows its separate path field/picker.
Background namespace queries deliver persistent localized status on the GUI
thread without moving focus. An occupied saved letter requires explicit
selection; empty/failed checks block saving with an actionable EN/DE message.
Automated native label, focus, mode, refresh, save and failure checks are recorded
in [Testing](archive/TESTING_THROUGH_2026-11-04.md#free-drive-letter-selection). Physical NVDA/JAWS,
high-contrast/scaling and fresh packaged-build acceptance remain unrun for this
control; the historical NVDA acceptance below does not cover it. Configurations,
credential policy and secret handling are unchanged.

The [start-failure correction](MOUNT_START_FAILURE_VALIDATION.md) closes A2:
Cancel start ends on exceptions, existing English/German sanitized error text
replaces the starting status, and an automatic worker readback updates recovery
or live-process rows. Actions remain disabled until readback. Native selection
and focus stay on the Mounts list; the original selectable error dialog remains.
No new strings, controls or accessible-name overrides are introduced. Automated
native checks cover both languages/protection modes; the earlier NVDA result is
not a fresh screen-reader or packaged-build check of this correction.

The [background Activity correction](MOUNT_ACTIVITY_VALIDATION.md) closes A1:
sanitized mount faults and verified status recovery become persistent, selectable
Activity entries in English/German. Repeated polls do not repeat entries or
rewrite unchanged Activity text, preserving its selection/caret. The worker
performs logging; native delivery adds no modal dialog, notification, focus change
or automatic recovery. A log-write error remains visible in native status without
repeating the same status update on each retry. No secret values are announced.
The earlier user-confirmed NVDA result remains historical evidence; this follow-up
has automated native checks and still needs its own screen-reader/package check.

The recovery explanation uses the existing selectable native English/German error
dialog. Following the user-directed policy revision it describes actual missing,
changed or unreadable cache locations and the affected-rename guard; it no longer
requests historical settings or manual legacy recovery. No new controls,
focus behavior or secret announcements are introduced. Catalog checks and the
focused native evidence are recorded in
[current recovery verification](MOUNT_RCLONE_UPDATE_VALIDATION.md); the user's earlier
NVDA result is not a fresh screen-reader check of the new text.

On 2026-10-18 the user reported green NVDA tests for the current workflow.
This is user-confirmed acceptance; the exact binary/language/scaling scenarios
were not supplied. The [current audit](PHASE6_AUDIT_2026-10-18.md) separately
identified missing durable background-failure events (now corrected) and stale
start/recovery UI state (A2, subsequently corrected). The successful NVDA report did not close
those code defects. The original audit changed documentation only; the later
Activity correction updates behavior and English/German resources as described above.

The historical audit gate failed its F2 native-key simulation. A guarded probe
found another process in the foreground and a Button with wx focus, and refused
to inject a key there. The [test-driver follow-up](FULL_GATE_VALIDATION_2026-10-18.md)
now exercises real native modal cancellation/restoration and Windows keyboard
messages addressed to the verified test control. Exact focus/action checks remain
enabled, and the 20-case English/German menu matrix passes. Shared setup and mount
drivers also keep real I/O off the shown GUI thread. Production controls, focus
behavior and strings are unchanged by these test corrections. This evidence does
not claim a fresh physical-key, NVDA or packaged-build check.

Native wx controls provide the Mounts list, profile dialog, menus, confirmations
and selectable Details. Every profile input follows a persistent visible native
label in child/layout order; checkboxes label themselves. No redundant accessible
name overrides or custom-drawn controls are used. Tab/Shift+Tab and native scrolling
reach all settings. Folder selection disables network mode and keeps that state
visible. Presets populate the actual fields; custom edits mark the preset Custom.

Ctrl+M creates a mount from the selected remote. Enter opens Details. Delete
confirms profile deletion. The Mounts tab has no action-button row; the main menu
and Shift+F10/Menu-key/right-click context actions share the real handlers,
including start cancellation during a running start. Text editing retains ordinary
control-key behavior. Polling updates changed cells without recreating rows or
moving focus.
Errors remain selectable, and safe diagnostics exclude cache content, backend
responses and all credentials. Routine checks do not steal focus or open dialogs.

The English source and Babel German catalog cover new actions, input labels,
states, pending/unknown writes, session/dependency errors and explicit stop/force/
Exit warnings. Numeric serialization is locale-independent. See
[Phase 6 evidence](PHASE6_VALIDATION.md) for actual native cases and catalog counts.

Separate physical-keyboard scenario details, JAWS, translated layout at
100/150/200 percent scaling, high contrast, long profile/path names and packaged
Explorer interactions remain unrecorded. Do not infer these individual results
from the general NVDA confirmation. The detailed procedure includes cancellation
and blocked Exit, delayed write-back, unknown RC, and a force-stop warning with
preserved cache.
