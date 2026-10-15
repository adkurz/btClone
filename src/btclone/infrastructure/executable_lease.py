"""Reuse a hash only while the exact executable and its ancestors stay held."""

import threading
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import dependencies
from btclone.infrastructure.owned_files import held_file


@dataclass
class _Lease:
    path: Path
    sha256: str
    owner: int
    active: bool = True


_current: ContextVar[_Lease | None] = ContextVar("executable_lease", default=None)


@contextmanager
def executable_lease(
    path: Path, sha256: str, cancel: threading.Event
) -> Generator[Path]:
    """Validate once per synchronous operation, never cache an unheld hash.

    The Windows handles deny writing/replacing the executable and renaming its
    ancestors. Nested calls can therefore share validation until the outermost
    handle closes. Copied contexts cannot reuse an expired or other-thread lease.
    A different path/hash always receives an independent held validation.
    """
    if cancel.is_set():
        raise OperationError(Issue.CANCELLED)
    current = _current.get()
    owner = threading.get_ident()
    if (
        current is not None
        and current.active
        and current.owner == owner
        and current.path == path
        and current.sha256 == sha256
    ):
        yield path
        return
    with held_file(path):
        if dependencies.fingerprint(path, cancel)[0] != sha256:
            raise OperationError(Issue.CHANGED)
        lease = _Lease(path, sha256, owner)
        token = _current.set(lease)
        try:
            yield path
        finally:
            lease.active = False
            _current.reset(token)
