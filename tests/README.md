# Tests

Use `uv run --locked python scripts/check.py --quick` during focused development.
Add `--tests <file-or-node-id> ...` for affected integration/native workflows.
Run `uv run --locked python scripts/check.py` for the full quality gate.
See [verification](../docs/TESTING.md) for individual commands and evidence.
Native/Windows tests use disposable local fixture directories and real processes.
Mocks/fakes are restricted to negative-path test fixtures. Tests never use
production rclone configs, credential entries or cloud accounts. Screen-reader
and clean-machine acceptance are separate from automated native tests.

## Native configuration matrices

`native_mount_helpers.MOUNT_CASES` retains all six source/protection pairs for
baseline mount/transfer workflows and configuration-specific safety regressions.
`UI_CASES` uses default-discovered plaintext and explicitly selected encrypted
configurations for source-independent draft/cancel/focus, worker polling,
Activity delivery, stopped-profile editing and concurrent-transfer consent tests.
Both use real services and English UI. Do not reduce source-change, credential,
recovery or other source/protection-dependent matrices to this UI selection.
See [scope and verification](../docs/TESTING.md#representative-native-ui-matrices--2026-11-03).

## Packaging migration coverage

`test_package.py` rejects missing Onedir/native/catalog resources, unexpected
runtime ZIP members, external payloads, linked output paths, overwrite attempts
and failed-build delivery. `test_frozen_runtime.py` exercises actual Windows DLL
search reset/native imports in an isolated process and fails closed on loader
registration/reset errors. Real build/English/German starts are separate from
these fixtures and run through `scripts/package.py --smoke`.

## Phase 2

Install tests cover TLS redirects/size/hash/cancellation, complete ZIP validation,
private journal serialization, safe fixed-leaf cleanup/held identities, existing
installation preservation, MSI outcome/reboot reconciliation and native consent/
progress/explicit selection. Read-only actual trust and isolated real rclone
installation tests require reviewed cached artifacts; prepare them as documented
in TESTING.md. API fixtures never substitute for real MSI/UAC/driver acceptance.
