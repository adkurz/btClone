# Development script boundary

No executable scripts exist yet. Phase 1 introduces documented toolchain,
quality, localization, and standalone packaging smoke commands for CPython 3.14
and the latest stable wxPython release, with exact dependency locking.
Add scripts together with their real behavior
and validation; do not create success-only placeholders.

Application packaging must exclude external rclone/WinFsp payloads, test fixtures,
and secret-bearing local artifacts.
