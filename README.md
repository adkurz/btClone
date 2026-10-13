# Rclone Manager

A planned native Windows desktop manager for external rclone installations,
existing configuration files, and filesystem mounts, with keyboard accessibility
and English/German localization.

## Current state

This repository contains the structural preparation only. **Phase 1 has not
started.** There is no runnable application, dependency environment, installer,
or packaged build yet. No production configuration or credential store is used
by this scaffold.

Read [AGENTS.md](AGENTS.md) and the authoritative
[implementation plan](docs/IMPLEMENTATION_PLAN.md) before implementing changes.
The [phase status](docs/PHASE_STATUS.md) records implementation and acceptance
separately. Historical M0/M1 work is not evidence for this checkout.

## Repository map

| Location | Responsibility |
|---|---|
| `src/rclone_manager/domain/` | Pure models, validation, errors, and protocols |
| `src/rclone_manager/application/` | Application services and workflow coordination |
| `src/rclone_manager/infrastructure/` | rclone, Windows, persistence, and localization adapters |
| `src/rclone_manager/ui/` | Native wx controls and thin GUI controllers |
| `src/rclone_manager/resources/locale/` | Future Babel/gettext resources |
| `tests/` | Future isolated unit, integration, security, and accessibility checks |
| `scripts/` | Future verified development and packaging commands |
| `compatibility/` | Future external-rclone compatibility policy and real evidence |
| `docs/adr/` | Architecture decisions when implementation requires them |

Directories establish boundaries, not implemented services. Add modules and more
specific subdirectories only when their real behavior is implemented.

## Before Phase 1

Use **CPython 3.14 x64 and the latest stable wxPython release** (currently 4.3.1,
verified on 2026-10-13). Recheck the wxPython release at Phase 1 setup and pin the
selected exact version in `uv.lock`, following the plan's dependency policy.
Toolchain setup, dependency locking, application startup, native UI, persistence,
discovery, localization, quality tools, and packaging smoke commands belong to
Phase 1 and are deliberately not introduced here.

See [architecture](docs/ARCHITECTURE.md) for planned boundaries and
[testing](docs/TESTING.md) for current structural verification. Application launch
instructions will be added with the working Phase 1 entry point.
