# Architecture decisions

- [0001: Native runtime and bounded dependency discovery](0001-phase1-runtime.md)
- [0002: External dependency detection and selection](0002-dependency-installation.md)
- [0003: Direct configurations, credentials and recoverable mutations](0003-configurations-and-recovery.md)

- [0004: Dynamic remotes and same-mode candidate mutations](0004-dynamic-remotes.md)

- [0005: Crypt, OAuth and transactional dependency graphs](0005-crypt-oauth-and-dependencies.md)
- [0006: Real mounts and conservative stopping](0006-real-mounts.md)
- [0007: Bounded mount recovery and coordinated configuration maintenance](0007-mount-resilience.md)
- [0008: Desktop lifetime, login mounts and reviewable Activity](0008-desktop-integration.md)
- [0009: Explicitly reviewed rclone directory transfers](0009-transfers.md)
- [0010: Durable schedules, VFS diagnostics and portable upgrades](0010-scheduling-maintenance.md)
- [0011: Bisync in transfer profiles with rclone defaults](0011-bisync.md)
- [0012: Separate orchestration stages and enforce a complexity budget](0012-orchestration-complexity.md)

The [implementation plan](../IMPLEMENTATION_PLAN.md) and
[AGENTS.md](../../AGENTS.md) remain authoritative. ADRs record decisions;
current verification follows [Testing](../TESTING.md), with accepted scope in
[project status](../PHASE_STATUS.md).
