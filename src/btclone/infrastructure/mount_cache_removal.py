"""Permanently discard cache trees after explicit consent."""

from pathlib import Path
from uuid import UUID

import pywintypes

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.mount_store import MountStore
from btclone.infrastructure.owned_files import (
    held_directory,
    owned_entry,
    remove_owned_tree,
)
from btclone.infrastructure.uninstall_inventory import (
    cache_leaf,
    configuration_inventory,
    current_configuration_targets,
    mount_cache_inventory,
)


def _default_locations(root: Path, identity: str) -> set[Path]:
    """Find default caches left when an older profile was bound to another config."""
    if owned_entry(root) is None:
        return set()
    caches = set()
    with held_directory(root):
        for index, child in enumerate(root.iterdir()):
            if index >= 8192:
                raise OperationError(Issue.CLEANUP)
            try:
                if str(UUID(child.name)) != child.name:
                    continue
            except ValueError:
                continue
            candidate = child / identity
            if owned_entry(candidate) is not None:
                caches.add(candidate)
    return caches


def discard_profile_caches(
    store: MountStore, identity: str, target: str, *, keep_profile: bool = False
) -> None:
    """Delete only known private profile leaves while the profile is reserved."""
    state = store.path.parent
    default_root = state / "mount-cache"
    try:
        inventory = mount_cache_inventory(state)
        caches = {path for path in inventory if path.name == identity}
        if not caches:
            raise OperationError(Issue.CLEANUP)
        caches.update(_default_locations(default_root, identity))
        configured, _ = configuration_inventory(state, "btClone")
        protected = {path for paths in configured for path in paths}
        protected.update(current_configuration_targets(configured).values())
        protected.update((state, default_root))
        if Path(target).is_absolute():
            protected.add(Path(target))
        other_caches = inventory - caches
    except (OperationError, OSError, pywintypes.error, ValueError) as exc:
        raise OperationError(Issue.MOUNT_CACHE_REMOVAL) from exc

    # The run stays non-resumable after any interruption, including a failure
    # committing the final database deletion after the files have gone.
    if not keep_profile or store.previous(identity) is not None:
        store.begin_removal(identity)
    try:
        for path in sorted(caches, key=lambda item: (-len(item.parts), item)):
            cache = cache_leaf(str(path))
            # Check ancestors even if the leaf is gone. A replacement junction
            # or inaccessible volume does not prove that the old cache is gone.
            with held_directory(Path(cache.anchor)):
                pass
            if not all(
                owned_entry(parent) is not None for parent in reversed(cache.parents)
            ):
                continue
            with held_directory(cache.parent):
                if owned_entry(cache) is None:
                    continue
                resolved = cache.resolve(strict=True)
                if any(p.is_relative_to(resolved) for p in protected) or any(
                    p.is_relative_to(resolved) or resolved.is_relative_to(p)
                    for p in other_caches
                ):
                    raise OperationError(Issue.CLEANUP)
                if not remove_owned_tree(
                    cache, protected, directory=True, private=True
                ):
                    raise OperationError(Issue.CLEANUP)
    except (
        OperationError,
        OSError,
        pywintypes.error,
        RecursionError,
        ValueError,
    ) as exc:
        raise OperationError(Issue.MOUNT_CACHE_REMOVAL) from exc
    store.complete_removal(identity, keep_profile=keep_profile)
