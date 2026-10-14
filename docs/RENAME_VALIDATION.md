# btClone product identity verification

Date: 2026-10-15. Focused naming change; phase scope remains unchanged.

## Implemented identity

The product is **btClone** in English/German native UI, dialogs, errors and
Windows executable version metadata. Python distribution, package, GUI command,
helper invocations, gettext domain and catalog filenames use `btclone`.
Source is under `src/btclone`; standalone delivery is `btClone/btClone.exe`.
Scripts, quality inventories, tests, implementation plan and documentation use
these same identities. The optional dependency-fixture variable is
`BTCLONE_REVIEW_DIR`.

Local and roaming known-folder storage use `btClone`. Assisted dependency
installations use `Programs/btCloneDependencies`. Credentials use
`btClone/config/<config-uuid>/unlock/v1/<generation>`, with isolated
`btClone-test-<id>` namespaces only for disposable verification. Activation
mutexes/pipes and configuration mutexes use btClone. No product alias,
directory fallback, credential namespace fallback or migration between product
identities exists.

Existing btClone storage still requires native owner/ACL/link validation;
unreadable roots fail closed. External rclone configurations remain usable in
place, with both protection modes. Plaintext workflows never initialize keyring.
External dependency names/APIs and all locked third-party versions are unchanged.

## Current verification

Earlier phase reports record historical evidence; substituted product/module
names in their commands do not establish a fresh btClone run. The commands below
were executed for this identity change using the locked Windows x64 environment.

```powershell
uv sync --locked
uv lock --check
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/check.py
uv run --locked btclone --state-dir (Join-Path (Get-Location) 'target/btclone-command-smoke') --language en --smoke-seconds 2
uv run --locked python scripts/package.py --smoke --output-dir dist/btclone-rename-2026-10-15
uv run --locked python scripts/package.py --check-only dist/btclone-rename-2026-10-15/btClone
uv build --no-sources --out-dir dist/btclone-rename-sources-2026-10-15
```

The environment synchronization installs only the renamed editable project.
All locked third-party entries remain exactly unchanged. The sandbox's uv cache
returned access denied; the affected commands were rerun with authorized normal
Windows access. No source/security policy was relaxed for that host limitation.
The installed `btclone` GUI launcher also completed a real isolated two-second
startup; its Activity log records successful discovery and no error/catalog fault.

The complete local gate passed on **CPython 3.14.7 Windows x64**: **852 passed,
one skipped**, with **5,754/6,196 statements (92.87%)** overall. Every non-UI
security/domain/service/adapter/helper module meets the enforced **95%** minimum;
the overall **85%** minimum and complete production-file inventory also pass.
Ruff lint/format, strict Pyright, rclone policy, all **420 German messages**, MO
compilation, Bandit medium/high gate and pip-audit pass. Bandit reports eight
low-severity findings and zero medium/high findings; pip-audit reports no known
dependency vulnerabilities. The native skip is explained below. Full evidence:
`target/btclone-rename-check.log` and `target/coverage.json`.

Regression coverage includes current-product metadata/launcher/resources, real
English/German titles, isolated dependency roots, rejection of foreign credential
namespaces, metadata round trips without vault access, same-user activation,
other-product directory exclusion, unreadable/file storage rejection, and the
existing real rclone/Windows configuration, recovery, remote, Crypt/OAuth and
native-control suites. No test, coverage threshold or security policy was weakened.

The fresh PyInstaller Onedir passed assembly and `--check-only`: **1,964 files**,
complete `_internal`, no bundled rclone/WinFsp, and a manifest-bound compatibility
snapshot. Smoke evidence records **two English/German starts**, **three catalog
recovery starts**, **four plaintext/four encrypted starts**, **four remote metadata
probes/four identity restarts**, cross-identity helper delivery and rejection of
deleted/unregistered credentials. These checks use external rclone **1.75.2**,
disposable files and this run's isolated Windows Credential Manager namespace.

Delivery: `dist/btclone-rename-2026-10-15/btClone/btClone.exe`; keep its entire
directory together. Evidence: `dist/btclone-rename-2026-10-15/package-evidence.json`,
`target/btclone-rename-package.log` and
`target/phase3-package-48926e61-6ea3-410a-bea9-eb658e288384/package-config-evidence.json`.
Actual Windows version-resource readback verifies ProductName, FileDescription
and InternalName as btClone, OriginalFilename as btClone.exe and version 0.1.0.
Executable SHA-256:
`b241dec4ca7aab8d0cd22418f4b18b74c5def32980909492711f7f0563da7b48`.

The naming/archive audit checks **230 current project files**, **93 wheel files**,
**232 source-archive files** and **169 local Markdown links**. It finds zero obsolete
product names in these sources/artifacts, confirms the GUI entry point and German
MO/version resources, and verifies unchanged third-party lock entries. Evidence:
`target/btclone-rename-final-audit.json`. The **28 obsolete build/archive outputs**
were removed from the verified local distribution root after successful fresh
package verification. Historical logs and Git history remain verification records.
The source/wheel archives were rebuilt after finalizing this report and checked
again. `uv lock --check`, the final naming/archive/link audit and `git diff --check`
passed. No Git commit, push, tag or release was created.

## Acceptance boundary

Native controls, labels, keyboard commands and focus order are retained.
Manual NVDA/JAWS, scaling/high contrast, fresh-login and clean-machine acceptance
require separate evidence. Phase 5 remains implementation complete with
acceptance pending; subsequent phases are not implemented by this change.

The native direct-use/protection symlink test could not create its disposable
link: Windows error **1314** (required privilege unavailable). A focused rerun
with `uv run --locked pytest -q tests/test_config_safety.py::test_real_link_preserved_through_direct_use_and_protection_change -rs`
confirmed **one skip**, not a passed acceptance check.
