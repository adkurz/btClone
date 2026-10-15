# Rclone option authority and Crypt consent

Date: 2026-10-15. Scope: the user's clarification that rclone owns backend
configuration semantics and btClone manages those settings through authenticated
HTTP RC. This supersedes the blanket Crypt restrictions in
[the earlier A2 correction](CRYPT_BOOLEAN_VALIDATION.md); that report's commands
and measurements remain historical evidence, not current option policy.

## Behavior and boundaries

Rclone interprets backend values and reports backend errors. btClone no longer
forbids `no_data_encryption` or `pass_bad_blocks`, parses their imported Boolean
values, maintains independent Crypt filename/encoding allowlists, or decides
whether FTP's two TLS modes are a valid combination. Native form types, choices
and required fields still follow the selected binary's provider metadata.

Existing Crypt definitions remain readable, testable and editable with their
original option spellings. Stored noncanonical Boolean values such as `t` are
shown and retained exactly in the native choice control; choosing a replacement
uses the normal metadata-driven form. Unknown or malformed imported values are
not silently converted to false. Rclone may accept a value when storing a config
and reject it only when opening the backend. A successful RC config update is
therefore not proof that a connection works. Real operation errors retain the
existing typed, sanitized reporting; raw provider responses and secrets remain
excluded from ordinary messages.

Creating Crypt or changing its keys/path/filename options, `no_data_encryption`
or `pass_bad_blocks` requires explicit acknowledgement. The existing native
confirmation now explains unencrypted content, damaged-data acceptance, loss of
access and unchanged existing files. Declining stops before preparation; accepting
prepares the private candidate, and explicit Save publishes it. The acknowledgement
is kept only in the owned in-memory setup. Before publication, actual candidate
risk-field changes are checked again for acknowledgement. An unexpected risk
change without consent abandons the candidate and preserves the live file.

Unrelated edits can retain existing options without new backend-policy bans.
Changing a protection option does not convert existing cloud files. The remote
table now says `Crypt (see settings)` rather than implying that every Crypt
definition encrypts content. English/German warning, help and table text agree.
The table column accommodates the longer label; native labels, role/value,
keyboard navigation, focus restoration, worker boundaries and explicit Save are
retained. There are no new controls or additional confirmation dialogs.

Authenticated loopback RC, secret transport/redaction, existing certificate/SSH
trust and external-command boundaries, dependency/reference checks, chosen
config identity/path/protection, private same-mode candidates/backups, external
writer detection and recoverable commit remain enforced. This is a focused
Phase 5 refinement; A1 remains resolved and Phases 6–10 are not implemented.
A3 was still open during this run and was subsequently corrected in the
[backend-name display fix](BACKEND_METADATA_VALIDATION.md), without changing
the option-authority behavior verified here.

## Verification

`uv run --locked pytest -q tests/test_remote_boolean_policy.py tests/test_phase5_boundaries.py`
passed **77 tests in 0.38s**. Tests now distinguish rclone-owned semantics from
btClone-owned trust boundaries; invalid trust flags and unsafe authorization
endpoints still fail. Ruff and strict Pyright passed; all **420** German messages
were validated and compiled, including six revised translations.

`uv run --locked pytest -q tests/test_crypt_consent_native.py` passed **six tests
in 33.49s**. The first run passed both real English/German warning workflows but
failed four control tests because their fixture supplied the kind as help text.
The fixture now uses `kind="bool"`; the actual native-choice assertions are
unchanged. Evidence: `target/rclone-authority-native-final.log`.

`uv run --locked pytest -q tests/test_rclone_backend_authority.py tests/test_remote_models.py`
passed **72 tests in 18.08s**, including real rclone FTP option processing in both
config protection modes. The manager permits the config update; the actual
`operations/list` returns rclone's sanitized failure for conflicting TLS modes,
and the source file/protection remain unchanged. Evidence:
`target/rclone-authority-ftp-models.log`.

