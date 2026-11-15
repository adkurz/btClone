"""Apply basic remote operations through rclone on the selected file."""

from typing import TYPE_CHECKING

from btclone.application.remote_operations import copy_remote
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Remote, RemoteResult, remote_name
from btclone.infrastructure.config_lock import config_lease

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService


def basic(
    service: RemoteService, action: str, remote: Remote, name: str = ""
) -> RemoteResult:
    if action not in {"duplicate", "rename", "delete"}:
        raise OperationError(Issue.REMOTE_INPUT)
    with config_lease(remote.config_id):
        binding, definitions, _ = service.snapshot()
        service.selected(remote, binding)
        if action != "delete":
            remote_name(name)
            if name in definitions:
                raise OperationError(Issue.REMOTE_INPUT)
        if action == "delete":
            with service.controller(binding).running() as rc:
                rc.call("config/delete", {"name": remote.name})
        else:
            copy_remote(
                service.service.context(binding),
                action,
                remote.name,
                name,
                service.service.cancel,
            )
            if action == "rename":
                current = service.service.definitions(service.service.verified_active())
                if remote.name not in current and name in current:
                    service.identities.rename(remote, name)
        result = service.readback()
        names = {row.name for row in result.remotes}
        if (action != "duplicate" and remote.name in names) or (
            action != "delete" and name not in names
        ):
            raise OperationError(Issue.CONFIG_INVALID)
        return result
