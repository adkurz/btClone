# Phase 3 implementation and validation

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

User close-out (2026-10-13): live tests and NVDA behavior were accepted.
The retained detailed results/checklists below do not turn unrecorded manual
JAWS/scaling/clean-machine checks into passed tests. New Phase 4 acceptance is
recorded [separately](PHASE4_ACCESSIBILITY.md).

Date: 2026-10-13. Status: **Implementation complete — acceptance pending**.
Phase 4–10 work is not included. No changes have been committed or published.

## Working outcome

Tools > Configuration provides actual rclone-led default discovery, native explicit
selection, direct existing plaintext/encrypted use, optional private creation/import,
reload, mode-aware backups/exports/restores, encryption enable/removal/rotation,
explicit missing-file/password recovery, backup retention and unused-generation
retirement. Existing passwords and source bytes/permissions remain unchanged on
opening. Only remote names/backend types reach widgets. Plaintext paths need no
vault/helper, including when credential services are unavailable.

Source/protection/access/readiness are separate typed state; UUIDs and approved
location snapshots persist independently from preferences. Application services
coordinate real adapters through the existing serialized worker. Native controls
have persistent labels, selectable details and masked ordinary password fields.
All application messages have validated German translations; upstream backend
identifiers remain locale-independent.

Important files: `domain/configuration.py`; `application/configurations.py`,
`config_transactions.py`, `config_commit.py`, `config_serialization.py`;
`infrastructure/config_*.py`, `credentials.py`, `process_tree.py`;
`password_helper.py`, `config_verification.py`; `ui/config_*.py`; `main.py`;
`scripts/verify_config_package.py`, `package.py`; `tests/test_config*.py`;
German POT/PO and compiled package catalog. See [architecture](ARCHITECTURE.md)
and [ADR 0003](adr/0003-configurations-and-recovery.md).

## Environment and commands

Windows x64 development host; locked CPython 3.14.7, wxPython 4.3.1,
keyring 25.7.0, PyInstaller 6.22.3. Final external rclone probe/package evidence:
1.75.2 (the installation directory name still contains 1.75.1; the actual version
output is authoritative). Versioned 1.75.1 APIs were checked during development.
The [compatibility registry](../compatibility/README.md) records 1.75.2 as the
lowest complete proven Phase 3 baseline, separately from 1.75.1 dependency-only
evidence. This is not an upstream introduction version or runtime cutoff;
selected executables and operation/protection prerequisites remain validated.
WinFsp is not used by
these configuration workflows. No production configurations/cloud accounts or
production credential namespaces are test fixtures. Vault entries use unique
`btClone-test-*` services and are deleted individually after verification.

```powershell
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke --output-dir "dist/phase3-validated ü"
git diff --check
```

The locked gate runs Ruff lint/format, strict Pyright, Babel drift/placeholder/
missing/fuzzy/plural validation and compilation, pytest with coverage, Bandit
medium/high scanning and pip-audit. Logs: `target/phase3-acceptance-quality.log` and
`target/phase3-delivery-package.log`; raw files are local ignored evidence.

Original implementation gate: **269 passed, 1 skipped in 316.38 seconds**; Ruff lint/format passed,
Pyright 0 errors/warnings, 246 German messages validated/compiled, Bandit 6 low
and 0 medium/high severity findings, pip-audit no known dependency vulnerabilities.
`git diff --check` passed. Coverage: **3415/3999 lines = 85.40% overall**;
all domain modules 100%, credentials 96.23%, password helper 98.15%, configuration
repository 96.05%. At that historical run the 95% safety-module target was **not fully met**: config-file
adapter 94.17%, RC 91.85%, process Job adapter 86.08%, binding service 86.81%,
commit coordinator 89.77% and transactions 90.95%. These remaining fault branches
were explicit coverage debt, not successful acceptance evidence. The subsequent
[coverage follow-up](SECURITY_COVERAGE_VALIDATION.md) closes this debt with a fresh
464-pass/1-skip full gate: **3766/4071 lines = 92.51% overall**, domain 100% and
every non-UI module at least 95%. It includes the previously unmeasured native
trust adapter and adds strict inventory/per-module threshold enforcement.
Behavioral tests and actual package checks are not substituted for that metric.

The earlier helper/copy regression run passed 18 tests. Credential lifecycle
checks passed 24 tests with the same one native-link skip; the final full gate
includes both sets and the latest application-owned lease coordination.

## Real integration matrix

