"""Session-only preview records; affected side is independent of transfer direction."""

from dataclasses import dataclass
from enum import StrEnum


class PreviewSide(StrEnum):
    SOURCE = "source"
    DESTINATION = "destination"


class PreviewType(StrEnum):
    FILE = "file"
    DIRECTORY = "directory"


class PreviewAction(StrEnum):
    CREATE = "create"
    OVERWRITE = "overwrite"
    DELETE = "delete"
    REMOVE_SOURCE = "remove_source"
    CONTAINS = "contains"
    METADATA = "metadata"


def preview_path(value: str) -> str:
    """Keep paths as data, refusing ambiguous report framing and traversal.

    Control/format characters cannot be represented safely in the line report or
    native review. Refuse the preview rather than silently changing the filename.
    """
    import unicodedata

    if (
        not value
        or len(value.encode("utf-8")) > 32768
        or value.startswith("/")
        or "\\" in value
        or any(part in ("", ".", "..") for part in value.split("/"))
        or any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in value)
    ):
        raise ValueError("Unrepresentable preview path")
    return value


@dataclass(frozen=True)
class PreviewEntry:
    path: str
    side: PreviewSide
    action: PreviewAction
    kind: PreviewType = PreviewType.FILE
    size: int | None = None

    def __post_init__(self) -> None:
        preview_path(self.path)
        if (
            type(self.side) is not PreviewSide
            or type(self.action) is not PreviewAction
            or type(self.kind) is not PreviewType
            or (
                self.size is not None
                and (type(self.size) is not int or not 0 <= self.size <= 2**63 - 1)
            )
            or (self.kind == PreviewType.DIRECTORY and self.size is not None)
        ):
            raise ValueError("Invalid preview entry")

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class PreviewQuery:
    search: str = ""
    action: PreviewAction | None = None
    kind: PreviewType | None = None
    side: PreviewSide | None = None
    sort: str = "name"
    descending: bool = False

    def __post_init__(self) -> None:
        if (
            len(self.search) > 1024
            or self.sort not in {"name", "path", "side", "action", "kind"}
            or (self.action is not None and type(self.action) is not PreviewAction)
            or (self.kind is not None and type(self.kind) is not PreviewType)
            or (self.side is not None and type(self.side) is not PreviewSide)
            or type(self.descending) is not bool
        ):
            raise ValueError("Invalid preview query")


@dataclass(frozen=True)
class PreviewPage:
    offset: int
    total: int
    filtered: int
    entries: tuple[PreviewEntry, ...]
    complete: bool
