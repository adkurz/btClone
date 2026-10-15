# Implemented-phase audit

Date: 2026-10-15. Scope: the existing Phase 1–5 implementation, current ten-phase
plan, ADRs 0001–0005, automated/integration tests and retained standalone evidence.
The initial working tree was clean. This audit changes documentation only;
production fixes, later phases and new manual acceptance are outside this change.

## A3 correction update

A3 is corrected: configuration metadata, provider parsing and remote identities
share the existing bounded backend-name policy. Actual rclone names containing
spaces now reach the native English/German Configuration list unchanged; invalid
values remain hidden and backend options stay rclone-owned. Source/protection,
UUID/data-preservation, negative-path and package results are recorded in
[the focused evidence](BACKEND_METADATA_VALIDATION.md). The original A3 findings
below describe the pre-fix implementation; earlier A1/option-authority decisions
and outstanding manual acceptance remain unchanged.

## Superseding option-authority decision

The user clarified that rclone owns backend option semantics. A2 was inconsistent
enforcement of an additional btClone restriction, not faulty rclone behavior:
`no_data_encryption` legitimately selects unencrypted content. The blanket ban
and the initial fix below are superseded by explicit Crypt risk acknowledgement
and rclone-owned evaluation through authenticated HTTP RC. Existing configs remain
usable, and rclone errors are reported without secrets. A1's trust correction is
retained; A3 is resolved by the later correction above, and Phase 5 manual/
live-account acceptance is pending.
See [current behavior and verification](RCLONE_OPTION_AUTHORITY_VALIDATION.md).
The original audit and initial correction results below retain their historical
meaning; they do not define the current option policy.
The current refinement's full gate passed 937 tests with one native privilege
skip, 93.11% overall coverage, all enforced module thresholds and the complete
static/catalog/security gate. The fresh 1,964-file Onedir passed language/catalog,
plaintext/encrypted config, helper and remote/identity restart smoke gates; the
linked current report records the results and separate manual acceptance limits.

## A1 correction update

A1 is corrected in production code. The focused gate passed 106 tests, including
real no-contact and positive SFTP regressions across source/protection modes;
the fresh final standalone build passed its automated smoke gates. The final
full gate passed 867 tests with one native privilege skip, 93.15% overall coverage,
all enforced module thresholds and static/catalog/security checks. A1 is resolved;
Phase 4 returns to its agreed acceptance scope. See
[the correction evidence](WRAPPER_TRUST_VALIDATION.md). A2 was still open at that point.
The original observations, measurements and phase conclusions below retain the
audit's pre-fix state; current completion is recorded in [phase status](PHASE_STATUS.md).

## A2 correction update

A2 is corrected in production code. The policy uses rclone's exact Boolean
spellings, rejects unsafe true values and malformed security flags, and retains
empty/unset false defaults. Focused unit and real-rclone tests passed across all
configuration sources/protection modes, including direct/nested rejection before
backend I/O, candidate publication checks and actual content encryption. See
[current correction evidence](CRYPT_BOOLEAN_VALIDATION.md) for commands and
full-gate/package results. Phase 5 returns to **Implementation complete — acceptance
pending**; manual/live-account gates remain open. A3 remains open. The original
audit findings and measurements below retain their historical pre-fix meaning.
The A2 full gate passed 929 tests with one native privilege skip, 93.16% overall
coverage, every enforced module threshold and all static/catalog/security gates.
The fresh 1,964-file Onedir also passed language/catalog/configuration/helper and
remote/identity smoke checks.

## Original audit conclusion

The existing phases cannot all be described as fully finished. Phases 1–3 retain
their recorded acceptance under the user's agreed scope; no additional safety
blocker was identified in their reviewed paths. Phase 3 has a noncritical metadata
display defect (A3). Phase 4 was previously accepted, but the
current remote-test path has a reproduced security defect. Phase 5 has another
reproduced security defect as well as its already recorded outstanding manual
and live-account acceptance. Current completion of Phases 4–5 is therefore blocked
pending fixes and regression evidence. Historical user acceptance is preserved;
it does not waive newly identified safety defects.

The application has actual native UI, services and external adapters for these
phases. No later-phase mounts, tray, transfer manager or scheduler are implemented.
Absence of those Phase 6–10 features is an intentional scope boundary.