| Area | Verified behavior |
|---|---|
| Source discovery | Selected real CLI as oracle; default/portable/XDG/profile context; absolute/relative/absent/present-empty `RCLONE_CONFIG`; NUL/memory-only rejected; explicit precedence; default change paused with new discovered path; legacy private adoption |
| Direct use | Same external path, UUID, unchanged bytes on acceptance/restart; explicit/default sources; unknown options/token/crypt fields retained; real external edits reloaded; source/name isolation |
| Protection | Actual rclone encryption, rotation without plaintext intermediate, removal; all four import/export source/target combinations; restore same/different modes; unavailable vault does not block plaintext |
| Credentials | Real generic WinVaultKeyring entries, Persist=2, fixed username; immutable verified generations; missing/wrong/deleted recovery; failed store/read/delete; foreign-username collision preserved |
| Helper | Registered-reference checks, actual Win32 pipe UTF-8 output, rotation signal, file-stdout refusal; no secret diagnostics; source and windowed package; deleted/unregistered entries fail without output |
| RC/processes | Authenticated real loopback JSON reads/writes; unauthenticated 401; route/JSON/size bounds; no backend secrets in argv; held executable changes refused; owned suspended child Job and descendant cleanup |
| Files/recovery | Real DACLs, read-only/sharing checks, hardlinks/devices/size rejected; changed defaults/context; source-mode backup; full-disk/partial-write/conflict/cancel injection; durable intent/candidates retained; exact-byte reconciliation; explicit restore preserves unknown current bytes; missing file not recreated as empty |
| Backup authority | Canonical UUID-derived private path/hash/mode/metadata validation; forged metadata cannot delete external file; last encrypted backup retains old generation; stale metadata fails closed |
| Credential coordination | Application-owned retirement and backup password registration hold the configuration identity lease through validation/metadata ownership; concurrent source adoption blocks retirement and preserves the entry |
| Native UI | Real wx loop/worker, English/German direct selection, private create/export, encrypt/rotate/remove, backup restore and missing-file restore; password masking, labels/focus/selectable details; only native user choices are injected |

Leak scans exempt individually identified authorized plaintext live/export/backup
artifacts, verifying new private permissions. No broad backup-directory exemption.
Passwords/backend fixture secrets are absent from metadata, logs and ordinary UI.
Ordinary process output is bounded and never interpolated into errors.

## Packaging and findings

The fresh Onedir package includes the compiled German catalog, explicit Windows
keyring adapter, pywin32/timezone runtime, license notices, build manifest and
labeled build-environment SBOM. Neither rclone nor WinFsp is bundled. Deploy the
whole `<historical-delivery>` directory. It is unsigned development
output, not an accepted 1.0 release.

Final `dist/phase3-validated ü/package-evidence.json`: 1962 validated files,
`smoke_runs=2`, `catalog_recovery_smoke_runs=3`. No `build.incomplete` remains.
Configuration evidence:
`target/phase3-package-dcc1fe5d-3811-43b3-8c74-824419df40ff/package-config-evidence.json`;
external rclone 1.75.2, `plaintext_starts=4`, `encrypted_starts=4`,
`helper_rejection=true`, `helper_cross_identity=true`.

Smoke includes two standard language starts, three damaged/missing-catalog starts,
and four plaintext plus four encrypted configuration GUI starts across both
languages/restarts. A real no-GUI readiness probe confirms cold plaintext without
keyring. The windowed helper emits the exact test password to its private pipe and
rejects the deleted credential. Package leak scans retain evidence and remove only
this run's own test vault entries.

The helper carries separate old/new configuration UUIDs as well as generations.
This supports an encrypted private import with an explicitly different password
and a new logical identity. Its regression verifies actual target decryption,
failure with the old password and unchanged source bytes; the windowed package
separately proves cross-identity delivery under rclone's password-change signal.
Earlier `phase3-final`/`phase3-ready` builds precede this correction and are
superseded snapshots, not the final deliverable.

Earlier attempts retain `build.incomplete`: the first revealed missing dynamic
`win32timezone`; another found a stale preferences revision in the smoke harness.
The runtime correctly refused that stale save. The dependency and harness were
corrected; fresh output, not deleting the failure marker, establishes delivery.

Bandit low findings are reviewed: subprocess import/list execution with validated
absolute binaries and `shell=False`, plus htpasswd SHA-1 required by rclone's
authentication file format for a random 256-bit token (`usedforsecurity=False`).
SHA-1 here does not validate downloads or password generations. No medium/high
finding is accepted. Dependency audit results are reported from the actual gate.

## Acceptance and practical limits

Unrun: packaged physical-keyboard NVDA/JAWS, 150/200% scaling/high contrast, fresh
same-user Windows login, other-account and disposable clean-machine tests. Native
symlink creation lacked the required host privilege and is a skipped test, not
positive link evidence. See [manual procedure](PHASE3_ACCESSIBILITY.md).
Native screenshots `target/phase3-ui-en.png` / `phase3-ui-de.png` were inspected
at ordinary development-host scaling; they do not prove screen-reader acceptance.

Independent writers/readers must stop during an explicitly confirmed shared-file
mutation. Manager locks do not govern them. Held writes preserve existing ACL/link
semantics but are not atomic across crashes/readers; backup/journal recovery is
explicit and never rolls back stale bytes automatically. `RCLONE_CONFIG_DIR`
private imports are deferred rather than changing references. Configuration
encryption does not alter cloud crypt keys or securely erase prior plaintext copies.
History/bounds exhaustion blocks further mutation for evidence-led maintenance.

The plan's coverage targets are metrics, separate from behavioral integration
evidence. The security coverage follow-up meets and enforces them. Manual
acceptance remains pending even when automatic checks pass.

Subsequent compatibility correction: the version-specific registry, local
validator and fresh policy-bearing package are verified in
[COMPATIBILITY_VALIDATION.md](COMPATIBILITY_VALIDATION.md). This extends delivery
evidence without changing the phase's pending acceptance at that time. The later
security follow-up closes coverage; the manual gates remain open.
