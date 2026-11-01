"""Private durable Bisync listings and a bounded, session-only dry-run report."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferRun
from btclone.infrastructure.paths import prepare_directory, verify_leaf
from btclone.infrastructure.transfer_diagnostics import sanitize

MAX_REPORT = 2 * 1024 * 1024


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
        prepare_directory(root)
    # Never let rclone follow planted state leaves or junctions.
    for path in root.iterdir():
        verify_leaf(path)
    if run.preview and not any(root.glob("*.lck")):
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

    Keep sanitized messages only in this process. Truncation limits display
    memory, never transfer size, file count or successful rclone execution.
    No fabricated counters or side/action rows authorize this command.
    """

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.complete = self.closed = self.finalized = self.failed = False
        self.truncated = False
        self.lines: list[str] = []
        self.size = 0
        self.text = ""
        self.directory: Path | None = None
        self.baseline: tuple[tuple[str, str], ...] = ()

    def add(self, raw: dict[str, Any]) -> None:
        if "stats" in raw or not isinstance(raw.get("msg"), str):
            return
        message, clipped = sanitize(raw["msg"])
        self.truncated |= clipped
        obj = raw.get("object")
        if isinstance(obj, str):
            obj, clipped = sanitize(obj)
            self.truncated |= clipped
            message = obj + ": " + message
        size = len(message.encode("utf-8")) + 1
        if self.size + size > MAX_REPORT:
            self.truncated = True
            return
        self.lines.append(message)
        self.size += size

    def finish(self, complete: bool, run: TransferRun | None = None) -> None:
        self.complete = complete and not self.failed
        self.finalized = True
        self.text = "\n".join(self.lines)
        self.lines.clear()

    def close(self) -> None:
        self.closed = True
        self.lines.clear()
        self.text = ""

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
