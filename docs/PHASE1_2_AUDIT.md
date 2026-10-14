# Phase 1 and Phase 2 audit

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Historical audit snapshot. The catalog defect is now fixed, accessibility was
accepted by the user, and disposable Windows integration was explicitly deferred.
The current decision and evidence are in [PHASE1_2_COMPLETION.md](PHASE1_2_COMPLETION.md).

Date: 2026-10-13. Scope: the first two phases of the current ten-phase
`IMPLEMENTATION_PLAN.md`, including applicable discovery, installation,
localization, accessibility, persistence, and packaging requirements.
The working tree was clean before this audit. Application code was not changed.

## Initial verdict (superseded by the completion report)

Neither phase fully satisfies the definition of done.

- Phase 1 has a reproduced catalog-recovery implementation defect, in addition
  to its outstanding manual acceptance gates. Its previous implementation-complete
  status needs correction.
- Phase 2's installation/service/UI paths are implemented and the current
  automated suite passes. Actual WinFsp installation, UAC, cancellation,
  rollback/restart and packaged accessibility acceptance remain unverified.
  Phase 1 is also its prerequisite and currently has an unresolved defect.

No additional confirmed Phase 2 code defect was found in the inspected paths.
This is not a claim that mocked installer outcomes prove actual installation.

## Confirmed finding: P2 — truncated German catalogs prevent English fallback

Locations: `src/btclone/infrastructure/localization.py:31-37`,
`src/btclone/main.py:65`, and `tests/test_localization.py:31-35`.

The plan requires a missing or corrupt application catalog to fall back to
English with a reviewable diagnostic. `gettext.GNUTranslations` raises
`struct.error` for an empty file, a file shorter than four bytes, or a valid
magic number followed by an incomplete header. `Translation` does not catch
this exception. Initialization therefore fails instead of setting
`catalog_failed` and continuing in English.

When the system locale resolves to German, the initial `Translation(Language.SYSTEM)`
is constructed before the startup `try` block. The error also escapes the normal
accessible startup-error handling. With an English system locale and an explicit
German preference, the later construction fails inside that block and blocks
startup instead of providing the required fallback.

The existing corruption regression uses `b"broken"`. That input has a complete
invalid magic number and raises a caught `OSError`; it does not cover truncation.

Reproduced using the locked environment, the real gettext parser and in-memory
catalog streams. Only `Path.open` was replaced; no installed resource was altered:

| Input | Observed result |
|---|---|
| Empty bytes | Unhandled `struct.error`, buffer of 4 bytes required |
| One byte | Unhandled `struct.error`, buffer of 4 bytes required |
| Little-endian MO magic plus four zero bytes | Unhandled `struct.error`, buffer of 16 bytes required |
| `b"broken"` | Expected English fallback, `catalog_failed=True` |

Required correction: handle the parser's truncation failure, retain the English
fallback/diagnostic behavior and add regressions for these inputs and startup.
The audit did not implement that correction.

## Scope assessment

| Phase requirement | Code/evidence assessment |
|---|---|
| Locked CPython 3.14/wxPython baseline, typed boundaries and quality tooling | Present; current locked checks pass |
| Real Windows paths, SQLite preferences, initial schema, revision conflicts and corruption preservation | Implemented; real disposable Windows tests pass |
| Same-user/session single-instance activation | Implemented; native and independent-process regressions pass |
| Native Dependencies, Activity, Preferences, menu/keyboard actions and selectable errors | Implemented; automated native tests pass; manual speech/keyboard acceptance pending |
| Background rclone discovery, absolute executable selection, PE/version probing and restart revalidation | Implemented; external rclone and isolated restart tests pass |
| Separate actual WinFsp runtime/version detection | Implemented and tested; explicitly does not claim mount usability |
| Babel/gettext English/German resources and persisted language choice | Implemented; 114 messages validate; truncated-catalog recovery is defective |
| Onedir package excluding external dependencies | Build path exists; retained package passes current checks; earlier language smoke is recorded |
| Reviewed installation sources, bounded downloads, hashes and archive validation | Implemented; negative-path tests pass; prior real network evidence is documented |
| Separate rclone install, exact post-install probe and explicit selection | Implemented; real extraction/probe/commit/restart and native selection tests pass with isolated discovery and cached download fixtures |
| WinFsp trust/MSI/elevation adapters, exit handling and reboot evidence | Implemented; actual trust and boot-observation tests pass; MSI outcomes use API fixtures |
| Consent/decline/cancel, real byte/stage progress, repair and uncertainty handling | Connected to real adapters; automated/native tests pass; actual external installer acceptance pending |
| Separate ownership/journal, preserved settings/installations and no PATH changes or automatic updates | Implemented; relevant negative/recovery tests pass |
| Phase boundary | No remote CRUD, mount, transfer, credential or future-feature workflows are exposed |

## Commands executed in this audit

| Command/check | Result |
|---|---|
| `uv run --locked python scripts/check.py` | Passed: Ruff lint/format, strict Pyright, catalog check/compile, pytest, Bandit and pip-audit |
| Pytest component of that gate | 163 passed, no skipped tests; 87% rounded overall line coverage; domain/application 100% |
| Catalog component | 114 German messages validated; MO compiled |
| Bandit component | No medium/high finding; three reported low-severity findings |
| pip-audit component | No known dependency vulnerabilities; editable application skipped as documented |
| `uv lock --check` | Passed |
| `uv run --locked python scripts/package.py --check-only <historical-delivery>` | Passed, 1,962 package files checked |
| SHA-256 of the historical executable | Matches `PHASE2_VALIDATION.md`: `b92f9401463149e723f827c7a2a33bba29c5c5c92b8f1e566365821fb86d3f8c` |
| Isolated malformed-catalog experiment | Confirmed the defect above; no production catalog changed |
| `git diff --check` | Passed before reporting; only audit/status documentation was changed |

The catalog experiment required normal user access after the sandbox denied uv
cache access. The successful rerun did not access production configurations or
credentials. The package was checked, not rebuilt. Its recorded two language
smoke runs and prior actual HTTPS downloads were inspected, not repeated here.

## Outstanding acceptance

- Packaged manual keyboard/NVDA checks for both phases and both languages,
  German expansion at 100/150/200% scaling and high contrast; JAWS when available.
- Disposable missing-dependency Windows runs of the packaged rclone installation
  and actual WinFsp MSI, UAC approval/rejection, license UI, cancellation,
  failure/rollback, restart-required and crash/detach reconciliation.
- Clean-machine acceptance.
- The confirmed Phase 1 catalog-recovery correction and regression evidence.

See `PHASE1_ACCESSIBILITY.md`, `PHASE2_ACCESSIBILITY.md`, the two validation
reports and ADRs 0001/0002. No driver installation, production configuration,
credential operation, cloud operation, commit or publication was performed.
