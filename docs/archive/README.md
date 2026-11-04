# Historical project and verification records

The documentation was separated into current instructions and historical records
on 2026-11-04. Start with [project status](../PHASE_STATUS.md) and
[verification instructions](../TESTING.md) for current work.

| Snapshot | Contents |
|---|---|
| [Phase status through 2026-11-04](PHASE_STATUS_THROUGH_2026-11-04.md) | Complete former phase/fix register, acceptance decisions and recorded limitations |
| [Verification through 2026-11-04](TESTING_THROUGH_2026-11-04.md) | Complete former command/result history, workflow investigations and evidence paths |

The snapshots retain their original sections and recorded outcomes; relative
links were adjusted for relocation. Existing links to individual historical
sections now point directly to these snapshots. Earlier tool versions, commands,
pending statements and build paths describe their dated scope. Archiving does
not rerun tests, certify a new build or alter the user's later acceptance.
The existing phase-specific validation reports remain at their original paths.

## Dated reports

- [2026-11-04: Small repository leftovers](2026-11-04-repository-housekeeping.md)
- [2026-11-04: Retire the phase validator](2026-11-04-retire-phase-validator.md)
- [Rclone compatibility registry through 2026-11-04](rclone-compatibility-through-2026-11-04.json)
  preserves the retired machine-readable claims as a historical snapshot only.
- [2026-11-04: Phase and build acceptance](2026-11-04-phase-build-acceptance.md)
- [2026-11-04: Remove installation compatibility](2026-11-04-remove-installation-compatibility.md)
- [2026-11-04: Read-only installation journal](2026-11-04-readonly-installation-journal.md)
- [2026-11-04: Installer tooling cleanup](2026-11-04-installer-tooling-cleanup.md)
- [2026-11-04: Documentation reorganization](2026-11-04-documentation-reorganization.md)

## Recording new evidence

For future fixes, put detailed results in a separate report named
`YYYY-MM-DD-topic.md` in this directory, and link it from `CHANGELOG.md` and any
affected documentation. Record the source revision, actual commands, results,
artifact/evidence paths and unrun checks. Do not append new outcomes to the frozen
snapshots or turn the current status and verification guides into activity logs.
