"""Hold the selected executable only for a synchronous remote worker operation."""

from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import TYPE_CHECKING, Concatenate

from btclone.domain.models import Issue, OperationError, State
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
