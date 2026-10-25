# Transfer configuration renewal validation — 2026-10-25

## Behavior and safety

A successful rclone dry-run remains reviewable when a fresh same-source read
proves equivalent settings for every source/destination/backup dependency.
Ordinary access-token/expiry renewal under the same refresh grant, comment-only
rewrites and unrelated remote edits are accepted. Capture only session-local keyed
MAC evidence; do not persist definitions, tokens or reusable semantic hashes.

Changed paths, accounts/grants, wrapper settings, crypt keys, configuration
identity/target/protection/access, credential references or executable revoke
review. Keep the actual dry-run exit code, counters and timestamps and record
New preview required rather than a false rclone failure. A confirmed start
revalidates again without extending review expiry. It never starts on mismatch.
Publish a changed configuration view on a rejected-start exception so the existing
bounded read-only UI recovery runs before another preview. Genuine readback,
credential and rclone errors remain failures. English/German details distinguish
successful child completion from btClone validation errors.

## Executed checks

- Unit selection for configuration readback, completion, failures, profile guards,
  mount consent and path safety: 147 passed before the final small follow-ups.
- Final quick quality gate passed: 1,851 fast tests (52.71s), plus both selected
  real changed-grant cases in managed-private plaintext/encrypted modes (2 passed,
  34.42s). Ruff lint/format, strict Pyright (zero errors/warnings), rclone policy,
  translation validation/compilation and Bandit (zero medium/high findings) passed.
  Catalog: 783 messages, no fuzzy or untranslated entries. The required
  extract/update/check/compile sequence ran. Exact final command:

  ```powershell
  uv run --locked python scripts/check.py --quick --tests 'tests/test_transfer_configuration_integration.py::test_real_config_updates_before_confirmed_start[grant-plaintext-managed_private]' 'tests/test_transfer_configuration_integration.py::test_real_config_updates_before_confirmed_start[grant-encrypted-managed_private]'
  ```
- Native completion matrix: all 12 source/protection/EN-DE cases passed in the
  initial combined selection. Two representative native cases were rerun after
  validation-result handling was consolidated.
- Corrected configuration-update matrix plus the two representative native cases
  and English/German details: 48 passed (380.75s). All three source modes and both
  protection modes cover renewal, unrelated edits and changed refresh grants.
- Existing real Copy/Move/Sync/defaults/backup/deletion-limit/cancellation/credential/
  WebDAV/Crypt selection: 26 passed initially; one legacy comment-change assertion
  failed because it still expected CONFIG_CONFLICT. That obsolete assertion also
  left its newly permitted owned test transfer active, causing a teardown error.
  The updated assertion verifies an explicit start, preserved comment bytes and
  observed cancellation. Both plaintext/encrypted cases passed on targeted rerun
  (2 passed, 25 deselected, 24.21s). The whole file was not rerun after this test-only
  correction; the remaining 25 unique cases passed in the initial run.
- Final publication follow-up: 39 focused failure/recovery cases passed. The final
  quick command also selects both real managed-private changed-grant cases to
  check blocked-view publication in both protection modes.
- `git diff --check` passed before delivery. No commit was created.

The initial new combined selection had 56 passes and two fixture failures: fresh
managed-private configurations did not contain the unrelated remote that the test
tried to update. The fixture now explicitly creates that independent remote. The
48-case rerun above passed; no production guard or assertion was weakened.

## Reproduction

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_transfer_configuration_integration.py tests/test_transfer_completion_native.py tests/test_transfers_integration.py tests/test_transfer_text.py
```

Tests use isolated configuration/state paths, disposable Windows credential
namespaces and local/WebDAV test backends. They never touch production cloud data.
A token write is performed by real rclone against local test backends; this is not
live-provider token-refresh acceptance. No fresh full coverage/dependency-audit
release gate, package rebuild, physical NVDA/JAWS, scaling/high-contrast or live
Dropbox acceptance is claimed. Phase 9 remains Implementation complete —
acceptance pending; Phase 10 is not started.
