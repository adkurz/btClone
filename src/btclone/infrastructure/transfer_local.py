"""Bounded, read-only inspection of local transfer trees; never follow links."""

import os
import stat
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pywintypes

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.config_files import validate_components
from btclone.infrastructure.dependencies import local_absolute

MAX_ENTRIES = 250_000
MAX_PENDING = 4096
MAX_DEPTH = 256
SCAN_SECONDS = 30


def local_root(value: str, *, allow_drive_root: bool = False) -> Path:
    """Require the ordinary local namespace for direct and wrapped endpoints.

    Extended/device/UNC paths must not reach filesystem inspection or lexical
    containment checks: an extended path can name protected ordinary storage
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


def require_local_options(fields: dict[str, str]) -> None:
    """Refuse following/materializing links without rewriting backend settings."""
    for key in ("copy_links", "links"):
        # Go's false spellings, including the unset/default value. Unknown
        # spellings are not proof that link traversal is disabled.
        if fields.get(key, "") not in {"", "0", "f", "F", "FALSE", "false", "False"}:
            raise OperationError(Issue.TRANSFER_INPUT)


def validate_trees(
    roots: tuple[str, ...], cancel: threading.Event | None = None
) -> None:
    """Check all local roots under one work/time budget before a transfer launch.

    This rejects existing reparse points, including dangling links and excluded
    subtrees, without reading file data. Repeat under the executable lease before
    the final configuration check and Popen. It is an observation, not a namespace lock:
    independent writers must remain stopped throughout the operation.
    """
    deadline, remaining = time.monotonic() + SCAN_SECONDS, MAX_ENTRIES

    def check() -> None:
        if cancel is not None and cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if time.monotonic() >= deadline:
            raise OperationError(Issue.TRANSFER_INPUT)

    try:
        for value in dict.fromkeys(roots):
            check()
            root = local_root(value)
            _validate_ancestors(root, check)
            try:
                info = root.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(info.st_mode):
                raise OperationError(Issue.TRANSFER_INPUT)
            pending = [(root, 0)]
            while pending:
                check()
                directory, depth = pending.pop()
                if directory.lstat().st_file_attributes & 0x400:
                    raise OperationError(Issue.TRANSFER_INPUT)
                with os.scandir(directory) as entries:
                    for entry in entries:
                        check()
                        remaining -= 1
                        if remaining < 0:
                            raise OperationError(Issue.TRANSFER_INPUT)
                        info = entry.stat(follow_symlinks=False)
                        if info.st_file_attributes & 0x400:
                            raise OperationError(Issue.TRANSFER_INPUT)
                        if stat.S_ISDIR(info.st_mode):
                            if depth >= MAX_DEPTH or len(pending) >= MAX_PENDING:
                                raise OperationError(Issue.TRANSFER_INPUT)
                            pending.append((Path(entry.path), depth + 1))
        check()
    except OSError as exc:
        # No child paths or OS exception strings cross the safe-error boundary.
        raise OperationError(Issue.TRANSFER_INPUT) from exc


def _validate_ancestors(root: Path, check: Callable[[], None]) -> None:
    """Missing destinations remain allowed; dangling reparse ancestors never do."""
    # Missing destinations/backups are allowed, but not beneath a
    # dangling or newly introduced reparse ancestor.
    for ancestor in (*reversed(root.parents), root):
        check()
        try:
            info = ancestor.lstat()
        except FileNotFoundError:
            continue
        if info.st_file_attributes & 0x400:
            raise OperationError(Issue.TRANSFER_INPUT)
