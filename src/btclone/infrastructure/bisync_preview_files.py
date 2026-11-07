"""Private disposable comparison state for rclone's check-only dry-runs."""

import hashlib
import threading
from pathlib import Path
from uuid import UUID

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.owned_files import dispose_leaf, held_directory, held_file
from btclone.infrastructure.paths import prepare_private_directory, verify_leaf


def check_only_copies(
    source: Path,
    destination: Path,
    evidence: tuple[tuple[str, str], ...],
    cancel: threading.Event,
) -> None:
    """Copy the pinned retained files under their real names, never hard-link them.

    Rclone checks --check-sync=only before switching to dry listing names and
    may rename actual listings on an error. Only this private copy is writable
    by that preview. Exclusive leaves, held source identities and streamed hash
    verification reject changed evidence without publishing a review.
    Partial copies are retired on preparation failure; after success the caller
    retains ownership until the child exits and the copies can be retired.
    """
    prepare_private_directory(destination.parent)
    if destination.exists():
        raise OperationError(Issue.STATE_STORAGE)
    prepare_private_directory(destination)
    try:
        for name, expected in evidence:
            path = source / name
            verify_leaf(path)
            digest = hashlib.sha256()
            with (
                held_file(path),
                path.open("rb") as reader,
                (destination / name).open("xb") as writer,
            ):
                while True:
                    if cancel.is_set():
                        raise OperationError(Issue.CANCELLED)
                    block = reader.read(65536)
                    if not block:
                        break
                    writer.write(block)
                    digest.update(block)
            if digest.hexdigest() != expected:
                raise OperationError(Issue.TRANSFER_REVIEW)
        if cancel.is_set():
            raise OperationError(Issue.CANCELLED)
    except Exception:
        dispose_preview(destination)
        raise


def dispose_preview(directory: Path) -> None:
    """Retire only regular private leaves after the owned child has exited.

    No recursive deletion or link traversal: unexpected directories/links are
    retained and reported. Native held-handle deletion keeps ancestor identity
    pinned. This is also safe for an incompletely prepared copy.
    """
    try:
        directory.lstat()
    except FileNotFoundError:
        return
    prepare_private_directory(directory)
    with held_directory(directory):
        for path in directory.iterdir():
            verify_leaf(path)
            dispose_leaf(path)
    dispose_leaf(directory, directory=True)


def cleanup_previews(state_directory: Path) -> None:
    """Startup only: retire abandoned previews, never durable Bisync state."""
    root = state_directory / "bisync-previews"
    if not root.exists():
        return
    prepare_private_directory(root)
    for path in root.iterdir():
        try:
            valid = str(UUID(path.name)) == path.name
        except ValueError:
            valid = False
        if not valid:
            raise OperationError(Issue.STATE_STORAGE)
        dispose_preview(path)
