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
See the [current test scope](../docs/TESTING.md#test-scope) and
[recorded verification](../docs/archive/TESTING_THROUGH_2026-11-04.md#representative-native-ui-matrices--2026-11-03).

## Packaging migration coverage

`test_package.py` rejects missing Onedir/native/catalog resources, unexpected
runtime ZIP members, external payloads, linked output paths, overwrite attempts
and failed-build delivery. `test_frozen_runtime.py` exercises actual Windows DLL
search reset/native imports in an isolated process and fails closed on loader
registration/reset errors. Real build/English/German starts are separate from
these fixtures and run through `scripts/package.py --smoke`.

## Phase 2

Current dependency tests cover discovery, validation, explicit selection,
browsing/rechecks and preservation of existing binaries and legacy journals.
`rclone_archive.py` holds the reviewed older-rclone metadata and ZIP validator
needed by real retained-write rclone-update regressions. Size/hash, complete
layout, cancellation, stream faults and exclusive writes remain covered by
`test_archive_boundaries.py`. Obtain the ZIP externally as documented in
[Testing](../docs/TESTING.md#real-integration-and-packaging); no downloader or
MSI trust helper remains in the application or development scripts.
Dependency installation, MSI/UAC/driver work and installer reconciliation are
outside product scope.
