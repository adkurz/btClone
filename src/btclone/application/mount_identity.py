"""Validate actual rclone cache locations without binding recovery to launch inputs."""

from pathlib import Path
from typing import Any, cast

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.mount_store import MAX_VFS_PATH, MountStore


def cache_paths(stats: dict[str, Any], cache: Path) -> tuple[str, str]:
    """Use rclone's reported OS paths; never reconstruct its namespace encoding."""
    raw = stats.get("diskCache")
    if not isinstance(raw, dict):
        raise OperationError(Issue.MOUNT_IDENTITY)
    disk = cast(dict[str, Any], raw)
    paths: list[str] = []
    # rclone returns extended Windows paths. Path strips no prefix itself.
    for key in ("path", "pathMeta"):
        value = disk.get(key)
        if (
            not isinstance(value, str)
            or not value
            or len(value) > MAX_VFS_PATH
            or "\0" in value
        ):
            raise OperationError(Issue.MOUNT_IDENTITY)
        path = Path(value.removeprefix("\\\\?\\"))
        if (
            not path.is_absolute()
            or ".." in path.parts
            or not path.is_relative_to(cache)
            or path == cache
        ):
            raise OperationError(Issue.MOUNT_IDENTITY)
        paths.append(str(path))
    data, metadata = map(Path, paths)
    if data.is_relative_to(metadata) or metadata.is_relative_to(data):
        raise OperationError(Issue.MOUNT_IDENTITY)
    return paths[0], paths[1]


def require_recovery(store: MountStore, identity: str, cache: Path) -> None:
    """Check recorded namespaces before rclone can create an empty replacement."""
    paths = store.recorded_cache_paths(identity)
    if paths is not None:
        cache_paths(
            {"diskCache": dict(zip(("path", "pathMeta"), paths, strict=True))}, cache
        )
        if any(not Path(p).is_dir() for p in paths):
            raise OperationError(Issue.MOUNT_IDENTITY)
