# Backend-name display correction

Date: 2026-10-15. Focused correction of audit finding A3. Phase boundaries,
rclone-owned backend option semantics and existing manual acceptance are unchanged.

## Corrected behavior

The native Configuration list now preserves public backend names containing
spaces, including the selected rclone's `google cloud storage`. Configuration
metadata, provider parsing and config-scoped remote identities use the same
bounded identifier function in `domain/remotes.py`. Identifiers remain ASCII,
start with a lowercase letter, contain only lowercase letters/digits/underscores/
spaces, and are limited to 128 characters, matching the existing provider/identity
boundaries. There is no backend allowlist or interpretation of backend options.

Control characters, URI/credential-like strings, invalid initial characters and
oversized values still cannot become backend display text. Invalid configuration
types retain the existing translated unknown-backend fallback; malformed provider
metadata still fails closed. All option values remain excluded from metadata.
No configuration bytes, protection, source binding, credentials, remote UUIDs or
database schema are changed by displaying/reloading metadata.

Main changes: `domain/remotes.py`, `infrastructure/config_rc.py`,
`provider_metadata.py`, `remote_repository.py`, and `tests/test_backend_metadata.py`.
The native list, labels, focus behavior and English/German messages are retained;
no new gettext strings or catalog edits are needed. The correct backend value is
available to the existing native list and its accessibility interface.

## Verification

The working tree was clean before this change. Tests use disposable files and
unique test credential namespaces. Actual provider discovery/config readback uses
the selected external rclone 1.75.2; no cloud login or backend listing is required.

- Before the fix, `uv run --locked pytest -q tests/test_backend_metadata.py -k identifier`
  produced **3 failures, 13 passes and 8 deselections**: both spaced names and a
  valid 128-character identifier were incorrectly discarded by metadata.
- The new tests cover 16 accepted/hostile identifier cases, six real source/
  protection combinations with native English/German rendering, and two localized
  invalid-backend fallback cases. Native checks verify actual list values, no
  option-secret display, unchanged original file bytes/protection/path/config ID
  and stable remote UUIDs after reload. Plaintext cases reject any keyring access.
- `uv run --locked pytest -q tests/test_backend_metadata.py tests/test_config_rc_validation.py tests/test_remote_models.py tests/test_remote_repository.py tests/test_remote_review_regressions.py`:
  **128 passed in 156.63s**. This includes all 24 new regression cases and
  neighboring malformed RC/provider, existing identity/migration, secret/redaction
  and stale/candidate-input checks.
- `uv run --locked python scripts/package.py --smoke --output-dir dist/backend-metadata-2026-10-15`:
  passed with a fresh 1,964-file Onedir package, two English/German startup probes,
  three catalog-recovery starts, four plaintext and four encrypted config starts,
  password-helper rejection/cross-identity checks, and four metadata/identity
  restart probes. External rclone and WinFsp remain excluded from the payload.
  The executable is `dist/backend-metadata-2026-10-15/btClone/btClone.exe`;
  distribute its entire directory, including `_internal`. The packaged backend
  display itself still needs manual screen-reader acceptance.
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .`
  passed (225 formatted files in the final check). `uv run --locked pyright`
  reported zero errors/warnings; `uv run --locked python scripts/rclone_policy.py`
  and Babel `scripts/translations.py check` / `compile` passed (420 messages).
- Bandit: zero medium/high findings and eight existing low hints. Dependency
  audit: no known vulnerabilities; only the editable project is skipped as
  documented. No lockfile/dependency change was made.

Logs: `target/backend-metadata-red-2026-10-15.log`,
`target/backend-metadata-focused-2026-10-15.log`,
`target/backend-metadata-bandit-2026-10-15.log`,
`target/backend-metadata-dependencies-2026-10-15.log` and
`target/backend-metadata-package-2026-10-15.log`.
Package evidence: `dist/backend-metadata-2026-10-15/package-evidence.json` and
`target/phase3-package-c002a1f1-b330-4f82-a642-32db21dd5c7a/package-config-evidence.json`.

## Acceptance limits

The full repository test/coverage gate was not rerun for this focused display
correction. The earlier 937-test full-gate evidence belongs to the preceding
option-authority change, not this fix; no fresh overall/per-module coverage claim
is made here. Physical-keyboard/NVDA/JAWS, high contrast/scaling, fresh-login/
other-account/clean-machine and previously deferred disposable installer gates
were not performed. Native automation does not replace those manual checks.
Phase 5 manual/live-account acceptance remains pending; Phases 6–10 remain unstarted.
No commit, push, tag, release, driver installation or hosted automation was created.
