# 0011: Bisync in transfer profiles with rclone defaults

Date: 2026-11-01. Status: implemented; focused verification is recorded in
[testing](../TESTING.md#bisync). The user explicitly authorized Bisync beyond the
original ten-phase release scope, requiring robustness, security and rclone
defaults without artificial feature restrictions. Other P3 work remains deferred.

Reuse TransferService, immutable prepared contexts, TransferProfile/Run JSON
payloads, owned CLI lifecycle, existing secret delivery and schedule authority.
Add a typed BisyncOptions model and a fourth transfer kind. Old payloads decode
with empty Bisync options and no Path1 backup; no destructive schema migration
is needed. Source-backup endpoints participate in trust, overlap, configuration
dependency and remote-reference checks just like the existing endpoints.

Do not copy the one-way combined logger or retry override into Bisync. Bisync's
successful real dry-run and source validation are its review evidence. A bounded
session-only sanitized native text report replaces the directional change catalog;
directional comparisons remain unavailable. Truncation is disclosed and does not
restrict executable work. An interrupted/failed preview never authorizes Start.

Resync is explicit, one-shot TransferRun state. Default mode passes only --resync,
and other preferences also pass --resync-mode. Carry it through refreshed review
and exactly one execution. Never persist it in a profile or schedule. Existing
schedule pause, atomic terminal completion and consumed-deadline rules apply.

Bisync options omit unset values so the selected rclone owns its defaults.
Percent deletion limits are separate from Sync's file-count limit; all conflict
choices and Force remain available. Remove the old small concurrency/deletion
numeric ceilings, retaining the CLI's signed-64-bit representation and minima.

Use private config/profile/scope-specific working directories to prevent shared
baselines and preserve recovery state. Before previews, retire only disposable
dry-list artifacts when no rclone lock is present. Fingerprint retained state on
the worker before preview and recheck before execution. Never clear actual
listings or locks; no universal concurrency guarantee is claimed. Endpoint/filter
scope changes preserve old state and require a deliberate new baseline.
Local data roots are captured before backup resolution and included in the
work scope, so repointing an alias cannot reuse its old directory's baseline;
changing only backups does not invalidate it. Remote
definition changes retain the documented standalone-rclone obligation to review
underlying data identity before reuse. No secrets or definition/token fingerprints
are written by the scope key or preview evidence.

The separate [Bisync safety specification](../BISYNC.md) covers initialization,
conflicts, deletion guards, interruption recovery, backups and dry-run semantics.

The existing TransferController retains a documented module-size exception for
this bounded extension (444 nonblank lines). It remains the single GUI owner of
the shared modal progress/review lifecycle, cancellation and deferred worker
callbacks; splitting that ownership during this feature would expand the
verification boundary. New Bisync widgets, options, state/report handling and
domain validation live in dedicated companion modules. No I/O or transfer engine
logic is added to the controller.