Real-rclone tests cover all source/protection combinations, imported options,
unchanged keys/unknown fields/source modes, actual explicitly selected plaintext
and encrypted output, required consent, candidate rechecks, provider continuation
and sanitized malformed-value failures originating from rclone. Native tests cover
English/German warning decline/accept/Save and exact stored-value presentation.
The full locked gate and fresh package results are recorded below.

The initial real Crypt module run passed **11 cases in 428.18s** and exposed an
incorrect assumption in the added continuation test about automatically supplied
answers and the advanced-edit loop. The corrected continuation case passed
separately in **15.40s**, without changing the assertions that both actual risk
questions are answered and both fields are saved as true. Together with the
77 unit, 72 FTP/model and 6 native cases above, **167 distinct focused cases
passed**. Evidence: `target/rclone-authority-integration.log` and
`target/rclone-authority-continuation-final.log`. The full gate reruns all cases
together against the final source and test fixture.

The continuation experiment follows the selected rclone 1.75.2
[backend state machine](https://github.com/rclone/rclone/blob/v1.75.2/fs/backend_config.go):
supplied parameters can answer questions automatically; advanced questions are
entered explicitly, and a subsequent advanced-edit prompt can start another round.
The test leaves risk fields out of the initial parameters, answers the real
provider questions, and declines another advanced round. The option definitions
come from the versioned [Crypt backend](https://github.com/rclone/rclone/blob/v1.75.2/backend/crypt/crypt.go).

The native link case was checked separately with
`uv run --locked pytest -q -rs tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change`:
one skip in 0.78s, Windows error 1314 (native symlink privilege unavailable).
Evidence: `target/rclone-authority-native-skip.log`. This remains an unverified
host-dependent gate, not a pass.

`uv run --locked python scripts/check.py` passed (exit 0): **937 passed, one
native privilege skip in 3,667.82s (1:01:07)**. Coverage is **5,771/6,198 (93.11%)**;
every enforced non-UI module threshold (at least 95%) and the full production
inventory passed. The changed `remote_crypt.py` has 13/13 statements covered and
`remote_safety.py` 55/55 (both 100%); `remotes.py` has 205/208 (98.56%). Ruff lint
and format (223 files), strict Pyright (zero errors/warnings), rclone policy,
all 420 catalog messages and compilation passed. Bandit reported zero medium/high
findings (eight existing low hints); dependency audit found no known vulnerabilities.
No coverage exclusions, suppressed findings or reduced thresholds were added.

Evidence: `target/rclone-authority-check.log`, its exit marker,
`target/coverage.json` and `coverage.xml`. The full run includes the final corrected
continuation and native fixtures; the earlier focused failures are not treated
as successful runs.

`uv run --locked python scripts/package.py --smoke --output-dir dist/rclone-authority-2026-10-15`
passed (exit 0). The fresh PyInstaller Onedir contains **1,964 files**, a complete
`_internal` and no bundled rclone/WinFsp. Two language starts, three damaged-catalog
recovery starts, four plaintext and four encrypted configuration starts,
password-helper rejection/cross-identity checks, four remote metadata probes and
four identity restart checks passed against external rclone 1.75.2. These are
automated development-machine startup/configuration checks; the packaged build's
Crypt warning/option workflow has not been manually accepted.

Evidence: `target/rclone-authority-package.log`, its exit marker,
`dist/rclone-authority-2026-10-15/package-evidence.json` and
`target/phase3-package-bbff099f-5ec1-4638-a064-fa98e789f09b/package-config-evidence.json`.

`uv lock --check`, `git diff --check` and
`uv run --locked python scripts/package.py --check-only dist/rclone-authority-2026-10-15/btClone`
passed; the latter confirmed 1,964 delivery files. All 111 local Markdown file
references in the affected documentation resolve (file checks, not external URLs
or section anchors).

Manual physical-keyboard NVDA/JAWS, scaling/high contrast, live OAuth provider
login/refresh, fresh login and disposable clean-machine acceptance are not
established by these automated tests. **Phase 5 remains Implementation complete
— acceptance pending.**
