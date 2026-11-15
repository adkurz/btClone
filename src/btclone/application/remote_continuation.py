"""Provider continuation steps; RemoteService retains all state/resource owners."""

import time
from typing import TYPE_CHECKING

from btclone.application.remote_safety import question_supported
from btclone.application.remote_setup_state import setup_question
from btclone.domain.configuration import ConfigBinding
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import RemoteResult
from btclone.infrastructure.provider_metadata import text
from btclone.infrastructure.remote_setup_errors import setup_error

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService


def step(
    service: RemoteService,
    binding: ConfigBinding,
    route: str,
    answer: str | None = None,
) -> RemoteResult:
    """Run one bounded step with scoped RC and token-safe question construction."""
    setup = service.setup
    if setup is None:
        raise OperationError(Issue.REMOTE_SETUP)
    if service.auth_cancel.is_set():
        raise OperationError(Issue.CANCELLED)
    if setup.steps >= 1024 or time.monotonic() - setup.started > 600:
        raise OperationError(Issue.TIMEOUT)
    setup.steps += 1
    opts: dict[str, object] = {"nonInteractive": True, "obscure": True}
    if setup.ask_all and answer is None:
        opts["all"] = True
    if answer is not None:
        opts.update({"continue": True, "state": setup.state, "result": answer})
    values: dict[str, object] = {
        "name": setup.name,
        "parameters": {
            key: value
            for key, value in setup.parameters_for_step(answer).items()
            if answer is None or key.startswith("config_")
        },
        "opt": opts,
    }
    if route == "config/create":
        values["type"] = setup.provider.name
    with service.controller(binding).running() as rc:
        if (
            answer is not None
            and setup.question
            and setup.question.option.password
            and setup.state.startswith("*all-set,")
        ):
            # Rclone's *all-set continuation stores Result directly. Use
            # its real RC obscure operation, never CLI secret arguments.
            encoded = text(
                rc.call("core/obscure", {"clear": answer}).get("obscured"), 524288
            )
            if not encoded:
                raise OperationError(Issue.REMOTE_SETUP)
            opts["result"] = encoded
        if setup.removed and answer is None:
            rc.call("config/unset", {"name": setup.name, "keys": list(setup.removed)})
        if (
            answer is not None
            and setup.question
            and setup.question.option.name == "config_is_local"
            and answer == "true"
        ):
            from btclone.application.remote_oauth import authorize

            raw = authorize(service, rc, values, setup)
        else:
            raw = rc.call(route, values)
    state = text(raw.get("State", ""), 32768)
    error = text(raw.get("Error", ""))
    if state and service.auth_cancel.is_set():
        raise OperationError(Issue.CANCELLED)
    option = raw.get("Option")
    # ConfigError can name a continuation state without supplying a question.
    if error and (not state or option is None):
        raise setup_error(error)
    if answer is not None and not error:
        setup.accept_answer(answer)
    if state:
        question = setup_question(option, bool(error), backend=setup.provider.name)
        question_supported(state, question.option.name)
        setup.state = state
        setup.question = question
        return RemoteResult(question=setup.question)
    return service.finish(setup)