## Findings requiring correction

### A1 — P1: Unknown wrappers bypass underlying connection safety

**Resolved:** production correction, focused regressions, full coverage/security
gate and fresh package smoke passed. See [current evidence](WRAPPER_TRUST_VALIDATION.md).
The reproduction below describes the original implementation.

Location: `src/btclone/application/remote_testing.py:37–43`.
Requirement: Phase 4 secure backend verification and ADR 0005's validation of
every contacted underlying backend before connection I/O.

The connection test walks the graph only when the selected backend belongs to
`SINGLE_TARGET` (`crypt`, `alias`, `chunker`). Otherwise it validates just the
selected provider and then calls real `operations/list`. Existing `union` remotes
can therefore reach underlying SFTP without the required known-hosts file or
pinned host key. The graph already classifies these wrapper semantics as uncertain,
but the connection-test fallback never consults that result.

**Observed reproduction:** disposable plaintext/encrypted configs and a loopback
Paramiko SFTP server were created using the existing repository fixtures. The backend was
configured with valid test credentials but without `known_hosts_file`/`host_keys`.
Testing `sshbase` directly raised `REMOTE_INPUT`, as required. The same config was
extended in place with the following definition (the final both-mode run uses
real authenticated RC to write the existing file, then Reload):

```ini
[wrapped]
type = union
upstreams = sshbase:/ sshbase:/
```

After Reload, testing `wrapped` returned `ConnectionState.SUCCESS` against that
same real server in both protection modes. The source config remained
byte-identical during testing, and its configuration protection was preserved.
No production credentials, cloud account or external server was used.

**Impact:** the manager's mandatory SSH trust precondition is bypassed through a
supported-by-rclone existing wrapper. Similar underlying option-policy bypasses
are possible through the same unchecked path, but external-command execution and
non-loopback credential disclosure were not exercised or claimed as observations.

**Required correction:** resolve and validate all contacted underlying backends,
or refuse the test before I/O when their semantics cannot be established. Preserve
safe independent-backend testing. Add direct/wrapped negative tests, including
imported definitions and both config protection modes, proving no backend contact
when trust or command-execution policy is unsafe.

### A2 — P1: Imported boolean spelling bypasses Crypt encryption policy

Location: `src/btclone/application/remote_safety.py:84–88`; the same manual boolean
comparison pattern also occurs at lines 52–63.
Requirement: Phase 5 genuine encrypted Crypt content and ADR 0005's explicit
rejection of disabled data encryption and acceptance of bad encrypted blocks.

The safety check recognizes only `true`, `1` and `yes` after lowercasing.
New form input is restricted by `Option.validate`, but existing config values
are passed to this policy without that normalization. Real rclone also accepts
`t` as true. Consequently `no_data_encryption = t` is accepted by the manager's
Crypt policy, although the equivalent `true` is deliberately prohibited.

**Observed reproduction:** a valid Crypt definition was created over a disposable
local backend, then its existing config section was extended with:

```ini
no_data_encryption = t
```

The final run sets that field through actual authenticated RC in both protection
modes before Reload, simulating an independently changed existing definition.
Reload and `secure_options` accepted the config; the real Crypt connection test
returned success. An actual rclone `copyto` against this exact validated config
wrote a file whose backend bytes equalled the source plaintext, without the Crypt
content-encryption header. All data stayed in the disposable local fixture.
The control case `no_data_encryption = TRUE` was correctly rejected in both modes.
The encrypted configuration stayed encrypted even while backend file contents
were plaintext: the two protection layers are independent.
The audit does not claim that the manager silently inserts this option or that
configuration-file encryption was removed. The defect is inconsistent enforcement
of its explicit content-encryption safety rule on existing files.

**Required correction:** parse effective boolean settings according to the selected
rclone's supported semantics and reject unsafe true values consistently. Unknown
or malformed safety values must not be interpreted as safe false. Cover imported
values, create/edit/continuations, wrapped tests, both protection modes and the
other security booleans using the same comparison pattern.

### A3 — P2: Valid provider names containing spaces are shown as unknown

**Resolved:** shared identifier policy and native display correction; see
[current verification](BACKEND_METADATA_VALIDATION.md). The observations below
retain their original pre-fix meaning.

