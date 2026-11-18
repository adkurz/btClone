"""Hold the selected executable only for a synchronous remote worker operation."""

import re
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Concatenate

from btclone.domain.configuration import LaunchContext
from btclone.domain.models import Issue, OperationError, State
from btclone.infrastructure.config_runtime import command
from btclone.infrastructure.executable_lease import executable_lease

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService


def verified_operation[T, **P](
    operation: Callable[Concatenate[RemoteService, P], T],
) -> Callable[Concatenate[RemoteService, P], T]:
    """Release on return/error, including before waiting for the next UI answer."""

    @wraps(operation)
    def wrapped(self: RemoteService, /, *args: P.args, **kwargs: P.kwargs) -> T:
        selected = self.service.executable
        if selected is None or selected.state != State.READY:
            raise OperationError(Issue.CHECK_FAILED)
        with executable_lease(
            Path(selected.path), selected.sha256, self.service.cancel
        ):
            return operation(self, *args, **kwargs)

    return wrapped


def copy_remote(
    context: LaunchContext, action: str, source: str, destination: str, cancel: Event
) -> None:
    """Drive rclone's own section copy/rename. RC has no equivalent route.

    Match each prompt before answering. In particular, never feed a name into
    the shell editor's command menu or guess an index from an earlier file read.
    Only the two selected public names go through stdin. The bounded output
    stays in memory and is never presented as diagnostics.
    """
    menu = rb"(?m)^q\) Quit config\r?\n"
    select = rb"(?m)^[ ]*(\d+) > " + re.escape(source.encode("utf-8")) + rb"\r?\n"
    prompt = (
        f'Enter new name for "{source}" remote.'
        if action == "rename"
        else f'Enter name for copy of "{source}" remote.'
    )
    expected = (
        re.escape(prompt.encode("utf-8")) + rb"\r?\nEnter name for new remote\.\r?\n"
    )
    patterns = [menu, select, expected, menu]
    responses = [
        b"r\n" if action == "rename" else b"c\n",
        None,
        destination.encode("utf-8") + b"\n",
        b"q\n",
    ]
    offset = 0
    step = 0

    def respond(output: bytearray) -> bytes | None:
        nonlocal offset, step
        if step == len(patterns):
            return None
        match = re.compile(patterns[step]).search(output, offset)
        if match is None:
            return None
        offset = match.end()
        answer = responses[step]
        step += 1
        return match[1] + b"\n" if answer is None else answer

    command(context, ("config", "edit"), cancel, respond=respond)
    if step != len(patterns):
        raise OperationError(Issue.REMOTE_SETUP)
