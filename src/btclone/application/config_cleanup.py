"""Keep disposable-file cleanup distinct from the configuration operation."""

from pathlib import Path

from btclone.domain.models import OperationError
from btclone.infrastructure.config_work import dispose_empty_rclone_backups, release
from btclone.infrastructure.owned_files import dispose_leaf


def cleanup_committed(
    root: Path,
    path: Path,
    *,
    expected_sha256: str | None = None,
    remove_directory: bool = False,
    rclone_seed: bool = False,
) -> bool:
    """Return failure without changing an already committed operation's outcome.

    Call only for the exact owned candidate/seed after file validation and durable
    metadata commit. Keep all deletion checks and release provenance ownership on
    every exit. Expected storage failures become a reviewable result; programming
    errors still propagate. Never use this for backups or pending recovery.
    """
    failed = False
    try:
        if remove_directory or rclone_seed:
            dispose_empty_rclone_backups(path)
        dispose_leaf(path, expected_sha256=expected_sha256)
        if remove_directory:
            dispose_leaf(path.parent, directory=True)
    except OperationError, OSError:
        failed = True
    finally:
        try:
            release(root, path)
        except OperationError, OSError:
            failed = True
    return failed
