"""Live browser authorization and explicit reauthorization."""

from typing import TYPE_CHECKING, Any

from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import Remote, RemoteResult
from btclone.infrastructure.oauth_jobs import authorization_job

if TYPE_CHECKING:
    from btclone.application.remote_setup_state import Setup
    from btclone.application.remotes import RemoteService
    from btclone.infrastructure.config_rc import ConfigController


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


def reauthorize(
    service: RemoteService,
    remote: Remote,
    parameters: dict[str, str] | None = None,
    removed: tuple[str, ...] = (),
) -> RemoteResult:
    """Answer the refresh prompt implied by the explicit reauthorization action."""
    binding, definitions, _ = service.snapshot()
    service.selected(remote, binding)
    provider = service.provider(binding, definitions[remote.name]["type"])
    if "token" not in {o.name for o in provider.options}:
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    result = service.begin(
        remote.name,
        remote.backend,
        parameters if parameters is not None else {},
        remote,
        removed,
    )
    question = result.question
    if (
        question is not None
        and question.option.name == "config_refresh_token"
        and question.option.kind == "bool"
        and not question.retry
    ):
        return service.answer(question, "true")
    return result


def request_cancel(service: RemoteService) -> None:
    """Request cancellation of the active browser authorization job."""
    service.auth_cancel.set()
