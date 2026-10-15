# Crypt boolean safety correction

**Historical policy, superseded:** the user subsequently clarified that rclone
owns backend option semantics. The former Crypt/FTP restrictions below are replaced
with rclone-owned evaluation and explicit Crypt risk acknowledgement. See
[current behavior and evidence](RCLONE_OPTION_AUTHORITY_VALIDATION.md). Original
measurements below remain the results of that earlier implementation.

Date: 2026-10-15. Scope: audit finding A2. No later phase is implemented.
Finding A1 is already resolved; provider-name display finding A3 remains open.

## Behavior and implementation

The safety policy now reads booleans exactly as rclone does: `1`, `t`, `T`,
`TRUE`, `true` and `True` are true; `0`, `f`, `F`, `FALSE`, `false` and `False`
are false. Missing and empty values retain the false default of the policy
flags. Other spellings are rejected with the existing `REMOTE_INPUT` error,
without exposing the value. No whitespace stripping or general case folding
changes an invalid value into a valid one.

This contract follows the selected rclone 1.75.2
[configuration parser](https://github.com/rclone/rclone/blob/v1.75.2/fs/config/configstruct/configstruct.go),
which uses Go's [strconv.ParseBool](https://pkg.go.dev/strconv#ParseBool) and treats
empty input as unset. In the actual
[Crypt implementation](https://github.com/rclone/rclone/blob/v1.75.2/backend/crypt/crypt.go),
`no_data_encryption` bypasses content encryption. Application policy rejects
every true spelling for that flag and `pass_bad_blocks`.

The shared private parser in `application/remote_safety.py` also protects the
existing certificate/host-validation and interactive-password policy flags, and
checks both FTP TLS modes before enforcing their mutual exclusion. Existing
canonical UI input validation remains unchanged. The same safety function is
used before editing an imported definition, answering setup questions, publishing
a candidate, and testing each node in the selected dependency path.

No configuration is automatically rewritten. Users can explicitly replace unsafe
flags with supported false values through the existing editor. Source paths,
protection mode, Crypt keys, unrelated definitions and unknown fields are preserved.
No widget, focus, error text or English/German catalog changes are required;
the existing native selectable localized error remains in use.

## Regression evidence

The new focused `test_crypt_true_spellings_are_rejected[t]` first failed against
the original implementation: `DID NOT RAISE OperationError` (one failure in
0.34s). The unchanged test passes after the production correction.
Log: `target/crypt-boolean-red.log`.

`tests/test_remote_boolean_policy.py` covers all accepted true/false spellings,
missing/empty flags, malformed values, non-disclosure, the other security flags,
and both FTP TLS fields including malformed input paired with false.

`tests/test_crypt_boolean_safety.py` uses actual external rclone, disposable files
and isolated credential namespaces. It covers imported short-true and malformed
values for both Crypt flags across all three sources and both protection modes;
direct and nested tests must fail before listing/snapshot creation, and unrelated
edits before candidate mutation/backup. It verifies unchanged source bytes and
mode, cleaned pending state, retained keys/unknown fields, and usable imported
short-false values with actual encrypted bytes and a content round trip. Injected
candidate values are rejected at publication in both protection modes. A separate
test deliberately bypasses application policy on disposable data to compare
every accepted spelling with real rclone output and reject a malformed value.
Plaintext fixtures prohibit credential-store access.

## Verification status

`uv run --locked pytest -q tests/test_remote_boolean_policy.py tests/test_remote_safety.py`
passed: **58 tests in 49.94s**. Ruff lint and strict Pyright passed (zero errors
or warnings).

`uv run --locked pytest -q tests/test_crypt_boolean_safety.py` passed the initial
eight imported/candidate cases in **422.39s (7:02)**; log:
`target/crypt-boolean-integration.log`. The later-added parser oracle passed
separately with
`uv run --locked pytest -q tests/test_crypt_boolean_safety.py::test_rclone_effective_boolean_spellings_against_real_crypt_content`:
**one test in 25.15s**; log: `target/crypt-boolean-oracle.log`. The full gate
includes all nine integration cases and all new policy tests together.

`uv run --locked python scripts/check.py` passed (exit 0): **929 passed, one
native privilege skip in 3,530.10s (58:50)**. Coverage is **5,778/6,202 (93.16%)**;
all enforced per-module thresholds and the complete production inventory passed.
The changed `remote_safety.py` has **61/61 statements covered (100%)**. Ruff lint
and format (220 files), strict Pyright (zero errors/warnings), rclone policy,
all 420 catalog messages and their compilation passed. Bandit reported zero
medium/high issues (eight existing low hints); dependency audit found no known
vulnerabilities. Evidence: `target/crypt-boolean-check.log`, its exit marker,
`target/coverage.json` and `coverage.xml`.

`uv run --locked python scripts/package.py --smoke --output-dir dist/crypt-boolean-2026-10-15`
passed (exit 0). The fresh PyInstaller Onedir contains **1,964 files**, a complete
`_internal`, and no bundled rclone/WinFsp. Two language starts, three damaged-catalog
recovery starts, four plaintext and four encrypted configuration starts,
password-helper rejection/cross-identity checks, four remote metadata probes and
four identity restarts passed against external rclone 1.75.2. These are automated
development-machine checks, not a packaged unsafe-Crypt connection test or manual
release acceptance.

Evidence: `target/crypt-boolean-package.log`, its exit marker,
`dist/crypt-boolean-2026-10-15/package-evidence.json` and
`target/phase3-package-b17a1c6b-a44d-4097-9703-3c300275c414/package-config-evidence.json`.

The native link case was checked separately with
`uv run --locked pytest -q -rs tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change`:
one skip in 0.71s, Windows error 1314 (native symlink creation privilege unavailable).
Log: `target/crypt-boolean-native-skip.log`. This host limitation is not a pass.

`uv lock --check`, `git diff --check` and
`uv run --locked python scripts/package.py --check-only dist/crypt-boolean-2026-10-15/btClone`
passed; the latter confirmed 1,964 delivery files. All 103 local Markdown file
references in the affected documentation resolve (file checks, not external URLs
or section anchors).

Fresh physical-keyboard NVDA/JAWS, scaling/high contrast, live OAuth provider
login/refresh, fresh-login and disposable clean-machine acceptance are separate
manual gates and have not been rerun. Phase 5 acceptance remains pending.

**A2 is resolved. Phase 5 is Implementation complete — acceptance pending.**
A1 remains resolved; A3 remains open. No later phase or unrelated defect is
implemented by this correction.
