# Phase 7 accessibility and localization

The recovery controls are standard native menu items in both the main Mount
menu and right-click/Shift+F10/Menu-key context menu. Recovery remains reachable
from the main window. No custom control, pointer-only action or tray dependency
is introduced. The commands are Review and retry, Enable automatic recovery
and Disable automatic recovery. The profile dialog also has a native, visibly
labelled Automatic recovery checkbox with a wrapped retained-write/startup warning.
Its saved value is restored on reopen; VFS presets do not modify it. Initial focus
remains on Name. No redundant accessible-name overrides are added.

Enable/reset and interrupted resume require explicit native confirmation with
retained-write consequences. Disable preserves focus, the running process and
cache. Degraded, Recovering and Needs user action are textual states. Details
contains desired state, consumed attempts, next UTC deadline, measured write-back
and safe issue code with the existing localized recovery instruction. A cache-space,
configuration or settings-storage fault therefore has a readable action rather
than only an internal code. Unknown measurements remain unknown. Background transitions
use the existing selectable/coalesced Activity and in-place list updates without
modal speech interruptions or focus changes. Passwords/raw backend output remain
excluded from ordinary diagnostics and announcements.
Enable/disable work while unmounted and read back actual authority on the worker.
Reviewable operation status and Details distinguish the saved preference from
active/inactive recovery for the current mount. Disable remains available for an
enabled profile while stopped or fault-paused; reactivation remains reachable
after a fault/reset. A saved preference after manager restart is not announced
as active authorization, and interrupted-write resume still needs review.

Protection/password maintenance offers writer-close/stop and optional restart
confirmations before worker execution. The existing masked-password dialog and
its label/focus rules are reused. A failed stop leaves an actionable error and
preserves pending data. All file, credential and subprocess operations use the
serialized worker; only GUI delivery modifies controls.
Queued live-health reads never become launches; stale no-workload snapshots
cannot authorize stopping a newly appeared mount. Exit keeps the window open
through preflight and maintenance restarts even before a process ID exists.

English remains source/fallback. Babel manages the complete German messages,
named placeholders and compiled resources. Native automated tests cover both
languages, cancelled/accepted recovery, disable, saved form values, preserved row focus, menu parity
and blocked editing/removal for retained runs. Those tests establish native event
delivery, not manual screen-reader acceptance.

The user reported green Phase 7 NVDA and acceptance tests on 2026-10-20. Specific
unreported JAWS, scaling/high-contrast or disposable-environment scenarios are
not inferred. The subsequent readiness correction reuses the existing translated
verification error, textual states, retry counts, Details and review action;
it introduces no controls, strings, focus changes or new announcements. Fresh
manual/package acceptance of that correction is separate from the user's earlier
report. The later saved-preference checkbox, menu and wording revision needs
fresh manual NVDA/JAWS acceptance; the earlier green report does not cover these
controls. See [current revision evidence](MOUNT_RECOVERY_PREFERENCE_VALIDATION.md).
