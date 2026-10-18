# Rclone-led recovery and executable updates — 2026-10-18

User-requested focused policy change: remove btClone's historical comparison of
backend definitions, tokens and executable identity, and remove the recovery gate
for old records lacking historical identity. Rclone processes the reviewed current
backend configuration. Schema-v1/v2 retained runs share the regular confirmed
resume action; no profile recreation, database edits or manual legacy procedure
is required just because extra metadata was never recorded.

The old fingerprint function and launch/read comparisons are removed. Existing
schema-2 fingerprint columns remain unread for storage compatibility; new entries
leave them empty. Optional cache-path observations are learned from authenticated
rclone stats when absent. Exact outer target/cache, reservations, actual recorded
inner paths, pending/failed/unknown write-back and native handle safety remain.
Affected manager renames remain blocked. Where prior paths were observed, a
different empty namespace cannot clear older retained-write intent. Old runs
without those observations rely on rclone to select/reload its cache; btClone
does not reconstruct unavailable history or block that case. No cache is deleted
or moved as repair.

A supported rclone update is revalidated using the existing executable and API
checks. Its version/path/hash is not compared with the interrupted launch. Existing
processes remain bound to their own immutable context. This change does not waive
real executable, filesystem, credential or rclone operation failures.

## Verification

The real update test uses the cached reviewed official 1.75.1 ZIP, verifies its
SHA-256 against the existing artifact manifest, and extracts into an isolated test
directory. A real mount queues a file and is force-stopped. Only that disposable
executable is replaced in place by the currently validated external rclone bytes.
The new version is validated, the same profile/cache resumes, and the exact payload
must reach the disposable backend before clean stop clears the retained run.
The matrix covers plaintext/encrypted and schema-v1/v2 records; plaintext fixtures
reject keyring access. No installed rclone, production configuration or cache is
modified. No driver installation or dependency download is performed.

Environment verified: CPython 3.15.0 x64, wxPython 4.3.2, external rclone 1.75.2
and WinFsp 2.1.25156.0. The isolated older binary is the reviewed rclone 1.75.1.

```powershell
uv run --locked pytest -v --no-cov tests/test_mount_recovery_identity.py
```

**Passed: 10 tests in 446.04s (7:26)**. Six source/protection cases verify that
current tokens/unknown backend fields no longer trigger a historical gate, while
observed namespace changes cannot falsely clear queued data. Four genuine in-place
version updates cover schema-v1/v2 and both protection modes; all read the exact
pending payload back at the backend and finish with no retained run. Log:
`target/rclone-led-recovery-integration.log`.

The initial affected boundary/start/restart/configuration-delivery selection
passed **130 tests** (25.19s; eight real/native cases deselected in that command).
The final documented quick gate was:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_mount_restart.py tests/test_mount_restart_native.py tests/test_ui_errors.py tests/test_mount_configuration_delivery.py
```

**Passed:** **844 fast tests** (33.44s), then **48 selected tests** (337.98s,
5:37), Ruff lint/format, strict Pyright (zero errors), rclone policy,
512-message German catalog validation/compilation and Bandit (zero medium/high;
12 low findings). The selected cases include actual crash/restart in all source
and protection modes, native English/German confirmed resume/cancellation and
selectable error presentation, and configuration delivery. Log:
`target/rclone-led-recovery-check.log`. Test counts from the separate commands
overlap and are not a distinct-test total. Final diff whitespace validation passed.

The English/German message now explains actual cache-location problems and the
affected-rename guard, without requiring old definition hashes or a manual legacy
procedure. It uses the existing native controls and preserves their focus/labels.
No commits or publication were performed.

## Scope and limits

This revises the historical gates in the
[initial identity correction](MOUNT_RECOVERY_IDENTITY_VALIDATION.md).
It does not implement Phase 7 automatic retry/adoption/reboot reconciliation,
repair missing payload or resolve A1/A2. Fresh full coverage/dependency auditing,
package/Explorer, NVDA/JAWS, scaling/high contrast and clean-machine acceptance
are not implied by focused checks. An actual incompatible rclone format/API or
backend error must remain visible; the application must not invent successful
uploads or clear caches to hide it.
The older binary's local VFS/update exercise is limited evidence, not full renewed
qualification of every older backend or an update guarantee for incompatible
future rclone formats/APIs.
