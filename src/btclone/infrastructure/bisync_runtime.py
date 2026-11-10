"""Private durable Bisync listings and a bounded, session-only dry-run report."""

import hashlib
import json
import threading
from bisect import bisect_left
from dataclasses import asdict
from pathlib import Path
from typing import Any

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_preview import preview_path
from btclone.domain.transfers import TransferRun
from btclone.infrastructure.bisync_preview_files import (
    check_only_copies,
    dispose_preview,
)
from btclone.infrastructure.owned_files import held_file
from btclone.infrastructure.paths import prepare_private_directory, verify_leaf
from btclone.infrastructure.transfer_diagnostics import sanitize

MAX_REPORT = 2 * 1024 * 1024
MAX_MATCH_PATHS = 65_536
MAX_MATCH_PATH_BYTES = 8 * 1024 * 1024
_PATH_OPERATIONS = (
    "copy",
    "move",
    "delete",
    "move into backup dir",
    "update modification time",
    "set metadata",
    "make directory",
    "remove directory",
    "set directory modification time",
    "set directory metadata",
)


def recovery_copies(directory: Path, cancel: threading.Event | None) -> None:
    """Supply rclone's dry-run backup names without restoring actual listings.

    Rclone redirects .lst to .lst-dry before looking for the corresponding -old
    recovery pair. It copies current listings itself, but not those backups.
    Hold each source against replacement/writes and create only disposable dry
    leaves in the private work directory. A partial copy never starts a child;
    the next preview retires it together with the other disposable dry files.
    The caller pins the retained baseline before copying and rechecks it before
    launch/review, so copying cannot silently approve a newer backup revision.
    """
    if any(directory.glob("*.lck")):
        return
    for source in directory.glob("*.lst-old"):
        destination = source.with_name(source.name.removesuffix("-old") + "-dry-old")
        with (
            held_file(source),
            source.open("rb") as reader,
            destination.open("xb") as writer,
        ):
            while True:
                if cancel is not None and cancel.is_set():
                    raise OperationError(Issue.CANCELLED)
                block = reader.read(65536)
                if not block:
                    break
                writer.write(block)


def baseline(directory: Path) -> tuple[tuple[str, str], ...]:
    """Hash retained state on the worker, with bounded memory for large listings."""
    result: list[tuple[str, str]] = []
    for path in directory.iterdir():
        if ".lst-dry" in path.name:
            continue
        verify_leaf(path)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while block := stream.read(65536):
                digest.update(block)
        result.append((path.name, digest.hexdigest()))
    return tuple(sorted(result))


