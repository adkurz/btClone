# Remote edit values and native input correction

Date: 2026-10-14. Focused fix within existing remote management; Phase 5 remains
Implementation complete — acceptance pending. No later phase is started.

The existing-password blank-input behavior described below is superseded by the
clarified 2026-10-16 [native password-field editing](PASSWORD_MASK_VALIDATION.md).
The Sensitive/IsPassword and URL rules remain current; dated test results below
describe their original implementation.

## Root cause and behavior

The editor discarded every URI and treated rclone's `Sensitive` metadata as a
password flag. This left saved endpoints/usernames blank and applied password
style to ordinary sensitive identifiers. Rclone defines `Sensitive` for redacted
configuration output and `IsPassword` for password input, and its own configurator
distinguishes them. Verified against selected external rclone **1.75.2 Windows
amd64** and its [option definition](https://github.com/rclone/rclone/blob/v1.75.2/fs/registry.go)
and [native configuration logic](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/ui.go).

Saved known settings, including ordinary endpoint URLs and Sensitive host/user
identifiers, now reach their native edit fields unchanged. No backend/field
allowlist is added. Existing supplemental secret-name guards retain token,
password and private-key-body protection. Generated private OAuth questions
explicitly request private input without changing `IsPassword`; nonpassword
answers are not accidentally obscured. Review and diagnostics still redact
every stored value, including visible identifiers.

URI userinfo, query/fragment content, malformed authorities and embedded or
ambiguous URI expressions remain blank and preserved. No sanitized partial
value is loaded. Query/fragment content remains conservatively hidden even when
it may be public. Ordinary endpoint paths are displayed as stored.

Unchanged/reverted inputs submit nothing; only actual edits are submitted.
Blank saved passwords remain preserved. Configuration UUID/revision checks,
same-mode backups, original paths, external-writer conflict checks and
recoverable publication retain their existing behavior.

Main implementation: `application/remote_editing.py`, `domain/remotes.py`,
`application/remote_setup_state.py`; native controls continue to use the existing
`ui/option_input.py`. Regression coverage is in `tests/test_remote_edit_values.py`
and the existing model, review, setup and OAuth-boundary suites.

## Verification

Locked environment: CPython 3.14.7 x64, wxPython 4.3.1, external rclone 1.75.2.
Only disposable files and isolated Windows vault test namespaces are used.
No production configurations/accounts/cloud data are changed.

- URI visibility negatives and an unfamiliar Sensitive field verify generic
  behavior without backend/field exceptions.
- `uv run --locked pytest -q tests/test_remote_edit_values.py
  tests/test_remote_models.py tests/test_phase5_boundaries.py`: **119 passed**
  in 271.12 seconds. The final URI hardening added two further cases;
  `uv run --locked --no-sync pytest -q tests/test_remote_edit_values.py
  -m 'not integration'` subsequently passed **18 tests, 6 deselected**
  (`target/remote-edit-uri-regressions.log`). `--no-sync` uses the same already
  locked/validated environment without synchronizing it again.
- The real native matrix covers default, explicit and private sources, each
  plaintext/encrypted, and WebDAV/SFTP/FTP in English/German. It checks actual
  Windows `Edit`/`ES_PASSWORD` styles, adjacent labels, loaded values, unchanged
  and reverted submissions, read-only opening, same-mode saves, unchanged saved
  passwords/other definitions, original paths and immutable remote UUIDs.
  Plaintext tests reject any attempt to initialize keyring.
- `uv run --locked pytest -q tests/test_remote_review_regressions.py
  -k 'sensitive or legacy_credential or actual_scalar or unknown_backend'`:
  **4 passed, 15 deselected**
  (`target/remote-edit-rclone-regressions.log`). Unknown-backend diagnostics,
  Sensitive identifiers/private key bodies, credential URL preservation/correction
  and actual metadata scalar defaults are covered.
- `uv run --locked --no-sync pytest -q tests/test_remote_assistant.py
  tests/test_remote_native.py tests/test_remote_setup_native.py
  tests/test_phase5_boundaries.py -m 'not integration'`: **52 passed,
  14 deselected** in 173.93 seconds (`target/remote-edit-native-verified.log`).
  This includes four actual native create/edit/test/duplicate/rename/delete
  worker workflows across both languages/protection modes (historically marked
  native only), plus navigation/reversion/removal, private-question redaction,
  provider variants, optional/required fields and OAuth boundary checks.
- `uv run --locked ruff check .`, `uv run --locked ruff format --check .`,
  `uv run --locked pyright`, `uv run --locked python scripts/rclone_policy.py`,
  `uv run --locked python scripts/translations.py check` / `compile`, and
  `uv run --locked bandit -r src -ll` passed. Babel validates **420 German messages**; no new application
  strings are introduced. Bandit reports no medium/high findings (eight existing
  low findings). `git diff --check` passes.

The uv sandbox cache denied access on separate formatting/native-check attempts;
the affected commands were rerun with approved normal access. Failed/interrupted
runner attempts are not counted as passing checks.

The full suite/coverage gate, dependency audit and fresh Onedir package have not
been rerun for this focused correction. Native assertions do not establish
NVDA/JAWS speech, physical-keyboard, scaling or high-contrast acceptance. Previous
phase/package evidence remains historical and is not counted as this fix's result.

## Manual follow-up

Repeat Ctrl+E in English/German with disposable WebDAV/SFTP/FTP definitions and
both protection modes. NVDA must announce existing server/user values in ordinary
labelled edits without password state; password/token/key bodies remain private.
Back/Next retains values, Cancel saves nothing, unchanged Save preserves settings,
and deliberate edits persist without replacing saved secrets. Review/Details must
not repeat raw values. Repeat on a fresh packaged build and record JAWS when
available. The corrected Phase 4 accessibility procedure covers the same checks.