Location: `src/btclone/infrastructure/config_rc.py:267–268`, consumed by
`src/btclone/ui/config_dialog.py` in its existing-remote list.

The metadata sanitizer accepts only `[a-z][a-z0-9_]{0,63}`. The selected real
rclone's provider registry includes `google cloud storage`, which the separate
provider parser and remote identity repository already support. Passing this
valid backend through `metadata` returns an empty backend, causing the native
Configuration dialog to display “Unknown upstream backend”. This is a display
defect; no configuration corruption or inability to use that backend was observed.

**Observed reproduction:** queried the actual provider registry through RC on an
isolated empty configuration, asserted the provider exists, and compared
`safe_backend("google cloud storage")` with the resulting `RemoteMetadata.backend`.
The former preserves the identifier; the latter is empty.

**Required correction:** share a consistent bounded backend-identifier policy
across configuration metadata, providers and remote identities. Preserve rejection
of control characters/arbitrary secret-bearing strings. Add a valid spaced-name
regression and retain the malformed-name negatives. This issue does not waive or
reverse the historical Phase 3 live/NVDA acceptance, but remains an open correction.

### A4 — P3: Current phase documentation contradicts itself

`docs/KNOWN_LIMITATIONS.md` still said Phases 5–10 were not started, although the
current Phase 5 code, ADR, validation report and status register describe its
implementation. That current limitation is corrected to Phases 6–10. Historical
reports retain their original dates and results; they are not fresh acceptance.
The current phase register now links this audit and records A1/A2 as blockers.

## Phase-by-phase assessment

| Phase | Existing implementation and evidence reviewed | Current result |
|---|---|---|
| 1 — Application, localization, discovery | Production entry point, persisted SQLite preferences, bounded worker/native delivery, single instance, selected-binary probing, WinFsp detection, English fallback/German catalogs, Onedir packaging | Recorded agreed acceptance retained; no new blocker identified in reviewed paths. Deeper/clean-machine checks remain deferred. |
| 2 — Dependency installation | Reviewed artifacts, bounded HTTPS/hash/archive/trust checks, separate rclone installation, external MSI/UAC adapter, ownership/journal/unknown-outcome reconciliation, real progress and native consent | Recorded agreed acceptance retained. Actual WinFsp installation/UAC/cancel/rollback/reboot in a disposable Windows environment remains explicitly deferred, not passed. |
| 3 — Configuration and protection | Rclone-led discovery, in-place/default/explicit/private bindings, frozen context, no-keyring plaintext, explicit Windows vault/helper, both conversion directions, backups/restore, conflict detection and durable recovery | Recorded live/NVDA acceptance retained; metadata display defect A3 remains open. Fresh-login, other-account, clean-machine and privileged native-link evidence remain open. |
| 4 — Dynamic remote management | Real provider/options, native assistant, CRUD/UUID preservation, same-mode candidates/backups, protocol fixtures, classified outcomes and English/German UI | Previously accepted; current completion reopened by A1. A green existing suite does not resolve its missing negative case. |
| 5 — Crypt, OAuth and dependencies | Actual Crypt local/WebDAV round trips, graph propagation/recovery, provider-driven OAuth/jobs/cancellation, candidate drafts and explicit publication | Current completion blocked by A2; A1 also affects wrapper policy. Live OAuth account/refresh and new manual accessibility acceptance remain outstanding. |

The review traced composition, services, persistence, subprocess/RC and secret
boundaries, native workflows and relevant tests. It is not a proof that every
possible provider option or future upstream behavior is correct. Conservative
mutation blocks for unknown dependency semantics, finite retention limits and
the documented non-atomic shared-file write window are supported limitations,
not missing later phases. Real integration evidence must remain distinct from
mocked fault injection and controlled OAuth peers.

## Verification executed for this audit

Environment: locked CPython 3.14.7 Windows x64, wxPython 4.3.1 and real external
rclone 1.75.2. New test files and credential namespaces are isolated by existing
fixtures; no production configuration or account was used.

