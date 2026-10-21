# Phase 8 validation and retained release checks

## User acceptance and revised release checkpoint — 2026-10-21

The user explicitly accepted Phase 8. This supersedes historical pending phase
acceptance statements below; no unreported manual scenario or test result is
inferred. The first release is version 1.0 only after completion and release
acceptance of Phase 10, including all ten phases. Phase 8 packages remain
development artifacts. The historical failed full run, clean current full gate,
fresh final packages and unrecorded manual release checks remain obligations
for the Phase 10 release close-out, not a revocation of the user's phase
acceptance. See the [current plan](IMPLEMENTATION_PLAN.md) and
[phase status](PHASE_STATUS.md). Historical evidence below keeps its original
scope and does not establish a first-release acceptance.

Implementation covers per-user login startup, selective automount, native tray and
main-window parity, explicit safe Exit, persisted close behavior, rotated Activity
and portable candidate packaging. See
[the decision](adr/0008-desktop-integration.md) and
[bilingual deployment/recovery instructions](PORTABLE_README.txt).

The user removed support-package export from the scope on 2026-10-21. Its backend,
Tools command, messages, dedicated tests and technical guidance appendix are
removed. Historical results and commands below describe the code at their stated
date, including the former export tests; they do not validate this removal.
Current focused evidence is recorded in [phase status](PHASE_STATUS.md).

## Verification in this change

The initial compatibility selection passed 22 cases:

```powershell
uv run --locked pytest -q --no-cov tests/test_settings.py tests/test_activity.py tests/test_services.py tests/test_native.py tests/test_entrypoint.py
```

Evidence: `target/phase8-initial-host.log`. Sandbox uv cache persistence failed;
the recorded successful selection ran on the authorized local host. This does
not establish the final full gate or the new manual acceptance.

The first affected quick gate passed **1,171 fast cases and 87 selected cases**
(overlapping counts; selected layer **198.83 seconds**), with Ruff, strict Pyright,
compatibility policy, **585 German messages** and Bandit (13 low, zero medium/high).
Evidence: `target/phase8-final-quick.log`. The selected files are:
`test_login_native.py`, `test_login_mounts.py`, `test_desktop_native.py`,
`test_desktop_services.py`, `test_diagnostics.py`, `test_login_entrypoint.py`,
`test_portable.py`, `test_mount_exit_safety.py` and `test_mount_menu_native.py`.
Later strengthening keeps native filesystem checks on the serialized worker and
asserts that cancellation is available during login; the full gate covers that
final source. A preceding new-feature selection passed 73 cases in 190.81 seconds;
other focused runs overlap and are not added into a distinct-test total.

The first package attempt preserved `build.incomplete` after native sharing
violation 32 during exact-byte cleanup of an isolated RC auth file, beyond the
existing one-second bound (`target/phase8-package.log`). Its exact competing
handle was not established; no cleanup rule was relaxed and no old fixture file
was deleted as a repair. The subsequent desktop driver initially assumed Win32
IDYES, which did not activate wx's actual native TaskDialog button. It now finds
the explicit Yes/Ja button owned by the fixture and clicks that native control.
The unchanged mount shutdown assertions then passed both modes, hidden restoration,
second-instance activation and exact backend payloads. Countercheck evidence:
`target/phase8-desktop-package-native-button.log` and
`target/phase8-package-e1a0ac6529e14dc08404574d75a382b6/desktop-package-evidence.json`.

The final fresh build command passed:

```powershell
uv run --locked python scripts/package.py --smoke --output-dir dist/phase8-security-final-2026-10-21
```

