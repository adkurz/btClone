"""Worker-owned workload checks with independent mount and transfer owners."""

from dataclasses import dataclass
from typing import Protocol

from btclone.domain.models import Issue, OperationError


class TransferWorkloads(Protocol):
    """Live activity and durable remote references of the transfer service."""

    def active(self) -> bool: ...

    def remote_referenced(self, config: str, remote: str) -> bool: ...


class MountWorkloads(TransferWorkloads, Protocol):
    """Mount checks also distinguish live processes from retained recovery."""

    def running(self) -> bool: ...

    def remote_recovering(self, config: str, remote: str) -> bool: ...


@dataclass
class WorkloadGuards:
    """One current owner per service; construction order cannot erase its peer.

    Services attach only after initialization. Checks run on the serialized
    worker and propagate read failures rather than infer that work is absent.
    No historical callback chains or configuration/credential values are kept.
    """

    mounts: MountWorkloads | None = None
    transfers: TransferWorkloads | None = None

    def require_idle_mount_owner(self) -> None:
        """A replacement must not detach ownership of a live mount process."""
        if self.mounts is not None and self.mounts.active():
            raise OperationError(Issue.MOUNT_BUSY)

    def require_idle_transfer_owner(self) -> None:
        """Check before recovery/cleanup can alter an existing transfer's state."""
        if self.transfers_active():
            raise OperationError(Issue.TRANSFER_BUSY)

    def active(self) -> bool:
        return bool(
            (self.mounts is not None and self.mounts.active())
            or self.transfers_active()
        )

    def transfers_active(self) -> bool:
        return self.transfers is not None and self.transfers.active()

    def running_mounts(self) -> bool:
        return self.mounts is not None and self.mounts.running()

    def remote_referenced(self, config: str, remote: str) -> bool:
        return bool(
            (self.mounts is not None and self.mounts.remote_referenced(config, remote))
            or (
                self.transfers is not None
                and self.transfers.remote_referenced(config, remote)
            )
        )

    def remote_recovering(self, config: str, remote: str) -> bool:
        return self.mounts is not None and self.mounts.remote_recovering(config, remote)
