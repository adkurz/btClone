# Source boundary

This directory reserves the future `rclone_manager` package location. It currently
contains no Python modules and is not an installed or runnable application.

The `domain`, `application`, `infrastructure`, and `ui` boundaries follow
[ARCHITECTURE.md](../../docs/ARCHITECTURE.md). Add concrete modules incrementally
with working behavior and relevant tests. Package initialization and a real
entry point belong to Phase 1.

`resources/locale` reserves the plan's Babel/gettext resource location. Create
the `rclone_manager` POT, German PO, compiled MO, and verified resource lookup
when Phase 1 introduces actual application messages; there are no catalogs yet.