| Command/check | Observed result |
|---|---|
| `uv lock --check` | Passed, 103 locked packages resolved. |
| `uv run --locked python scripts/check.py` | Passed, exit 0. Ruff lint/format (214 files), strict Pyright (zero errors/warnings), policy (2 versions/11 verified groups), Babel check/compile (420 messages), pytest, exact coverage gate, Bandit medium/high gate and pip-audit all completed. |
| `uv run --locked pytest --collect-only -q` | 853 tests collected; collection alone is not execution evidence. |
| `uv run --locked pytest -q -s target/phase-audit-probes/test_audit_probes.py` | Both-mode run before adding A3: 6 passed in 79.61s, reproducing both safety defects and the rejection control in plaintext/encrypted modes. Earlier plaintext-only run: 3 passed in 29.60s. These assertions confirm the observed defects, not safe product behavior. |
| `uv run --locked pytest -q -s target/phase-audit-probes/test_audit_probes.py -k spaced_backend` | 1 passed, 6 deselected in 2.75s; confirms A3 against the selected rclone registry. |
| `uv run --locked pytest -q tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change -rs` | 1 skipped in 0.69s: Windows error 1314, privilege for native symlink creation unavailable. A skip is not successful link acceptance. |
| `uv run --locked python scripts/package.py --check-only dist/btclone-rename-2026-10-15/btClone` | Passed, 1,964 files; required runtime/catalog/compatibility manifest and forbidden-payload gate. |
| `git diff --check`; relative Markdown target check on the five changed documents | Passed; 72 relative links checked, no missing file target. This checks file targets, not section anchors. |

Local logs: `target/phase-audit-2026-10-15-check.log`,
`target/phase-audit-2026-10-15-collected.log`,
`target/phase-audit-2026-10-15-probes.log`,
`target/phase-audit-2026-10-15-probes-modes.log`,
`target/phase-audit-2026-10-15-metadata-probe.log`,
`target/phase-audit-2026-10-15-native-skip.log` and
`target/phase-audit-2026-10-15-package-check.log`.
The disposable probe source is retained under `target/phase-audit-probes/`;
it is audit tooling, not a new shipped implementation or permanent green regression.

The complete regular suite passed **852 tests with one skip in 2,839.98 seconds**
(47:19). Measured coverage is **5,772/6,196 statements (93.16%)**; every non-UI
module meets the enforced 95% minimum, the overall 85% threshold and complete
production inventory also pass. The only skipped case is the native symlink
test confirmed separately above. Bandit reports **zero medium/high findings**
and eight existing low-severity hints. The dependency audit reports no known
vulnerabilities; only the editable `btclone` distribution is skipped as documented.
Observed gate exit code: **0**, also retained in
`target/phase-audit-2026-10-15-check.exit`.

These passing measurements do not establish that A1/A2/A3 are fixed: their missing
behavioral cases are demonstrated by the separate audit reproductions. Line
coverage and static scanners do not prove correct security semantics.

The initial sandbox invocation failed before checks because uv could not persist
its interpreter-cache file (OS error 5). The documented command was rerun with
normal authorized access; no source requirement or environment lock was weakened.

## Outstanding acceptance and audit limits

- A1/A2 require production corrections and meaningful regression checks before
  current Phase 4–5 completion can be confirmed, regardless of historical green
  coverage, static scans or user accessibility acceptance.
- Phase 5 still needs an authorized live OAuth test account for complete/cancel/
  deny/expiry/reauthorization/automatic-refresh and provider-page accessibility.
  Controlled HTTP peers exercise real rclone; they are not live-account proof.
- New Phase 5 and renamed-package physical-keyboard/NVDA/JAWS, scaling/high
  contrast and German expansion were not manually verified in this audit.
  Earlier user acceptance of Phases 1–4 is preserved as earlier acceptance.
- Disposable WinFsp/UAC/driver/reboot, clean-machine, fresh-login/other-account
  checks and privileged symlink acceptance were not performed here.
- The retained package was structurally rechecked. Its earlier fresh build,
  eight config starts, language/catalog recovery, metadata/UUID and helper evidence
  remain in `docs/RENAME_VALIDATION.md`; no new build/manual release acceptance
  is implied by `--check-only`.
- No credentials were requested for a live provider, no dependency was installed,
  and no commit, push, tag, release or hosted automation was created.

Security impact: this report identifies two unresolved safety blockers; it does
not repair them. Accessibility/localization impact: documentation only, no widget,
focus, gettext message or catalog changes. The pending manual checks remain pending.
