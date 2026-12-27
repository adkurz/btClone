"""Directory picker paths and navigation, independent of the native controls."""

from dataclasses import dataclass, field
from enum import Enum, auto

from btclone.domain.models import Issue, OperationError

# Count Unicode characters in the path alone, excluding the "remote:" prefix.
MAX_REMOTE_PATH = 32_768


def checked_path(value: str, *, absolute: bool = False) -> str:
    """Transfer roots are relative. Mount and Crypt paths may start at /."""
    if len(value) > MAX_REMOTE_PATH or value.startswith("//"):
        raise OperationError(Issue.REMOTE_INPUT)
    prefix = "/" if absolute and value.startswith("/") else ""
    parts = value.strip("/")
    if parts:
        for name in parts.split("/"):
            check_name(name)
    return prefix + parts


def check_name(name: str) -> None:
    """Never let an untrusted child redirect a request to another path."""
    if (
        name in {"", ".", ".."}
        or len(name) > MAX_REMOTE_PATH
        or any(c in "/\\:" or ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in name)
    ):
        raise OperationError(Issue.REMOTE_INPUT)


def child(path: str, name: str) -> str:
    check_name(name)
    result = (path + "/" if path not in {"", "/"} else path) + name
    if len(result) > MAX_REMOTE_PATH:
        raise OperationError(Issue.REMOTE_INPUT)
    return result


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
            self.forward.append(origin)
            return self.back.pop().selection
        self.back.append(origin)
        del self.back[:-100]
        if direction == Direction.FORWARD:
            return self.forward.pop().selection
        self.forward.clear()
        if parent(previous.path) == directory.path:
            return previous.path.rsplit("/", 1)[-1]
        return ""
