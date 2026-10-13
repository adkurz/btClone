"""Application boundary for explicit installation and read-only reconciliation."""

from rclone_manager.domain.installation import (
    Dependency,
    InstallBackend,
    InstallResult,
    Offer,
    ProgressSink,
)


class InstallationService:
    def __init__(self, backend: InstallBackend) -> None:
        self.backend = backend

    def review(self, dependency: Dependency) -> Offer:
        """Produce an immutable offer; this performs no download/installation."""
        return self.backend.offer(dependency)

    def install(self, consented: Offer, progress: ProgressSink) -> InstallResult:
        return self.backend.install(consented, progress)

    def check(self, progress: ProgressSink) -> None:
        self.backend.reconcile(progress)
