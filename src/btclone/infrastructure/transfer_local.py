"""Normalize local transfer roots and protect recorded VFS caches."""

import sqlite3
import threading
from contextlib import closing
from itertools import chain
from pathlib import Path

import pywintypes
import win32file

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_paths import overlap
from btclone.infrastructure.config_files import validate_components
from btclone.infrastructure.dependencies import local_absolute
from btclone.infrastructure.uninstall_inventory import iter_mount_cache_paths


def local_root(value: str, *, allow_drive_root: bool = False) -> Path:
    """Require the ordinary local namespace for direct and wrapped endpoints.

    Extended/device/UNC paths must not reach filesystem inspection or lexical
    containment checks: an extended path can name a mount cache
    while comparing as disjoint. Reuse the existing local-drive/component policy
    without stripping prefixes or rewriting an externally owned configuration.
    A configured backing drive root may be joined to a subdirectory; effective
    transfer roots must always remain below that drive root.
    """
    try:
        path = local_absolute(value)
        validate_components(path)
        if (not allow_drive_root and path == Path(path.anchor)) or ".." in path.parts:
            raise OperationError(Issue.TRANSFER_INPUT)
        return path
    except (OperationError, ValueError, OSError, pywintypes.error) as exc:
        raise OperationError(Issue.TRANSFER_INPUT) from exc


def protect_mount_caches(
    state: Path, roots: tuple[str, ...], cancel: threading.Event
) -> None:
    """Reject local endpoints that intersect the default or a recorded VFS cache."""
    if not roots:
        return
    try:
        with closing(iter_mount_cache_paths(state)) as caches:
            for cache in chain((state / "mount-cache",), caches):
                if cancel.is_set():
                    raise OperationError(Issue.CANCELLED)
                if any(overlap(root, str(cache)) for root in roots):
                    raise OperationError(Issue.TRANSFER_INPUT)
                # Resolve local aliases such as short names. An offline drive
                # cannot alias an accessible local endpoint in this check.
                if len(cache.drive) == 2 and win32file.GetDriveType(cache.anchor) in (
                    2,
                    3,
                ):
                    physical = str(cache.resolve())
                    if any(overlap(root, physical) for root in roots):
                        raise OperationError(Issue.TRANSFER_INPUT)
    except OperationError as exc:
        if exc.issue in {Issue.CANCELLED, Issue.TRANSFER_INPUT}:
            raise
        raise OperationError(Issue.STATE_STORAGE) from exc
    except (OSError, pywintypes.error, sqlite3.Error, ValueError) as exc:
        raise OperationError(Issue.STATE_STORAGE) from exc