def work_directory(
    directory: Path,
    run: TransferRun,
    source: str,
    destination: str,
    *,
    local_roots: tuple[str, ...] = (),
) -> Path:
    """Keep profiles/configurations and changed paths/filters off prior baselines.

    No credentials or remote-definition fingerprints enter these directory names.
    State survives cancellation, restart, edits and profile deletion; only rclone
    manages its locks/listings. A dry-run uses rclone's own dry listing semantics.
    """
    p = run.profile
    key = hashlib.sha256(
        json.dumps(
            [
                source,
                destination,
                local_roots,
                asdict(p.source),
                asdict(p.destination),
                p.includes,
                p.excludes,
                p.checksum,
                p.bisync.compare,
            ],
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    root = directory
    for component in ("bisync", p.config_id, p.profile_id, key):
        root = root / component
        prepare_private_directory(root)
    # Never let rclone follow planted state leaves or junctions.
    for path in root.iterdir():
        verify_leaf(path)
    if (
        run.preview
        and run.profile.bisync.check_sync != "only"
        and not any(root.glob("*.lck"))
    ):
        # Rclone copies real listings to .lst-dry only when they exist. Leftover
        # dry listings from a prior resync preview can otherwise make an ordinary
        # preview succeed with no real baseline. Retire only disposable dry state;
        # actual listings, recovery files and locks remain owned by rclone.
        for path in root.glob("*.lst-dry*"):
            verify_leaf(path)
            path.unlink()
    return root


class BisyncPreview:
    """Rclone does not provide directional combined reports for Bisync.

    Keep sanitized messages and validated matching paths only in this process.
    Separate display and matching budgets keep both bounded. Neither limits
    transfer size, file count or successful rclone execution.
    """

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.complete = self.closed = self.finalized = self.failed = False
        self.truncated = False
        self.deletion_check_incomplete = False
        self.lines: list[str] = []
        self.size = 0
        self.text = ""
        self.deletions_with_copies = ""
        self._copies: set[str] = set()
        self._deletions: dict[tuple[str, bool], list[int]] = {}
        self._match_path_bytes = 0
        self.directory: Path | None = None
        self.disposable: Path | None = None
        self.baseline: tuple[tuple[str, str], ...] = ()

    def isolate_check_only(
        self, state_directory: Path, cancel: threading.Event
    ) -> Path:
        """Keep error-induced renames off retained state, pinning the original grant."""
        if self.directory is None:
            raise OperationError(Issue.TRANSFER_REVIEW)
        disposable = state_directory / "bisync-previews" / self.run_id
        check_only_copies(self.directory, disposable, self.baseline, cancel)
        self.disposable = disposable
        if baseline(self.directory) != self.baseline:
            raise OperationError(Issue.TRANSFER_REVIEW)
        return self.disposable

    def dispose_files(self) -> None:
        """Call only before launch or after observed child exit, on the worker."""
        if self.disposable is not None:
            dispose_preview(self.disposable)
            self.disposable = None

    def add(self, raw: dict[str, Any]) -> None:
        if "stats" in raw or not isinstance(raw.get("msg"), str):
            return
        message, clipped = sanitize(raw["msg"])
        self.truncated |= clipped
        obj = raw.get("object")
        operation = raw.get("skipped")
        path = ""
        if isinstance(obj, str):
            if obj and operation in _PATH_OPERATIONS:
                # Structured dry-run paths are display data, like the one-way
                # preview catalog. Diagnostic redaction hides legitimate long
                # or quoted filenames. Validate framing before displaying them;
                # free-form messages and other object fields stay redacted.
                path = obj = preview_path(obj)
            else:
                obj, clipped = sanitize(obj)
                self.truncated |= clipped
            message = obj + ": " + message
        deletion_lines = self._index_operation(path, operation) if path else None
        size = len(message.encode("utf-8")) + 1
        if self.size + size > MAX_REPORT:
            self.truncated = True
            return
        if deletion_lines is not None:
            deletion_lines.append(len(self.lines))
        self.lines.append(message)
        self.size += size

    def _index_operation(self, path: str, operation: object) -> list[int] | None:
        """Keep matching evidence even when its message does not fit the report."""
        if operation == "copy":
            if path not in self._copies and self._reserve_match_path(path):
                self._copies.add(path)
        elif operation in ("delete", "remove directory"):
            key = (path, operation == "remove directory")
            lines = self._deletions.get(key)
            if lines is None and self._reserve_match_path(path):
                lines = self._deletions[key] = []
            return lines
        return None

    def _reserve_match_path(self, path: str) -> bool:
        size = self._match_path_bytes + len(path.encode("utf-8"))
        if (
            len(self._copies) + len(self._deletions) >= MAX_MATCH_PATHS
            or size > MAX_MATCH_PATH_BYTES
        ):
            self.deletion_check_incomplete = True
            return False
        self._match_path_bytes = size
        return True

    def _deletions_to_review(self) -> set[int]:
        """Match reported relative paths without inferring sides or live effects."""
        copies = sorted(self._copies)
        result = set()
        for (path, directory), lines in self._deletions.items():
            if not lines:
                continue
            if directory:
                prefix = path + "/"
                first = bisect_left(copies, prefix)
                if first < len(copies) and copies[first].startswith(prefix):
                    result.update(lines)
            elif path in self._copies:
                result.update(lines)
        return result

    def finish(self, complete: bool, run: TransferRun | None = None) -> None:
        self.dispose_files()
        self.complete = complete and not self.failed
        self.finalized = True
        # Keep each retained message once, within the shared report budget.
        flagged = self._deletions_to_review()
        self.deletions_with_copies = "\n".join(
            self.lines[index] for index in sorted(flagged)
        )
        self.text = "\n".join(
            line for index, line in enumerate(self.lines) if index not in flagged
        )
        self.lines.clear()
        self._copies.clear()
        self._deletions.clear()

    def close(self) -> None:
        self.dispose_files()
        self.closed = True
        self.lines.clear()
        self._copies.clear()
        self._deletions.clear()
        self.text = ""
        self.deletions_with_copies = ""

    def require_complete(self) -> None:
        if not self.complete or self.closed:
            raise OperationError(Issue.TRANSFER_REVIEW)

    def verify_baseline(self) -> None:
        """Another writer cannot silently replace the reviewed Bisync baseline."""
        self.require_complete()
        try:
            if self.directory is None or baseline(self.directory) != self.baseline:
                raise OperationError(Issue.TRANSFER_REVIEW)
        except OSError as exc:
            raise OperationError(Issue.TRANSFER_REVIEW) from exc
