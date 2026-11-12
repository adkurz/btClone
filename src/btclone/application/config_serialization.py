"""A narrow lease around complete application workflows, not individual file I/O."""

from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, Concatenate
from uuid import NAMESPACE_URL, uuid5

from btclone.infrastructure.config_lock import config_lease

if TYPE_CHECKING:
    from btclone.application.config_transactions import ConfigTransactions


def serialized[T, **P](
    operation: Callable[Concatenate[ConfigTransactions, P], T],
) -> Callable[Concatenate[ConfigTransactions, P], T]:
    @wraps(operation)
    def wrapped(self: ConfigTransactions, /, *args: P.args, **kwargs: P.kwargs) -> T:
        active = self.repository.active()
        identity = (
            active.config_id
            if active
            else str(uuid5(NAMESPACE_URL, str(self.repository.directory)))
        )
        with config_lease(identity):
            return operation(self, *args, **kwargs)

    return wrapped


def quiescent[T, **P](
    operation: Callable[Concatenate[ConfigTransactions, P], T],
) -> Callable[Concatenate[ConfigTransactions, P], T]:
    """Serialize operations that replace or switch the active configuration."""

    @serialized
    @wraps(operation)
    def wrapped(self: ConfigTransactions, /, *args: P.args, **kwargs: P.kwargs) -> T:
        self.service.require_quiescent()
        return operation(self, *args, **kwargs)

    return wrapped
