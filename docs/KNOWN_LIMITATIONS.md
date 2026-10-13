# Known limitations

Phases 1–2 implementation is complete; acceptance is pending.

- Manual NVDA and JAWS checks have not been performed. Neither screen reader was
  running during verification. Automated label/focus/dialog tests are not speech
  acceptance. Packaged keyboard, 100/150/200% scaling and high-contrast checks
  remain release gates; see [the manual script](PHASE1_ACCESSIBILITY.md).
- Standalone smoke ran on this development Windows machine. A disposable clean
  machine with neither dependency and other Windows accounts has not been
  manually tested. The artifact is unsigned.
- The current package is PyInstaller Onedir; deploy the executable and complete
  `_internal` directory together. Builds require a fresh output root and refuse
  previous/incomplete destinations. Retained `build.incomplete` means the build
  must not be delivered. Phase 3's real credential/password-helper acceptance
  remains unrun; backend inclusion alone is not that evidence.
- No Git remote is configured. Manual-dispatch CI exists but hosted execution is
  pending; nothing was pushed or published.
- Discovery/version checks establish only Phase 1 capabilities. SHA-256 is a
  change detector, not verified release provenance. No config/RC/mount API minimum
  has been established. Phase 2 assisted artifacts additionally have reviewed
  release provenance; arbitrary discovered hashes remain change detectors.
  WinFsp presence is not a successful filesystem mount.
- State requires local NTFS, no reparse ancestors, and restricted current-user/
  SYSTEM permissions. Unsafe/corrupt state blocks startup with selectable recovery
  guidance; it is never reset silently. Preserve bytes and backups before manual
  recovery. Sensitive artifacts/config recovery need Phase 3 acceptance evidence.
- The labeled build-environment SBOM includes development tools; it does not
  imply that all listed tools ship in the standalone application.
- Bandit reports three reviewed low-severity subprocess hints (B404/B603), with no
  medium/high finding. See the phase report for rationale.
- Phase 2 real WinFsp installation/UAC/license/cancel/rollback/reboot acceptance
  requires disposable Windows environments and has not run. Native trust and
  packaged helper verification do not prove actual driver installation.
- Unknown MSI launches remain blocked until the original installer finishes and
  an observed Windows restart allows safe reconciliation. Missing boot/process
  evidence or changed/unreadable runtime keeps evidence and blocks repeat installs.
  An uncertain rclone commit resolves only when its exact destination/version/hash
  is established; conflicting external files are preserved for manual investigation.
- Network verification is intentionally strict: no environment proxies, alternate
  hosts, insecure TLS, trust-offline fallback or automatic source/version updates.
  Enterprise proxy-only environments may require manual dependency installation.
- Phases 3–10 remain not started. No config/credential changes, remote management,
  mounting, tray, transfers or schedules are offered.

Missing/damaged catalogs fall back to English with a diagnostic and constitute
a release failure. Arbitrary upstream metadata translation is future scope.
