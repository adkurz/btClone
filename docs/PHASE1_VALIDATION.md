# Phase 1 validation — 2026-10-13

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Current status: **Phase 1 complete under the agreed acceptance scope**; see
[completion](PHASE1_2_COMPLETION.md) for the recovery fix and user acceptance.
The original evidence below covers Phase 1 only and predates Phase 2 and that
acceptance decision. No commit/push/tag was created.
The initial working tree was clean. Historical M0/M1 work was not present and
was not treated as implementation evidence.

The later packaging migration preserved the existing uncommitted Phase 1 work,
updated the plan/code/lock evidence paths to PyInstaller Onedir, and retained
old/failed local build artifacts. It introduced no later-phase workflows.

## Implemented

Real native Dependencies, Activity and Preferences, with menus/shortcuts,
keyboard/pointer row actions, persistent labels, selectable errors, focus
restoration and bounded background workers. SQLite preserves language and exact
validated executable metadata across restart; corrupt/foreign/future state is
preserved and rejected. Settings revisions prevent stale overwrites.

Discovery uses safe local absolute PATH entries and bounded Windows uninstall
records as hints. Explicit choices pass actual PE x64/version/identity probes and
are saved only after success. Held executable handles prevent write/delete during
the probe. Missing/broken selections do not silently switch versions. WinFsp is
checked through both registry views and its actual x64 runtime/file version;
mounting remains explicitly untested. No installer or later-feature screen exists.

Current-user/session/state-scoped Windows mutex plus restricted activation pipe
restore an existing window. Fixed messages, remote rejection, bounded I/O and
same-thread cancellation protect the activation boundary. Real restart and
independent-process activation were tested.

Babel/gettext manages 74 application-owned messages, with German MO resources,
safe English fallback, package-relative lookup and deferred language application.
Checks cover extraction drift, fuzzy/missing text, placeholders and plural rules.
Language keys, timestamps and persisted metadata remain locale independent.

Sanitized Activity stores only approved event/error codes, rotates at 256 KiB
with two backups, validates bounded history and propagates storage failures.
Version processes have bounded output/deadlines/cancellation and do not inherit
password, RC, debug or backend overrides. Ordinary startup/discovery never imports
keyring or opens/modifies rclone config files. New state uses private ACLs; existing
unsafe permissions are rejected without rewriting them.

## Environment and real external evidence

Windows x64; CPython **3.14.7**, wxPython **4.3.1**, Babel **2.18.0**, keyring
**25.7.0**, pywin32 **312**, PyInstaller **6.22.3**, contributed hooks **2026.8**.
The packager uses the prebuilt Windows x64 bootloader without MSVC. Exact remaining versions
are in `uv.lock` and the generated build manifest.

