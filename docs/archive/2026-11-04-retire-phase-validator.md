# Retire the phase validator — 2026-11-04

Baseline: `ee14bb1`, plus the uncommitted cleanup described here. The user
requested retiring the completed-phase validator, documenting tested rclone
versions simply and retaining runtime, regression and package integrity checks.
Phase 10 remains accepted; current work is bug fixes and beta preparation.

## Validator removal

Remove `scripts/rclone_policy.py` and its exclusive tests from local checks and
packaging. Preserve the former registry's contents as a
[historical JSON snapshot](rclone-compatibility-through-2026-11-04.json), with no
current code consuming it. The [compatibility notes](../../compatibility/README.md)
record dated rclone versions, test scope, evidence and limitations.

New build manifests identify version, Python/tool environment, lock hash and
pending release acceptance, without development phases or registry hashes.
Packages do not ship the registry. Completed package checks require the build
manifest and verify the entire portable inventory without a phase condition.
Assembly resource checks remain available before sealing. Tests retain forbidden
payload, link, overwrite and failed-build checks and cover altered executable/
manifest bytes, missing manifests and invalid manifest data. The default output
is `dist/beta-next`.

No production runtime, credential, configuration, native UI or English/German
message behavior changes. Existing dependencies, configurations, caches and
previous deployments are preserved. Integrity does not establish a signature
or acceptance; beta/release evidence belongs to the actual source and artifact.

## Package-driver corrections

Fresh package execution exposed stale verification assumptions. Desktop,
transfer and scheduling drivers now find the launched process's unowned
`wxWindowNR` frame with a native menu, independently of changing configuration
captions. This class was verified with the pinned wxPython 4.3.2. Native dropdown
popups also expose control IDs through GetMenu and must be excluded. Ambiguous
frames fail closed; only the known expired-window error is retried.

The scheduling driver uses the current Schedule API without its removed timezone
argument. It resolves the translated Schedule action through native menu-item
information instead of a numeric position changed by Bisync insertion. The real
Windows regression covers a hidden frame, renamed captions, same-caption decoy,
dropdown popup, ownership, ambiguity, inserted actions, shortcuts/mnemonics and
missing/ambiguous menu commands. The supported pywin32 MENUITEMINFO buffer API
was verified experimentally, including native unsigned command IDs. Scheduler
consent and actual operation checks are unchanged.

## Final focused checks — passed

Run outside the filesystem sandbox for Windows junction/native tests:

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'target/uv-cache'
uv run --locked python scripts/check.py --quick --tests tests/test_check_script.py tests/test_package.py tests/test_portable.py tests/test_package_window_native.py
```

- **2,478 quick tests passed** in 41.50 seconds; **51 selected cases passed** in
  1.03 seconds. Neither group had failures/skips. The selections overlap; they
  are not additional distinct tests. Removed counts belong to the retired
  registry tests, with current runtime/security matrices retained.
- Ruff lint/format, strict mypy (**98 source files**), validation/compilation of
  **877 German messages**, and Bandit passed (zero medium/high findings, 15 low,
  no skipped files or `nosec` lines).
- Evidence: `target/checks/d6749f464b7c4a2295815f02fa7582aa/`;
  console log: `target/validator-retirement-final-checks.log`.
- Local Markdown file links, retired-reference search in scripts/source/tests,
  archived snapshot content comparison and final `git diff --check` passed.

## Fresh structure build and standalone scheduling — passed

```powershell
uv run --locked python scripts/package.py --output-dir dist/validator-retirement-2026-11-04-structure
uv run --locked python scripts/package.py --check-only dist/validator-retirement-2026-11-04-structure/btClone
uv run --locked python scripts/verify_scheduling_package.py --package dist/validator-retirement-2026-11-04-complete/btClone
```

The fresh **1,989-file Onedir** build and independent structure/inventory check
passed (exit 0). Manifest inspection confirms no phase/registry fields, no
compatibility resource and pending release acceptance. The verified ZIP is
`dist/validator-retirement-2026-11-04-structure/btClone-1.0.0rc1-windows-x64.zip`
(**52,163,665 bytes**), SHA-256
`57c8bd97754e80c527e88895c98bfaf49d6f5be2532febd33b55e0377434fb7e`.
Logs: `target/validator-retirement-structure-build.log` and
`target/validator-retirement-structure-check.log`. Its `package-evidence.json`
correctly records **zero smoke runs**; this artifact is structure-verified only.

The standalone scheduler probe passed all **six source/protection pairs** with
real exact-byte transfer, unchanged configurations, native schedule/history
inspection and restart without replay. It used the separately built `-complete`
artifact and current corrected drivers. Evidence:
`target/phase10-package-263dec46-075b-48db-ae12-7753d8ff6357/schedule-package-evidence.json`;
log: `target/validator-retirement-scheduling.log`. Actual external rclone: 1.75.2.

## Full smoke attempts and remaining verification

The documented `package.py --smoke --output-dir <new-directory>` was attempted
four times. Failed outputs retain `build.incomplete` and are not deliverable:

| Output under dist/validator-retirement-2026-11-04 | Result |
|---|---|
| Unsuffixed | Startup/catalog and configuration/helper passed; desktop lookup timed out on the former fixed window title |
| -verified | Startup/configuration passed; menu-only frame selection also matched native dropdown popups |
| -final | Corrected desktop checks passed in both protection modes, including real mount read/write, hidden restoration, second instance and safe Exit; four native copy/move/sync cases passed with exact readback/history; scheduling then rejected the removed timezone argument |
| -complete | Startup/configuration and both-mode desktop passed; transfer driver timed out waiting for the Start menu action to become enabled |

The last transfer-menu timeout was not reproduced or attributed to a product
cause. The preceding four transfer cases passed, but no complete unchanged
`--smoke` invocation is claimed successful. Corresponding logs remain at
`target/validator-retirement-package.log`, `target/validator-retirement-package-verified.log`,
`target/validator-retirement-package-final.log` and
`target/validator-retirement-package-complete.log`. Earlier development-test
failures remain in their generated target directories; final focused checks
above passed after corrections.

Full coverage/dependency audit, physical NVDA/JAWS, actual Windows logon and
clean-machine acceptance were not rerun. No beta/release acceptance or publication
is inferred from the structure build or the separately scoped workflow results.
