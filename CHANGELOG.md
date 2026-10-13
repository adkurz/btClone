# Changelog

## Unreleased

### Phase 2

- Added explicit native English/German dependency-installation consent, version/
  source/destination review, real byte/stage progress, download cancellation,
  selectable outcomes, restart-required state and repair guidance.
- Added reviewed signed-checksum rclone and signed-publisher WinFsp sources,
  bounded HTTPS/redirect/size/hash checks and complete ZIP-layout validation.
- Added separate private rclone installation, atomic non-overwriting directory
  commit, real PE/version re-probe and explicit selection. Existing installations,
  application settings, configurations and global PATH are preserved.
- Added Windows MSI trust/revocation/certificate verification and full-interface
  UAC installation through an owned bounded helper. Closing never terminates an
  external MSI or converts uncertainty into successful cancellation.
- Added independent durable ownership/installation/restart metadata, held Windows
  identities and fixed-leaf cleanup. Interrupted/unknown outcomes reconcile without
  repeating installations; unverified evidence is retained.
- Added negative, native and real integration regressions, reproducible source
  verification, onedir manifest/helper proof, and explicit disposable Windows/
  screen-reader acceptance instructions. Implementation complete; acceptance pending.

### Packaging

- Removed obsolete build outputs and intermediate packaging directories at the
  user's request. Retained the verified package at `dist/phase1/RcloneManager`
  and changed build/CI/documented paths to tool-independent names.

- Switched the implementation plan, locked build tooling and Windows packaging
  to PyInstaller 6.22.3 with explicit Onedir mode, `_internal` resources, no UPX
  and no compiler requirement. Removed superseded packager dependencies.
- Preserved German catalogs, Windows bindings, license notices, build manifest,
  environment SBOM and external dependency exclusion. Builds reject existing
  output roots and retain incomplete artifacts and isolated smoke evidence.
- Kept frozen Windows DLL lookup local to the manager so external rclone probes
  do not inherit the bootloader's bundled-library search directory.

### Phase 1

- Added the real native Dependencies, Activity and Preferences application,
  keyboard/menu actions, selectable errors and bounded background work.
- Added transactional SQLite nonsecret settings, local private state checks,
  schema v1, revision conflict detection, corruption preservation, and same-user
  session-scoped single-instance activation.
- Added external rclone PATH/registration discovery, explicit selection and
  restart revalidation, held x64 executable/version/identity checks, bounded
  cancellable process output, and separate real WinFsp runtime/version detection.
- Added locked CPython 3.14.7/wxPython 4.3.1 tooling, strict core typing, regression
  and native tests, dormant manual-dispatch Windows CI, Babel/gettext English/
  German resources, and catalog coverage/placeholder/plural checks.
- Added standalone build/smoke, German wheel/sdist resources, forbidden external
  payload gates, license notices, manifest and labeled build-environment SBOM.
- Updated architecture, acceptance status, limitations and manual accessibility
  scripts. Implementation is complete; manual acceptance remains pending.

The structural-preparation entries below describe the preceding repository state.

### Added

- Structural repository preparation for the revised ten-phase plan: layer
  directories, resource/test/script locations, contributor documentation, and
  an explicit phase/acceptance status register.

### Changed

- Renamed the existing implementation plan to `docs/IMPLEMENTATION_PLAN.md`,
  matching AGENTS.md references.
- Aligned AGENTS.md, the plan, and scaffold documentation on CPython 3.14 x64
  and the latest stable wxPython release (4.3.1 verified on 2026-10-13), with an
  exact dependency lock to be established in Phase 1.

Structural preparation did not itself claim runtime or acceptance evidence.
