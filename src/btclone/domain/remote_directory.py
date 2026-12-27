"""Directory picker paths and navigation, independent of the native controls."""

from dataclasses import dataclass, field
from enum import Enum, auto
from sys import getsizeof

from btclone.domain.models import Issue, OperationError


def checked_path(value: str, *, absolute: bool = False) -> str:
    """Transfer roots are relative. Mount and Crypt paths may start at /."""
    if value.startswith("//"):
        raise OperationError(Issue.REMOTE_INPUT)
    prefix = "/" if absolute and value.startswith("/") else ""
    parts = value.strip("/")
    if parts:
        for name in parts.split("/"):
            check_name(name)
    return prefix + parts


def check_name(name: str) -> None:
    """Never let an untrusted child redirect a request to another path."""
    if name in {"", ".", ".."} or any(
        c in "/\\:" or ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in name
    ):
        raise OperationError(Issue.REMOTE_INPUT)


def child(path: str, name: str) -> str:
    check_name(name)
    return (path + "/" if path not in {"", "/"} else path) + name


def parent(path: str) -> str:
    return path.rpartition("/")[0] or ("/" if path.startswith("/") else "")


@dataclass(frozen=True)
class Directory:
    path: str
    names: tuple[str, ...]
    can_create: bool | None


class Direction(Enum):
    OPEN = auto()
    BACK = auto()
    FORWARD = auto()


@dataclass(frozen=True)
class Visit:
    path: str
    selection: str = ""


_HISTORY_BYTES = 32 * 1024 * 1024


def _remember(visits: list[Visit], origin: Visit) -> None:
    """Keep the most recent contiguous history within a per-direction budget."""
    visits.append(origin)
    del visits[:-100]
    remaining = _HISTORY_BYTES
    for index in reversed(range(len(visits))):
        item = visits[index]
        remaining -= getsizeof(item.path) + getsizeof(item.selection)
        if remaining < 0:
            del visits[: index + 1]
            break


@dataclass
class Navigation:
    """Commit a history step only after the requested location was loaded."""

    current: Directory | None = None
    back: list[Visit] = field(default_factory=list)
    forward: list[Visit] = field(default_factory=list)

    def arrive(self, directory: Directory, selected: str, direction: Direction) -> str:
        previous = self.current
        self.current = directory
        if previous is None:
            return ""
        if previous.path == directory.path:
            return selected
        origin = Visit(previous.path, selected)
        if direction == Direction.BACK:
            _remember(self.forward, origin)
            return self.back.pop().selection
        _remember(self.back, origin)
        if direction == Direction.FORWARD:
            return self.forward.pop().selection
        self.forward.clear()
        if parent(previous.path) == directory.path:
            return previous.path.rsplit("/", 1)[-1]
        return ""
