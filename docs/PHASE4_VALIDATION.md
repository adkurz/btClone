# Phase 4 verification

Product naming and source paths in this historical report now use btClone.
Results, counts and hashes still describe the original run before the rename;
`<historical-delivery>` denotes its retained original build, not a new btClone build.
See [current rename verification](RENAME_VALIDATION.md) for the rebuilt application.

Date: 2026-10-13. **Implementation complete — acceptance pending** for the new
Phase 4 manual workflows. The preceding Phase 3 live/NVDA acceptance is recorded
separately from these new checks. No commit or publication was performed.

The subsequent focused UI refinement replaces the original Basic/Advanced action
form described below with a three-step assistant and direct editing. Current
change evidence is in [connection assistant validation](CONNECTION_ASSISTANT.md);
the original phase results below remain historical evidence. The later
[remote-edit correction](REMOTE_EDIT_VALIDATION.md) supersedes the original
Sensitive/URI presentation policy without counting these older checks as new proof.

## Implemented and exercised scope

Real selected external rclone **1.75.2, Windows amd64** exposes **69 providers**.
CPython **3.14.7**, wxPython **4.3.1**, PyInstaller **6.22.3** remain locked.
Test-only Paramiko 5.0.0 and pyftpdlib 2.2.0 provide disposable protocol servers;
production uses rclone. No rclone executable or WinFsp driver is bundled or installed.

Dynamic native Basic/Advanced forms support typed/default/required/choice fields,
provider variants, persistent labels and explicit Keep/Set/Remove. The original
editor left passwords and all upstream Sensitive values blank. That Sensitive
policy was too broad for host/user identifiers and is corrected in the follow-up
linked above. Original English provider help is explicit;
application/common-field guidance has complete German gettext translations.
The original implementation also hid all URI values. Its tests proved that a
safe replacement preserves identity and that Keep preserves the original;
the follow-up now loads ordinary endpoints and retains credential/ambiguous URIs.

Actual CRUD preserves the original in-place path, chosen protection, untouched
options/secrets and unrelated definitions. Config-scoped UUIDs survive authorized
renames, source/service restarts and cold packaged reloads; removed/recreated
definitions get fresh UUIDs. Stale selections/forms and independent file changes
are rejected. Same-mode backups/candidates and readback precede journaled commit;
uncertain writes retain recoverable intent. Schema-1 migration has a verified
private SQLite recovery backup before the additive identity table.

Real local/WebDAV/FTP/SFTP password/private-key fixtures cover **all three source
modes and both protection modes**. Empty listings succeed; bad credentials,
untrusted HTTPS certificates/SSH hosts, missing paths and unavailable servers
produce distinct safe outcomes. TLS/SSH checks remain enabled. Tests are
nonrecursive/read-only, discard snapshot token changes, preserve live bytes and
remove only their owned snapshot file/empty directory. Retained crash artifacts
are bounded. Config-directory macro references defer the test safely.

The actual continuation protocol completes, cancels and expires in both modes.
Malformed/secret-bearing responses, omitted-field corruption, failed removal,
mode/permission faults and post-write metadata failure preserve bytes or durable
recovery. Unknown wrappers/relationships block unsafe basic mutations; no invented
rename API, Crypt creation screen, browser authorization, mounts or transfers.

## Final actual commands and results

| Command | Result |
|---|---|
| `uv run --locked python scripts/check.py` | Passed; **620 passed, 1 skipped**, 1385.57s (0:23:05) |
| Ruff lint/format and strict Pyright (inside gate) | Passed; zero type errors/warnings |
| Babel check/compile (inside gate) | **357** complete German messages; no missing/fuzzy entries, placeholder/plural errors or extraction drift |
| `scripts/rclone_policy.py` (inside gate) | Two recorded versions/eight proven capability groups; Phase 4 manual acceptance remains pending |
| pytest coverage and `scripts/check_coverage.py` | **4772/5187 (92.00%) overall**, domain **305/306**; every non-UI module >=95%, complete inventory; overall >=85% |
| Bandit `-r src -ll` (inside gate) | No medium/high finding; seven reviewed low subprocess/hash hints, no new suppressions |
| pip-audit `--skip-editable` (inside gate) | No known dependency vulnerabilities |
| `uv lock --check` | Passed with exact locked environment |
| `uv build --no-sources --out-dir target/phase4-python-artifacts-release` | Source archive and wheel built |
| `uv run --locked python scripts/package.py --smoke --output-dir "dist/phase4-2026-10-13 ü"` | Fresh Onedir passed all requested gates; no incomplete marker |
| `git diff --check` | Passed; changes left uncommitted |

Final gate log: `target/phase4-check-complete.log`. Earlier interrupted review
runs are retained and are not acceptance evidence. Final source/package outputs
are separate from earlier builds; no old artifact was overwritten or cleaned.

