# Phase 6 accessibility and localization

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

Physical keyboard, NVDA/JAWS, translated layout at 100/150/200 percent scaling,
high contrast, long profile/path names and packaged Explorer interactions still
need manual acceptance. Earlier phase acceptance does not establish these new
workflows. Include cancellation and blocked Exit, delayed write-back, unknown RC,
and a force-stop warning with preserved cache in that manual review.
