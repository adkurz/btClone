"""Provider continuation steps; RemoteService retains all state/resource owners."""

import time
from typing import TYPE_CHECKING

from btclone.application.remote_safety import question_supported
from btclone.application.remote_setup_state import setup_question
from btclone.domain.models import Issue, OperationError
from btclone.domain.remotes import RemoteResult
from btclone.infrastructure.provider_metadata import text

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService


def step(service: RemoteService, route: str, answer: str | None = None) -> RemoteResult:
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
    if (
        answer == "true"
        and setup.question
        and setup.question.option.name == "config_fs_advanced"
    ):
        setup.edit_advanced = True
    # Explicitly opening advanced editing releases those form answer overrides.
    # Rclone retains the candidate values and supplies them as question defaults.
    # Keep overrides released for later steps/rounds: resending them would both
    # skip the questions and overwrite edits made through the continuation.
    advanced = {o.name for o in setup.provider.options if o.advanced}
    parameters = {
        key: value
        for key, value in setup.parameters.items()
        if not (setup.edit_advanced and key in advanced)
    }
    values: dict[str, object] = {
        "name": setup.name,
        "parameters": parameters,
        "opt": opts,
    }
    if route == "config/create":
        values["type"] = setup.provider.name
    with service.controller(service.candidate(setup)).running() as rc:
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

            setup.authorizing = True
            raw = authorize(service, rc, values, setup)
            setup.changed_by_backend.add("token")
        else:
            raw = rc.call(route, values)
    state = text(raw.get("State", ""), 32768)
    error = text(raw.get("Error", ""))
    if state:
        if service.auth_cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        question = setup_question(raw.get("Option"), bool(error))
        question_supported(state, question.option.name)
        setup.state = state
        setup.question = question
        return RemoteResult(question=setup.question)
    if error:
        raise OperationError(Issue.REMOTE_SETUP)
    return service.finish(setup)