It contains **1,985 files**, two language starts, three catalog-recovery starts,
both-mode configuration/helper/remote probes and real both-mode login mounts,
exact content read/write, hidden-window restore, explicit second-instance
activation, close-to-tray and native confirmed safe Exit. All **1,985 ZIP members**
were verified against the sealed SHA-256 inventory. The candidate ZIP is
**51,685,296 bytes**. It includes Python's license, build-environment dependency
notices/SBOM and bilingual deployment instructions; rclone/WinFsp remain external.
Evidence: `target/phase8-security-package.log`,
`dist/phase8-security-final-2026-10-21/package-evidence.json`,
`target/phase3-package-a3cd0760-7b4e-40eb-9407-85a9e63a4be1/package-config-evidence.json`
and `target/phase8-package-7f21f3e69d9a49deb91075708576be99/desktop-package-evidence.json`.
ZIP SHA-256: `67a49305016d6b547049c9850015f0b9a7a8af86f33cfc7b6deee0a7882d1b11`.
Post-build sealed-inventory validation also passed. The shipped CA bundle loads
120 trusted roots with hostname/certificate validation enabled and excludes the
affected emSign fingerprint (`target/phase8-packaged-tls.log`). All earlier
Phase 8 candidates, including `dist/phase8-final-2026-10-20`, predate the
trust-store correction and are superseded; use only the candidate above.
The earlier failed artifact remains incomplete and is not the delivery candidate.

The lifetime follow-up additionally passed four native cases in 46.27
seconds (`target/phase8-lifetime-final.log`), covering hidden login/cancellation,
configuration delivery ordering, support export, modeless child-window hiding,
focus restoration and both-mode pending-write Exit. A preliminary full gate was
interrupted for that bounded close-to-tray correction and is not acceptance
evidence. A later focus follow-up passed seven native cases in 49.27 seconds
(`target/phase8-hidden-errors.log`): a normally started window, once hidden, also
keeps failures in status/Activity without a surprise modal dialog. The broad run
before that bounded correction was interrupted at 68 percent with no printed
failures and one native link skip; it is not a completed full-gate result.
The completed full regression and later trust-store correction are recorded below.
Tests use disposable local files, separate credential namespaces
and temporary test Run values. No production source or cloud data is used.

## Completed full regression and unresolved cleanup failure

The unchanged `uv run --locked python scripts/check.py` completed its pytest
layer with **2,004 passed, one failure and one native-link skip in 6,925.15s**
(1:55:25). Evidence: `target/phase8-full-verified.log`. Ruff, formatting, strict
Pyright, compatibility policy and 585-message catalog checks passed first.
The gate stopped at the pytest failure; subsequent checks were run separately.

The failing case is:

```text
tests/test_remote_connections.py::test_real_empty_bad_credentials_and_host_trust[managed_private-encrypted-sftp]
```

The first successful-listing call raises `Issue.CLEANUP` while deleting its
isolated temporary test directory (`remote_testing.py:93`,
`owned_files.py:138`). `SetFileInformationByHandle` returned false; the existing
path does not retain its native error number. The exact native competing handle
or directory state is therefore unproven. This is the same cleanup boundary as
the earlier [Phase 7 full-run failure](MOUNT_RECOVERY_PREFERENCE_VALIDATION.md),
but its precise trigger is not assumed to be the same. No protected-deletion
guard, source/protection combination or assertion was relaxed.

Both unchanged serial counterchecks passed: **18.55s without coverage** and
**19.74s with coverage**. Evidence: `target/phase8-sftp-countercheck.log` and
`target/phase8-sftp-cov-countercheck.log`. The latter uses a separate
`COVERAGE_FILE`; it does not replace the full report.

```powershell
uv run --locked pytest -q --no-cov 'tests/test_remote_connections.py::test_real_empty_bad_credentials_and_host_trust[managed_private-encrypted-sftp]'
$env:COVERAGE_FILE = 'target/phase8-sftp-isolated.coverage'
uv run --locked pytest -q --cov --cov-report=term 'tests/test_remote_connections.py::test_real_empty_bad_credentials_and_host_trust[managed_private-encrypted-sftp]'
```

Separate `uv run --locked python scripts/check_coverage.py` passed: **8,472/8,909
lines (95.09%)**, with every required non-UI module at least 95%. Login mounting,
startup registration, diagnostics, settings migration and preference services
each have 100% measured line coverage. Full evidence is preserved in
`target/phase8-full-coverage.json` and `target/phase8-full.coverage`; validator
output is `target/phase8-coverage-final.log`. The skip is the real link-creation
test; successful privileged-link handling is not established on this host.
Bandit separately passed with 13 low and zero medium/high findings
(`target/phase8-bandit-final.log`). A clean full gate remains a release blocker;
isolated counterchecks do not turn the failed full run green.

## TLS trust-store correction after the full run

