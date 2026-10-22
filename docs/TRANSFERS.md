# Transfers

Open **Transfers** and choose **Transfer > Add transfer**. Choose Copy, Move or
One-way sync, an absolute local source/destination or an existing named remote,
and directory paths. The contents of the source directory are transferred.
Remote paths are relative to the selected remote. A local folder picker is
shown only when the corresponding source, destination or backup location is
**Local folder**. Selecting a remote hides that picker; switching back shows it
again without changing the directory text. Profiles remain bound to their
configuration UUID and remote UUIDs across restart; selecting another config
cannot redirect them.
WinFsp is not required. Stop existing mounts before starting a transfer.

Save the profile, select it and choose **Preview / retry**. This runs rclone with
`--dry-run` and never grants automatic execution authority. After the actual
preview finishes, choose **Review and start**. Read the selectable source,
destination, config file, operation, comparison counts and deletion limit. Start
requires explicit confirmation; Cancel is the default. A preview expires after
five minutes or when settings, configuration or executable identity change.

Copy can overwrite files. Move removes files from the source after copying.
One-way sync can delete destination-only files. New profiles default to **-1
(unlimited deletions)**, matching rclone. Set **0** to block deletions or a positive
number (up to 1,000,000) to cap them. Existing profiles keep their saved limit.
After changing the limit, save and preview again. Rclone enforces any finite
limit as well as delete-after behavior during execution. Local and
remote content can change after preview, so the report is not a snapshot or a
transaction. Stop independent writers before starting. Do not use production data
to learn destructive behavior.

Optional include/exclude patterns use rclone syntax, one per line. Empty include
patterns include everything. Excluded destination files are not explicitly
deleted. Bandwidth is bytes per second (zero is unlimited); file-transfer and
checker limits affect the actual child process. The optional backup directory
must be separate from source and destination on the destination filesystem.
Each actual run adds a unique UUID directory there to preserve previous versions
when the provider supports the requested operation. No backup directory means no
version backup; no guarantee is made for unsupported server semantics.

Rclone's normal post-copy checks remain enabled. Checksum comparison additionally
selects `--checksum`; where no common checksum exists, rclone falls back to size
only, as the option explains. A backend may not provide a total, rate or ETA:
the UI displays **Unknown**, with no invented percentage. Measured bytes, totals,
throughput and ETA appear in the profile row. Details and the 200-entry bounded
history retain observed results, including failures and partial outcomes. Raw
provider diagnostics and file names from reports are excluded to protect secrets.

Use **Cancel transfer** to request cancellation. The UI waits for the owned
process to exit before reporting Cancelled. Already copied, overwritten, moved
or deleted data cannot be undone by cancellation. Inspect both endpoints before
retrying. **Preview / retry** always creates a fresh preview; there is no automatic
destructive retry. Exit remains blocked until the transfer has stopped; hiding
to the notification area keeps supervision active.

Each run has a 24-hour supervisor deadline. A run exceeding that deadline fails
with its partial-result history preserved and requires a fresh preview. Split
very large jobs into smaller scopes if necessary. Connection and idle timeouts
are conservative; providers that stop responding produce a real failure.

After a crash/restart, interrupted runs retain partial metrics and require review.
They never restart automatically. Removing a profile preserves local/cloud content
and history. Missing encrypted credentials require recovery in Configuration;
plaintext profiles do not need a dummy password or Windows credential entry.
Overlapping/link-based directories and application/configuration storage are
refused. Crypt/chunker paths reserve their entire backing root for collision
checks. All menus work with the keyboard, including the focused row's Shift+F10
or Menu key. Scheduling is outside Phase 9.
