# Phase status

Updated: 2026-10-13. Phases 1–2 are **complete under the agreed acceptance scope**.
The catalog-recovery defect is fixed; accessibility was accepted by the user.
The user explicitly deferred disposable Windows integration acceptance because
no VM is available. Deferred checks are not reported as passed; see
[completion evidence](PHASE1_2_COMPLETION.md). Phase 3 is **Implementation complete —
acceptance pending**. Phases 4–10 are not started. Phase 3's new manual checks
have not inherited the earlier phase acceptance or deferral.

Verification and builds are performed locally through manually invoked documented
commands. Hosted automation is not a phase requirement or acceptance blocker.

The [rclone compatibility registry](../compatibility/README.md) now distinguishes
1.75.1 dependency evidence from the complete 1.75.2 Phase 3 integration baseline.
Future features/manual gates remain unverified; policy consistency is checked
locally and new packages retain a manifest-bound snapshot. See
[correction and package evidence](COMPATIBILITY_VALIDATION.md). Phase status is unchanged.

The subsequent focused UI refinement moves installation selection to startup
and Tools, with a compact overview and on-demand details. Phase scope is unchanged.
See [UI layout evidence](UI_LAYOUT.md); manual accessibility acceptance for the
changed layout remains pending independently of earlier phase acceptance.

The [security coverage follow-up](SECURITY_COVERAGE_VALIDATION.md) closes audit
point 3: the fresh local gate passed 464 tests with one privileged-link skip,
92.51% overall coverage, domain 100% and at least 95% in every non-UI production
module. The local gate now enforces complete inventory and these exact thresholds.
Malformed installer-helper responses retain an unknown outcome. Manual Phase 3
acceptance remains pending; no later-phase scope is introduced.

| Phase | Scope status | Automated result | Real integration result | English/German result | NVDA result | Packaging result | Blockers / prerequisites | Evidence locations |
|---|---|---|---|---|---|---|---|---|
| 1. Application, localization, and dependency discovery | Complete — agreed phase acceptance | Combined 174-test/Ruff/Pyright/Babel/Bandit/audit gate passed; catalog/startup regressions pass | Real Windows SQLite, external rclone 1.75.1, WinFsp 2.1.25156.0, activation and native controls passed | 114 messages validated; English fallback and durable diagnostics verified for damaged catalogs | Accessibility accepted by user; deeper testing later | Fresh Onedir build, two language starts and three catalog-recovery starts passed | No known open implementation defect; clean-machine/deeper testing deferred by user | [Completion](PHASE1_2_COMPLETION.md), [original audit](PHASE1_2_AUDIT.md), [validation](PHASE1_VALIDATION.md), [accessibility](PHASE1_ACCESSIBILITY.md) |
| 2. Dependency installation and repair guidance | Complete — agreed phase acceptance | Combined 174-test/Ruff/Pyright/Babel/Bandit/audit gate passed | Actual HTTPS downloads/hashes recorded; isolated rclone extraction/probe/commit/restart and native MSI trust passed; no driver installation on development host | 114 messages validated; native consent/progress in both languages | Accessibility accepted by user; deeper testing later | Fresh Onedir resource/payload gates, language starts and catalog recovery passed; earlier windowed-helper evidence retained | Disposable WinFsp/UAC/cancel/rollback/reboot and clean-machine acceptance explicitly deferred by user | [Completion](PHASE1_2_COMPLETION.md), [validation](PHASE2_VALIDATION.md), [deferred procedure](PHASE2_ACCESSIBILITY.md), [ADR](adr/0002-dependency-installation.md) |
| 3. Existing configurations, protection, and recovery | Implementation complete — acceptance pending | 464 passed/1 skipped; Ruff/Pyright/Babel/policy/coverage/Bandit/audit passed; 92.51% overall/domain 100%; every non-UI module >=95% | Real rclone 1.75.2 source matrix, explicit Windows vault/pipe/Job/ACLs, direct use and mode-aware transactions/recovery; measured native trust and ownership faults | 246 validated messages; real native workflows and package starts in both languages | Manual NVDA/JAWS/scaling/high contrast not run | Fresh Onedir build; four starts each plaintext/encrypted, actual helper access/deletion rejection/cross-UUID delivery, no external dependency payload | Fresh-login/other-account/clean-machine and native link acceptance unrun | [Coverage follow-up](SECURITY_COVERAGE_VALIDATION.md), [validation](PHASE3_VALIDATION.md), [accessibility](PHASE3_ACCESSIBILITY.md), [ADR](adr/0003-configurations-and-recovery.md) |
| 4. Dynamic remote management | Not started | Not run | Not run | Not implemented | Not run | Not run | Phase 3 prerequisite | [Plan](IMPLEMENTATION_PLAN.md#phase-4--dynamic-remote-configuration-and-safe-basic-crud) |
| 5. Crypt, OAuth, and dependent remotes | Not started | Not run | Not run | Not implemented | Not run | Not run | Phase 4 prerequisite | [Plan](IMPLEMENTATION_PLAN.md#phase-5--crypt-oauth-and-dependency-aware-remote-changes) |
| 6. Real mounting and safe unmounting | Not started | Not run | Not run | Not implemented | Not run | Not run | Phase 5; usable WinFsp | [Plan](IMPLEMENTATION_PLAN.md#phase-6--real-mounts-vfs-settings-and-safe-unmounting) |
| 7. Mount resilience and runtime reconciliation | Not started | Not run | Not run | Not implemented | Not run | Not run | Phase 6 prerequisite | [Plan](IMPLEMENTATION_PLAN.md#phase-7--mount-resilience-recovery-and-external-dependency-changes) |
| 8. Desktop integration and 1.0 release | Not started | Not run | Not run | Not implemented | Not run | Not run | Phase 7; all blocking 1.0 release gates | [Plan](IMPLEMENTATION_PLAN.md#phase-8--desktop-integration-diagnostics-and-accepted-10-release) |
| 9. Transfers and destructive-operation safety | Not started | Not run | Not run | Not implemented | Not run | Not run | Accepted Phase 8 unless an earlier development branch is explicitly authorized | [Plan](IMPLEMENTATION_PLAN.md#phase-9--real-transfers-previews-and-destructive-operation-safety) |
| 10. Scheduling, maintenance, and 1.5 release | Not started | Not run | Not run | Not implemented | Not run | Not run | Phase 9; signing and blocking 1.5 release gates | [Plan](IMPLEMENTATION_PLAN.md#phase-10--scheduling-controlled-maintenance-and-accepted-15-release) |

## Previous structural preparation evidence

The initial working tree was clean and contained only AGENTS.md and the plan.
No existing PHASE_STATUS.md, ADRs, application code, or tests were present.

Structural verification is documented in [TESTING.md](TESTING.md). It does not
count as a phase's automated or integration result. Update this register with
actual commands, dependency versions, evidence paths, and manual scenarios when
implementation begins; keep unrun gates explicit.
