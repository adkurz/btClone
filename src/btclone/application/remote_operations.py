"""Hold the selected executable only for a synchronous remote worker operation."""

from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import TYPE_CHECKING, Concatenate

from btclone.domain.models import Issue, OperationError, State
from btclone.infrastructure.executable_lease import executable_lease

if TYPE_CHECKING:
    from btclone.application.remotes import RemoteService
    from btclone.infrastructure.config_rc import ConfigController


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


def apply_definition(
    rc: ConfigController,
    name: str,
    before: dict[str, str] | None,
    after: dict[str, str],
) -> None:
    """Apply approved stored values to a private candidate through rclone RC.

    Never answer a new provider question or refresh an already reviewed token.
    The caller verifies the complete candidate with a fresh read before writing.
    """
    fields = {key: value for key, value in after.items() if key != "type"}
    values: dict[str, object] = {
        "name": name,
        "opt": {"nonInteractive": True, "noObscure": True},
    }
    if before is None:
        route = "config/create"
        values["type"] = after["type"]
    else:
        route = "config/update"
        removed = before.keys() - after.keys()
        if removed:
            rc.call("config/unset", {"name": name, "keys": sorted(removed)})
        fields = {
            key: value for key, value in fields.items() if before.get(key) != value
        }
        if not fields:
            return
    if after.get("token"):
        fields["config_refresh_token"] = "false"
    values["parameters"] = fields
    result = rc.call(route, values)
    if result.get("State") or result.get("Error"):
        raise OperationError(Issue.REMOTE_UNSUPPORTED)