The separate dependency audit discovered **PYSEC-2026-4320** in certifi 2026.7.22
(`target/phase8-audit-final.log`). The advisory was published during this work.
[The upstream advisory](https://github.com/certifi/python-certifi/security/advisories/GHSA-6q48-6c7w-9gw2)
describes compromised intermediate keys under emSign; the
[PyPA advisory](https://github.com/pypa/advisory-database/blob/main/vulns/certifi/PYSEC-2026-4320.yaml)
recommends 2026.10.19, which preserves unaffected roots. `pyproject.toml` now
constrains certifi to at least that version, and the targeted lock update changes
only certifi to **2026.10.19**. CPython, wxPython and every other dependency remain
at their previous locked versions.

`tests/test_tls_bundle.py` inspects the real `httpx` trust context and rejects the
affected root's SHA-256 fingerprint, while requiring hostname and certificate
validation. It failed against the old bundle as expected
(`target/phase8-tls-regression-before.log`). The corrected environment passed
`uv run --locked pip-audit --skip-editable` with **no known vulnerabilities**
(`target/phase8-security-audit.log`). Bounded real HTTPS HEAD requests with
`trust_env=False` also returned 200 from `downloads.rclone.org` and
`github.com/winfsp/winfsp/releases` (`target/phase8-tls-live.log`); no installer was
launched. The full run above predates this trust-store-only dependency update;
its results are not represented as a clean full gate for the new lockfile.

The final quick gate on the corrected lockfile passed **1,172 fast and 113
selected cases** (overlapping counts; selected layer **232.30s**), plus Ruff,
strict Pyright, compatibility policy, 585-message catalog validation/compilation
and Bandit with zero medium/high findings. Evidence:
`target/phase8-security-quick.log`. This includes the real HTTP trust regression,
download failure/hash/redirect boundaries, both HTTPS rejection modes, the exact
SFTP countercheck, all six login source/protection pairs and native desktop/Exit
cases. The complete invocation was:

```powershell
uv run --locked python scripts/check.py --quick --tests tests/test_login_native.py tests/test_login_mounts.py tests/test_desktop_native.py tests/test_desktop_services.py tests/test_diagnostics.py tests/test_login_entrypoint.py tests/test_portable.py tests/test_mount_exit_safety.py tests/test_mount_menu_native.py tests/test_install_downloads.py tests/test_tls_bundle.py tests/test_remote_connections.py::test_real_untrusted_https_certificate_is_rejected 'tests/test_remote_connections.py::test_real_empty_bad_credentials_and_host_trust[managed_private-encrypted-sftp]'
```

## Required manual release acceptance — not run by automation

Run the complete plan's NVDA acceptance script against the fresh package in both
English and German. Verify first-run missing dependencies, installation consent
and decline, native failures and cancellation, source discovery/explicit/private
setup, both protection modes, Crypt/OAuth, native drive/folder profiles, safe stop,
pending-write Exit, configuration backup/restore/conversion, language restart and
all relevant recovery dialogs. Check keyboard-only tray restoration with Win+B
and the Menu key, reopening the same executable, close preference and File Exit.
Repeat at 100/150/200 percent and in high contrast; record JAWS when available.

In disposable Windows, test clean-machine setup with neither dependency, WinFsp
installer UAC/cancellation/reboot/repair, existing external dependencies, and real
logout/login. Use all source/protection modes, missing/deleted credential entries,
and a plaintext run with Credential Manager unavailable. Change or remove a
default config in the login environment and verify no silent switch/creation.
Disable the application in Windows Startup Apps, move the portable folder and
verify the repair guidance and explicit re-registration. A direct `--login`
process launch is controlled integration evidence, not a real login test.

Validate interrupted-write/crash/reboot and backup-based migration recovery on
disposable data. Do not overwrite newer settings with a v1 backup after using
v2; close all instances, preserve the current state and restore a matching full
state snapshot together with the earlier deployment. Preserve all cache/config/
credential generations. Reverting only the executable will correctly reject v2.

Review third-party notices/SBOM and release distribution licensing. No signed
release, hosted publication, installer, transfer engine or scheduler is created.
Blocking gates must pass before accepting 1.0; this is an implementation candidate.
