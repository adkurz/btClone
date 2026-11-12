"""Worker-owned workload checks with independent mount and transfer owners."""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Remote


class TransferWorkloads(Protocol):
    """Live activity and durable remote references of the transfer service."""

    def active(self) -> bool: ...

    def remote_referenced(self, config: str, remote: str) -> bool: ...


class MountWorkloads(TransferWorkloads, Protocol):
    """Mount checks also distinguish live processes from retained recovery."""

    def running(self) -> bool: ...

    def uses_any_remote(self, config: str, names: Collection[str]) -> bool: ...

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

    def require_remote_removal(self, remote: Remote) -> None:
        """Protect running mount dependencies and durable profile references."""
        if self.transfers_active():
            raise OperationError(Issue.REMOTE_DELETE_TRANSFER)
        if self.mounts is not None and self.mounts.uses_any_remote(
            remote.config_id, {remote.name}
        ):
            raise OperationError(Issue.REMOTE_DELETE_MOUNT)
        if self.remote_referenced(remote.config_id, remote.remote_id):
            raise OperationError(Issue.REMOTE_DELETE_PROFILE)

    def require_remote_write(self, config: str, affected: Collection[str]) -> None:
        """Allow additive writes and changes outside owned mount launch chains."""
        if self.transfers_active():
            issue = (
                Issue.REMOTE_CHANGE_TRANSFER
                if affected
                else Issue.REMOTE_CREATE_TRANSFER
            )
            raise OperationError(issue)
        if (
            affected
            and self.mounts is not None
            and self.mounts.uses_any_remote(config, affected)
        ):
            raise OperationError(Issue.REMOTE_CHANGE_MOUNT)

    def remote_recovering(self, config: str, remote: str) -> bool:
        return self.mounts is not None and self.mounts.remote_recovering(config, remote)
