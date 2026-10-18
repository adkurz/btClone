"""Bind retained writes to immutable launch inputs without storing backend secrets."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from btclone.domain.configuration import LaunchContext
from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import MountProfile
from btclone.infrastructure.config_environment import operation_environment
from btclone.infrastructure.mount_store import MountStore


def fingerprint(
    context: LaunchContext,
    profile: MountProfile,
    definitions: dict[str, dict[str, str]],
    lineage: tuple[str, ...],
) -> str:
    """Hash the entire contacted chain, including unknown fields and credentials.

    Description is presentation metadata. Every other change, including tokens,
    fails closed: generic backend metadata cannot prove account equivalence.
    Protection/password generations are deliberately absent; they do not select
    the filesystem. Only the digest is persisted in the private mount database.
    """
    binding = context.binding
    value = (
        context.executable,
        context.executable_hash,
        binding.path,
        binding.cwd,
        binding.location_context,
        tuple(sorted(operation_environment(binding.location_context).items())),
        asdict(profile),
        [
            (name, {k: v for k, v in definitions[name].items() if k != "description"})
            for name in lineage
        ],
    )
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=True).encode("utf-8")
    ).hexdigest()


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
            or len(value) > 4096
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
    if Path(paths[0]) == Path(paths[1]):
        raise OperationError(Issue.MOUNT_IDENTITY)
    return paths[0], paths[1]


def require_recovery(store: MountStore, identity: str, value: str, cache: Path) -> None:
    """Check recorded namespaces before rclone can create an empty replacement."""
    paths = store.require_identity(identity, value)
    if paths is not None:
        cache_paths(
            {"diskCache": dict(zip(("path", "pathMeta"), paths, strict=True))}, cache
        )
        if any(not Path(p).is_dir() for p in paths):
            raise OperationError(Issue.MOUNT_IDENTITY)
