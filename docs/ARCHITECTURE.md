# Architecture boundaries

Status: structural preparation only, 2026-10-13. The
[implementation plan](IMPLEMENTATION_PLAN.md) defines behavior and phase scope;
this document describes the initial directory boundaries, not working adapters.

## Dependencies

- `domain` owns pure typed models, validation, errors, and protocols. It must not
  import wx, Windows APIs, subprocess, HTTP clients, or concrete persistence.
- `application` coordinates domain behavior through explicit protocols. It must
  not manipulate wx widgets or depend on concrete platform adapters.
- `infrastructure` implements the protocols for external rclone, Windows,
  persistence, security, and localization. Add these subdirectories as real
  adapters arrive.
- `ui` uses native wx controls and thin controllers calling application services.
  Only the GUI thread may create or modify widgets; blocking work belongs in
  bounded workers with explicit UI dispatch.
- A future composition root will wire real adapters to services and UI. It is
  Phase 1 work and does not exist in this scaffold.

## Requirements retained from the plan

- Use CPython 3.14 x64 and the latest stable wxPython release. Recheck and pin
  the exact wxPython release during Phase 1 setup, with native accessibility and
  standalone packaging evidence for that version.
- rclone and WinFsp remain external dependencies; application artifacts must
  contain neither executable payloads nor installers for them.
- Existing configs are used in place. Default discovery belongs to the selected
  rclone, with one active stable config identity and frozen operation contexts.
- Source, ownership, protection, and readiness are separate concepts. Plaintext
  use requires no keyring access. Encrypted unlock uses the explicit Windows
  backend behind a lazily initialized secret-store boundary.
- Native keyboard and screen-reader behavior are release requirements. Introduce
  controls only with working services, persistent labels, focus behavior, and
  relevant acceptance evidence.
- English source messages and German Babel/gettext catalogs accompany implemented
  workflows. No application messages or catalogs are introduced by this scaffold.
- Unknown results remain unknown; configuration writes, pending mount writes,
  and credential recovery require preservation rather than synthetic success.

These are design constraints, not verified production guarantees. Concrete
modules, database schemas, locks, workers, APIs, and resource handling will be
designed and tested within their assigned phases. Record significant decisions
under [adr](adr/README.md).
