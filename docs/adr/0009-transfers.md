# 0009: Explicitly reviewed rclone directory transfers

Date: 2026-10-22. Status: implemented; verification and manual acceptance are
tracked in [Phase 9 evidence](../PHASE9_VALIDATION.md).

Profiles bind a configuration UUID and named-remote UUIDs, never a remote name
alone. Local endpoints are absolute directories. Remote paths are relative to a
selected existing definition; inline backend expressions and raw CLI options are
unavailable. The existing rclone snapshot, provider registry, wrapper graph,
transport/SSH trust, configuration observation, executable lease and mode-aware
password helper apply before preview and execution. Plaintext never uses keyring.
No runtime dependency update, configuration copy or protection conversion is
introduced. The development-only virtualenv security update is recorded in the
validation report.

One supervised CLI process executes `copy`, `move` or one-way `sync`. This keeps
per-job statistics isolated without another privileged RC API. Processes start
suspended, enter an owned kill-on-close Windows Job and run hidden/unelevated.
Two bounded drainers discard raw JSON diagnostics and filenames, retaining only
validated numeric statistics and combined-report counts. No unbounded output or
raw provider errors enter history, Activity, exceptions or widgets. Unknown
counters remain unknown. A nonzero exit, comparison error or measured transfer
error prevents success. Automatic high/low-level retries are disabled.
Move additionally disables the whole-directory `DirMove` optimization in preview
and execution, retaining observable per-file operations. This follows the
[selected-version-compatible rclone feature policy](https://rclone.org/docs/#disable-string)
and avoids combined-report limitations for whole-directory server moves.

Every launch requires a real dry-run, then an explicit selectable native review
with Cancel as the default. The session-only review expires after five minutes
and is consumed once. Execution revalidates the entire profile, config identity,
observed generation, executable and endpoint resolution. Source/destination data
can change after review: a preview is an estimate, not a transaction. Per the user
request on 2026-10-22, new profiles default to `--max-delete -1` (unlimited),
superseding the original zero-deletion default. Zero still blocks deletions;
positive limits up to 1,000,000 remain enforced in review and by rclone even if
data changes after preview. Saved limits are preserved. The delete-after policy
remains enabled, and filters never enable delete-excluded.
Move may remove already copied source files. Copy may overwrite destination files.
Cancellation cannot undo completed changes. Retry always prepares a new preview.

The optional backup root must use the destination filesystem and be disjoint
from both endpoints. Rclone receives a unique run-UUID child directory, retaining
overwritten/deleted versions when supported. Default rclone integrity checking
remains enabled. Optional checksum comparison uses rclone's documented fallback
to size when no common hash exists; no universal checksum/atomicity claim is made.

Conservative collision policy: one transfer at a time, with no concurrent owned
mounts. New mounts and automatic mount recovery also refuse an active transfer.
Source/protection/definition mutations observe the composed workload guard;
referenced remote removal remains blocked by saved transfer profiles. Wrapper
lineage checks reserve the entire backing root when filenames can be transformed.
Local links, overlapping endpoints/backups, volume roots, device/ADS/UNC paths and
application/configuration storage are refused. External writers must be stopped;
application locks do not coordinate arbitrary independent rclone processes.

The independent restricted SQLite database has a validated application ID and
schema version, at most 128 profiles and 200 history entries. Profile payloads
are limited to 128 KiB and run payloads to 256 KiB in UTF-8. Encoding
limits are enforced before writes, with run headroom; oversized Unicode filters
cannot poison otherwise readable state. Unpaired surrogates are rejected.
It stores profile snapshots, safe endpoint/config paths, timestamps, counters and
safe result codes.
There are no unlock secrets, backend credentials, raw report paths or PIDs for
adoption. Durable intent precedes process creation. Startup marks unfinished runs
and expired reviews as interrupted; nothing resumes automatically. Final readback
reloads the actual same-mode configuration so token updates invalidate stale UI.
Exit waits for an active transfer to be explicitly cancelled and observed stopped;
closing to the tray keeps it supervised.

The native Transfers tab and main Transfer menu expose profiles, progress, history,
preview/retry, review/start, cancellation and details. Right-click, Shift+F10 and
the Menu key use the same handlers. Polling preserves selection/focus and changes
only observed values; failures stay reviewable without repeated modal alerts.
English/German labels, numeric display and selectable review/details are included.
Physical NVDA/JAWS and packaged accessibility remain separate acceptance gates.
Scheduling, unattended authorization and bidirectional sync belong to later work.
