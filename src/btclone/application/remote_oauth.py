"""Candidate-only browser authorization and explicit reauthorization."""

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
    *,
    defer_save: bool = False,
) -> RemoteResult:
    """Renew authorization on a candidate through the regular setup protocol.

    The explicit reauthorization action already answers rclone's initial
    refresh-token question. Other provider choices and retries require input.
    GUI callers defer publication until the shared assistant's explicit Save.
    """
    binding, _, _ = service.snapshot()
    service.selected(remote, binding)
    provider = service.provider(binding, remote.backend)
    if "token" not in {o.name for o in provider.options}:
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
    result = service.begin(
        remote.name,
        remote.backend,
        parameters if parameters is not None else {},
        remote,
        removed,
        defer_save=defer_save,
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
