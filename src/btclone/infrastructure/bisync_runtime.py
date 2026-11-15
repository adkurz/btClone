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
from btclone.infrastructure.bisync_report_text import sanitize
from btclone.infrastructure.owned_files import held_file
from btclone.infrastructure.paths import prepare_private_directory, verify_leaf

MAX_REPORT = 2 * 1024 * 1024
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
    data_roots: tuple[str, ...] = (),
) -> Path:
    """Find an existing legacy directory or use a stable per-profile workdir.

    New state uses the arguments supplied to rclone. Rclone decides which pair
    of listings applies to the current endpoints and options.
    """
    p = run.profile
    scope: list[object] = [
        source,
        destination,
        asdict(p.source),
        asdict(p.destination),
        p.includes,
        p.excludes,
        p.checksum,
        p.bisync.compare,
    ]
    if p.includes and p.excludes:
        # Older listings may contain excluded files. Keep those listings in
        # their original scope and require explicit resync for the new rules.
        scope.append("exclude-first")
    key = _scope_key(scope)
    root = directory
    for component in ("bisync", p.config_id, p.profile_id):
        root = root / component
        prepare_private_directory(root)
    legacy = root / _scope_key([*scope[:2], data_roots, *scope[2:]])
    current = root / key
    root = legacy if not current.exists() and legacy.exists() else current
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


def _scope_key(scope: list[object]) -> str:
    return hashlib.sha256(
        json.dumps(scope, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


class BisyncPreview:
    """Rclone does not provide directional combined reports for Bisync.

    Keep sanitized messages and validated matching paths only in this process.
    The display budget applies to report text independently of matching.
    """

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.complete = self.closed = self.finalized = self.failed = False
        self.truncated = False
        self.lines: list[str] = []
        self.size = 0
        self.text = ""
        self.deletions_with_copies = ""
        self._copies: set[str] = set()
        self._deletions: dict[int, tuple[str, bool]] = {}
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
        # A skipped copy can explain a visible deletion even if the copy's
        # message does not fit the report. Only visible deletions need a label.
        if path and operation == "copy":
            self._copies.add(path)
        size = len(message.encode("utf-8")) + 1
        if self.size + size > MAX_REPORT:
            self.truncated = True
            return
        if path and operation in ("delete", "remove directory"):
            self._deletions[len(self.lines)] = (path, operation == "remove directory")
        self.lines.append(message)
        self.size += size

    def _deletions_to_review(self) -> set[int]:
        """Match reported relative paths without inferring sides or live effects."""
        has_directory_deletions = any(
            directory for _, directory in self._deletions.values()
        )
        copies = sorted(self._copies) if has_directory_deletions else []
        result = set()
        for index, (path, directory) in self._deletions.items():
            if directory:
                prefix = path + "/"
                first = bisect_left(copies, prefix)
                if first < len(copies) and copies[first].startswith(prefix):
                    result.add(index)
            elif path in self._copies:
                result.add(index)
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