Focused final review additionally passed 34 continuation/migration/native/identity
tests, 27 snapshot/response fault tests, two real TLS rejection tests, 87 typed
schema/policy tests and two actual-metadata/Sensitive-field regressions. These
supplement the final complete suite; the full gate is the coverage evidence.

## Package evidence and limits

Deliver the complete directory `<historical-delivery>`, including
`_internal`, manifest, compatibility snapshot, notices and build-environment SBOM.
The SBOM includes development tools and is labeled accordingly; it does not imply
they are shipped. The package remains unsigned.

Fresh standalone verification passed two ordinary language starts, three damaged/
missing-catalog recovery starts, four plaintext and four encrypted configuration
starts, **four actual provider/remote probes** and **four stable UUID checks** with
an existing disposable local remote. Plaintext cold probes did not load keyring.
Real private UTF-8 helper delivery, deleted-credential refusal, old/new UUID and
generation routing, leak scans and external-payload/resource/manifest checks pass.
Package proof: `dist/phase4-2026-10-13 ü/package-evidence.json`; configuration proof:
`target/phase3-package-e28e6b05-9667-48f9-9741-3c169c9f3fc6/package-config-evidence.json`. Build log: `target/phase4-package.log`.

The sole skipped test requires unavailable native Windows link privileges.
[Phase 4 manual procedure](PHASE4_ACCESSIBILITY.md) remains pending: physical
keyboard/NVDA/JAWS, German expansion/scaling/high contrast, fresh Windows login,
other accounts and clean-machine release checks. Actual wx controls/workers and
real adapters were tested with injected user choices; this is not screen-reader
acceptance. No live cloud account, production config/data, global trust change,
hosted execution, driver installation or new release acceptance is claimed.
Earlier deferred driver gates retain the user's agreed scope. Phase 5 is not
started. See [ADR 0004](adr/0004-dynamic-remotes.md) and [limitations](KNOWN_LIMITATIONS.md).

## Main changed files

- `domain/remotes.py`, `infrastructure/provider_metadata.py`: actual typed metadata.
- `application/remotes.py`, `remote_basics.py`, `remote_safety.py`, `remote_testing.py`:
  revision-bound CRUD, continuation, conservative policy and actual listings.
- `infrastructure/remote_repository.py`, `config_repository.py`: stable identities,
  schema recovery backup and journal-coupled persistence.
- `ui/remotes_panel.py`, `remote_form.py`, `remote_controller.py`, `remote_workflows.py`,
  `remote_text.py`, `frame.py`, `controller.py`: native forms/actions and worker flow.
- Catalogs, lockfile/test-only dependencies, package/compatibility probes, focused
  regressions, README/changelog/phase status/plan/ADRs and verification procedures.

## Focused connection-test feedback refinement (2026-10-13)

Completed user-requested connection tests now open one native, selectable result
dialog immediately on GUI-thread worker delivery. The dialog names the connection
and shows its outcome and existing safe explanation. The Validation column shows
success, classified failure or unsupported listing; it no longer says only that a
result is available. Closing the dialog returns focus to the connection list.
Reload/render never repeats the dialog. Results apply only to the exact remote,
configuration identity and revision; changed rows remain untested.

The existing read-only test service, same-mode snapshots, redaction and credential
policy remain in use. No raw provider errors or option values enter the result.
English/German catalogs were extracted, updated, validated and compiled; the
Validation column has additional room for translated failure categories.

Actual focused commands and results:

| Command | Result |
|---|---|
| `uv run --locked pytest -q tests/test_connection_results_native.py tests/test_remote_native.py` | **20 passed** in 154.97s; all seven outcomes in both languages, selectable native controls/labels, one immediate dialog, selection/focus retention and stale identity/revision rejection; actual rclone success/missing-directory worker tests in plaintext/encrypted configurations |
| `uv run --locked pytest -q tests/test_localization.py` | **14 passed** |
| `uv run --locked ruff check .` | Passed |
| `uv run --locked ruff format --check .` | Passed; 182 files formatted |
| `uv run --locked pyright` | Zero errors/warnings |
| `uv run --locked python scripts/translations.py check` | **382 messages** validated, no extraction drift/missing/fuzzy/placeholder errors |
| `uv run --locked python scripts/translations.py compile` | Passed; refreshed German MO |
| `uv run --locked bandit -r src -ll` | No medium/high finding; seven existing low findings |
| `uv lock --check` and `git diff --check` | Passed |

The sandboxed uv catalog check encountered a cache-write access denial; both
validation and compilation passed with normal authorized access. Native tests
inject outcomes/user decisions only in tests, including dialog acknowledgement.
They do not establish screen-reader acceptance. This focused refinement did not
rerun the full coverage gate, dependency audit or package build. Fresh packaged
and manual keyboard/NVDA/JAWS/scaling/high-contrast checks remain unrun; the manual
procedure is updated in [Phase 4 accessibility](PHASE4_ACCESSIBILITY.md).
Phase 4 remains **Implementation complete — acceptance pending**. No later phase
was implemented; all changes remain uncommitted.