Latest stable wxPython was rechecked against [official release news](https://www.wxpython.org/news/)
and [PyPI](https://pypi.org/project/wxPython/): 4.3.1, including the CPython 3.14
Windows x64 wheel. Actual installation/native execution/build were then performed.

External **rclone 1.75.1 Windows amd64** was discovered from the existing WinGet
installation and invoked read-only for version probes. **WinFsp 2.1.25156.0** was
observed in the installed local x64 runtime. No driver was installed/loaded or
mount created. No production configuration, credential entry or cloud data was
used. This phase establishes discovery evidence for **1.75.1** only. The current
[compatibility registry](../compatibility/README.md) separately records the
Phase 3 **1.75.2** baseline; it does not retroactively extend this phase's evidence
or invent a runtime minimum/mount version or authenticity claim.

## Actual commands and outcomes

| Command | Observed result |
|---|---|
| `uv sync` / subsequent `uv sync --locked` environment | Lock/environment created; CPython 3.14.7 x64 and actual dependencies installed |
| `uv run --locked python scripts/check.py` | Completed successfully; final component outcomes below |
| `uv run --locked ruff check .` | Passed |
| `uv run --locked ruff format --check .` | Passed |
| `uv run --locked pyright` | 0 errors, 0 warnings, strict domain/application/infrastructure |
| `uv run --locked python scripts/translations.py check` and `compile` | 74 validated messages; no missing/fuzzy/placeholder error; MO compiled |
| `uv run --locked pytest -q --cov --cov-report=term-missing --cov-report=xml` | **87 passed**; **91% rounded overall line coverage**; domain/application 100% |
| `uv run --locked bandit -r src -ll` | No medium/high finding; two reviewed low subprocess hints |
| `uv run --locked pip-audit --skip-editable` | No known vulnerabilities; editable manager deliberately skipped |
| Migration build: `scripts/package.py --smoke` with a fresh explicit output directory | PyInstaller Onedir built; actual English/German starts from another cwd with spaces/Unicode state paths; no error/catalog event; external payload exclusion passed |
| `uv run --locked python scripts/package.py --check-only <historical-delivery>` | Required Onedir/native/catalog files and runtime ZIP gate passed after cleanup/move |
| `uv build --no-sources` | Source distribution and wheel built successfully; wheel rebuilt from sdist |
| Wheel resource/payload inspection | German MO present; no external executable/installer/settings payload |
| `git diff --check` | Passed; tracked and new source reviewed without staging/committing |

Tests cover real source composition with absent PATH discovery, both languages,
no keyring import, saved choices/language across restart, invalid/missing/wrong-
architecture/locked/changed executable paths, malformed PE/version output,
subprocess timeout/output limit/cancellation, SQLite corruption/future schema/
stale revisions, hardlinks/unsafe storage, registry absence/access errors, actual
WinFsp, activation/malformed pipe messages, native labels/focus/errors, bounded
queue/shutdown, catalog fallback and rejected catalog errors, log persistence/
failure and packaging rejection. Fakes are negative-path fixtures only.

Packaging regressions reject external payloads in `_internal`, extra ZIPs,
unsafe original ZIP member names, missing native/catalog resources, junctions,
existing output roots and incomplete delivery. Isolated native loader tests
confirm source runs leave DLL lookup unchanged, frozen setup resets the legacy
directory while supporting native imports, and registration/reset failures
preserve fail-closed behavior and close newly acquired handles.

The final executable's PE and embedded archive were inspected: Windows x64 GUI,
`asInvoker`/`uiAccess=false`, `_internal` Onedir option, Windows keyring backend
and Babel included, no embedded Onefile binary/data payload, no test modules,
and no null/chained/non-Windows credential alternatives. This inspection does
not call Credential Manager or prove Phase 3's password helper.

An additional isolated copy under a Unicode/spaces program path completed four
real starts (two per saved English/German preference) from another cwd with empty
PATH. A saved real external rclone 1.75.1 path was revalidated on every launch,
with persisted READY assessments/revision advances and completed discovery;
no error/catalog events occurred. No production state/config/credential was used.

Coverage remains below the aspirational 95% target in some Windows failure/IPC
modules; 91% overall exceeds the 85% target. Coverage does not replace manual
security/accessibility acceptance, and remaining rare OS error branches are not
represented as exercised. Bandit B404/B603 are reviewed: the subprocess import
and launch are intentional, using a validated absolute local PE, held handle,
argument list, `shell=False`, scoped environment and owned-child cancellation.
No security check/test was disabled to hide a failure.

During implementation, tests exposed a connection leak on failed SQLite PRAGMA
setup and a missing pywin32-error mapping for busy executables; both were fixed
and regressed. An early native test harness lacked a real wx event loop; the
corrected tests use one. An early sdist omitted the generated MO; explicit sdist/
wheel resource inclusion fixed the wheel-from-sdist build. Final outcomes above
refer to the corrected implementation, not those intermediate failures.

## Artifact and local logs

- `<historical-delivery>.exe`, with its complete directory.
- `build-manifest.json`, `build-environment-sbom.json`, `THIRD_PARTY_NOTICES.txt`
  inside that directory. The SBOM explicitly includes the build environment's
  quality tools and is not advertised as a minimal shipped-module SBOM.
- Ignored local migration evidence: `target/packaging-check.log`,
  `target/packaging-build.log`, `target/packaging-runtime-evidence.json`,
  `target/verify-package-runtime.py`, `target/packaging-wheel.log`,
  `dist/phase1/package-evidence.json`, and `coverage.xml`.
- At the user's explicit cleanup request, the latest verified package was moved
  to the tool-independent path above. Older output directories, failed trials,
  intermediate build directories and relocation-test copies were removed.
  Historical migration logs retain their original invocation paths; those
  output directories no longer exist. The retained runtime evidence records
  the successful earlier relocation tests; their disposable state was removed.
  The default build now uses `dist/phase1` and temporary work uses
  `target/package-<id>`. Repeat builds require another fresh `--output-dir`.
- Cleanup validation: the moved executable's SHA-256 is unchanged; Ruff lint/
  format and `pytest -q tests/test_package.py` passed (**23 tests**); the
  `--check-only` command above found 1,921 package files. Two additional real
  English/German starts at the neutral path completed discovery without
  error/catalog events, using isolated state. Evidence:
  `target/package-path-evidence.json`. The artifact was retained/moved, not rebuilt;
  manual accessibility/clean-machine acceptance remains pending.
- The historical source archive and wheel (before the product rename).

## Original manual results — historical snapshot

The user subsequently accepted Phase 1–2 accessibility and deferred deeper
testing. The following describes only the initial agent-run verification;
see [current acceptance](PHASE1_2_COMPLETION.md).

**NVDA/JAWS speech, packaged manual keyboard workflows, German expansion at
100/150/200% scaling, high contrast, and disposable clean-machine acceptance have
not been performed.** Neither screen reader was running. Automated native label/
focus tests and real package launches do not count as those gates. Use
[PHASE1_ACCESSIBILITY.md](PHASE1_ACCESSIBILITY.md) to record exact results.

No release/publish/signing was performed. Phase 1's
development build is unsigned. Later live-provider, credential, installer and
mount tests belong to their assigned phases and are not claimed here.
