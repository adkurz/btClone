"""Candidate-only browser authorization and explicit reauthorization."""

from typing import TYPE_CHECKING, Any

from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.domain.remotes import Remote, RemoteResult
from rclone_manager.infrastructure.oauth_jobs import authorization_job

if TYPE_CHECKING:
    from rclone_manager.application.remotes import RemoteService, Setup
    from rclone_manager.infrastructure.config_rc import ConfigController


def authorize(
    service: RemoteService, rc: ConfigController, values: dict[str, Any], setup: Setup
) -> dict[str, Any]:
    return authorization_job(
        rc,
        values,
        service.auth_cancel,
        setup.started + 600,
        service.auth_urls.put_nowait,
    )


def reauthorize(service: RemoteService, remote: Remote) -> RemoteResult:
    binding, _, _ = service.snapshot()
    service.selected(remote, binding)
    provider = service.provider(binding, remote.backend)
    if "token" not in {o.name for o in provider.options}:
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    return service.begin(remote.name, remote.backend, {}, remote)


def commit_authorization(service: RemoteService) -> None:
    """Linearize cancellation against commit start; hold no I/O under this lock."""
    with service.auth_gate:
        if service.auth_cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        service.auth_committing.set()


def request_cancel(service: RemoteService) -> bool:
    """GUI-safe pure state transition. Once saving starts, await its real outcome."""
    with service.auth_gate:
        if service.auth_committing.is_set():
            return False
        service.auth_cancel.set()
        return True
