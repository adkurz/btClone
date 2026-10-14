# Phase 1 and Phase 2 completion

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Date: 2026-10-13. Phases 1 and 2 are complete under the user's agreed acceptance
scope. Phases 3–10 remain not started. No commit, publication or driver installation
was performed.

## Acceptance decisions

The user confirmed: "Die Abnahme der Barrierefreiheit ist erfüllt, später folgen
tiefere Tests." This establishes user acceptance of Phase 1–2 accessibility.
No screen-reader version, detailed scenario log or independent agent speech
verification is inferred from that confirmation. Existing scripts remain
available for deeper regression testing.

The user separately instructed: "VErschiebe auf später, es gibt keine VM."
This explicitly defers outstanding disposable Windows integration acceptance:
actual WinFsp installation, UAC approval/denial, installer cancellation/rollback,
restart-required and crash/detach reconciliation, and clean-machine/package
installation scenarios. These are deferred checks, not successful test results.
They no longer block this agreed phase close-out. Revisit them before release;
this completion does not establish Phase 6 mount usability or Phase 8 release
acceptance. Verification and builds are performed locally by hand.

## Resolved audit finding

`infrastructure/localization.py` now handles `struct.error` from truncated MO
headers/tables and `LookupError` from invalid catalog character sets. Parsing
failure retains the initial English catalog, sets the diagnostic flag and
leaves damaged bytes untouched. No broad exception suppression was added.

Regressions cover invalid magic, empty/one-byte files, incomplete headers,
missing tables and a structurally valid catalog with an unknown character set.
Four real independent-process startup runs cover empty/truncated files with
German system-locale selection and explicit German selection on an English
system locale. They verify an actual English Preferences page, one durable
catalog diagnostic, completed dependency discovery, normal shutdown, untouched
catalog bytes and no keyring import.

`scripts/package.py --smoke` also exercises empty, truncated and missing German
catalogs in its fresh standalone build. It requires a catalog diagnostic,
completed discovery and no startup error. A `finally` block restores the original
catalog; failed gates retain `build.incomplete`. Previous builds and source
catalogs are untouched. Success/failure resource-restoration tests cover this
build boundary.

Existing dependency, trust, ownership, cancellation and uncertainty safety remain
intact. The application contains no external rclone/WinFsp payload, does not
access production configurations/credentials and does not silently install/update
dependencies or alter PATH. No new user-facing strings were introduced; the
existing 114-message German catalog remains complete. The corrected recovery
preserves usable English UI and reviewable translated Activity diagnostics.

## Verification

| Command | Observed result |
|---|---|
| `uv run --locked pytest -q tests/test_localization.py tests/test_entrypoint.py` | 21 passed before packaging-restoration regressions were added |
| `uv run --locked python scripts/check.py` | Ruff lint/format, strict Pyright, Babel check/compile, 174 tests, Bandit and pip-audit passed |
| Full pytest result | 174 passed, no skipped tests; 87% rounded overall coverage; domain/application/localization 100% |
| Localization validation | 114 complete German messages, no extraction/placeholder/fuzzy error |
| Security gates | No medium/high Bandit finding; three reviewed low findings; no known dependency vulnerabilities |
| `uv run --locked python scripts/package.py --smoke --output-dir dist/phase1-2-complete` | Fresh Onedir build passed resource/payload gates, two real language starts and three catalog-recovery starts |
| `uv lock --check` | Passed; exact lock unchanged |
| `uv build --no-sources` | Source distribution and wheel built successfully; wheel rebuilt from sdist |
| `uv run --locked python scripts/package.py --check-only <historical-delivery>` | Passed, 1,962 files; no incomplete marker |
| Locked Python wheel/archive/resource inspection | German MO matches source and restored standalone resource; wheel has no executable/MSI/database/config payload; executable archive confirms Onedir and excludes test modules |
| `git diff --check` | Passed; source/build/tests/documentation diff reviewed, existing audit changes preserved |

The final read-only package/resource checks needed normal user access after the
sandbox denied uv cache writes. Their authorized reruns passed; this was a host
boundary, not a product failure.

The new standalone executable is
`<historical-delivery>.exe`. Keep its whole directory.
Its SHA-256 is `5308eb59f59fc5e8dff631476dcec98f43e45b08317b2ea934ab124cd3e6283c`.
`dist/phase1-2-complete/package-evidence.json` reports 1,962 checked package files,
`smoke_runs=2` and `catalog_recovery_smoke_runs=3`. The artifact is unsigned
development output; no 1.0 release acceptance is claimed.

## Previous evidence

[PHASE1_2_AUDIT.md](PHASE1_2_AUDIT.md) preserves the original audit observations.
[PHASE1_VALIDATION.md](PHASE1_VALIDATION.md) and
[PHASE2_VALIDATION.md](PHASE2_VALIDATION.md) preserve earlier native/network/
installation evidence. Source tests include real Windows state, actual external
rclone/WinFsp detection, native controls and isolated rclone installation;
mocked MSI exits are fixtures, not driver acceptance.
