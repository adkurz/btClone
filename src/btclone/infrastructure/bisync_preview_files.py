"""Private disposable files for Bisync previews."""

import hashlib
import sqlite3
import threading
from pathlib import Path
from uuid import UUID

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import identity
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.owned_files import dispose_leaf, held_directory, held_file
from btclone.infrastructure.paths import prepare_private_directory, verify_leaf


class BisyncCopyIndex:
    """Look up skipped copies without keeping their paths in memory.

    The transfer lock serializes access across the log drainer and the worker.
    The private file uses the same name and startup cleanup as one-way catalogs.
    """

    def __init__(self, state_directory: Path, run_id: str) -> None:
        identity(run_id)
        self.path = state_directory / "transfer-previews" / (run_id + ".sqlite3")
        self._db: sqlite3.Connection | None = None
        self._created = False

    def add(self, path: str) -> None:
        """Store an already validated relative path, coalescing duplicate copies."""
        try:
            db = self._db
            if db is None:
                prepare_private_directory(self.path.parent)
                write_private(self.path, b"")
                self._created = True
                db = self._db = sqlite3.connect(
                    self.path.as_uri() + "?mode=rw",
                    uri=True,
                    timeout=2,
                    check_same_thread=False,
                )
                # This private index is discarded even on success. A single
                # write transaction needs neither a recovery journal nor a commit.
                db.execute("PRAGMA journal_mode=OFF")
                db.execute("PRAGMA cache_size=-2048")
                db.execute("CREATE TABLE copies (path TEXT PRIMARY KEY) WITHOUT ROWID")
            db.execute("INSERT OR IGNORE INTO copies VALUES (?)", (path,))
        except sqlite3.Error as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc

    def matches(self, path: str, *, directory: bool) -> bool:
        """Use a case-sensitive key or a prefix range ending before the next sibling."""
        if self._db is None:
            return False
        try:
            if directory:
                # BINARY collation orders '/' immediately before '0'. The range
                # includes only strict descendants, not the directory or siblings.
                row = self._db.execute(
                    "SELECT 1 FROM copies WHERE path >= ? AND path < ? LIMIT 1",
                    (path + "/", path + "0"),
                ).fetchone()
            else:
                row = self._db.execute(
                    "SELECT 1 FROM copies WHERE path = ?", (path,)
                ).fetchone()
        except sqlite3.Error as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc
        return row is not None

    def close(self) -> None:
        """Close the owner connection and remove just this run's private index."""
        try:
            if self._db is not None:
                self._db.close()
                self._db = None
            if self._created:
                verify_leaf(self.path)
                self.path.unlink(missing_ok=True)
                self._created = False
        except (sqlite3.Error, OSError) as exc:
            raise OperationError(Issue.STATE_STORAGE) from exc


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
