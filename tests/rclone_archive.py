"""Reviewed rclone ZIP fixtures for disposable retained-write recovery tests.

This helper is outside the application package. It neither downloads archives
nor changes installed dependencies; callers supply a cache and a new test path.
"""

import hashlib
import os
import stat
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from btclone.domain.models import Issue, OperationError


@dataclass(frozen=True)
class RcloneArchive:
    """Pinned bytes and complete layout of an externally obtained test ZIP."""

    version: str
    sha256: str
    size: int
    archive_members: tuple[str, ...]


# Preserve the signed, reviewed 2026-10-13 fixture for real upgrade regressions.
PREVIOUS_RCLONE = RcloneArchive(
    "1.75.1",
    "200eb602c126d82aa38b51e0f6b9ae837473ff99b51278d3f6f837574c494d6e",
    31488864,
    tuple(
        "rclone-v1.75.1-windows-amd64/" + member
        for member in (
            "",
            "git-log.txt",
            "rclone.1",
            "rclone.exe",
            "README.html",
            "README.txt",
        )
    ),
)


def extract_rclone(
    artifact: RcloneArchive,
    archive_path: Path,
    destination: Path,
    cancel: threading.Event,
) -> None:
    """Verify pinned bytes and every ZIP member before writing exclusive files."""
    try:
        with archive_path.open("rb") as source:
            digest = hashlib.sha256()
            received = 0
            while chunk := source.read(65536):
                if cancel.is_set():
                    raise OperationError(Issue.CANCELLED)
                received += len(chunk)
                if received > artifact.size:
                    raise OperationError(Issue.HASH)
                digest.update(chunk)
            if received != artifact.size or digest.hexdigest() != artifact.sha256:
                raise OperationError(Issue.HASH)
            source.seek(0)
            with zipfile.ZipFile(source) as archive:
                _extract_members(artifact, archive, destination, cancel)
    except OperationError:
        raise
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as exc:
        raise OperationError(Issue.ARCHIVE) from exc


def _extract_members(
    artifact: RcloneArchive,
    archive: zipfile.ZipFile,
    destination: Path,
    cancel: threading.Event,
) -> None:
    entries = archive.infolist()
    if len(entries) != len(artifact.archive_members):
        raise OperationError(Issue.ARCHIVE)
    seen: set[str] = set()
    total = 0
    prefix = f"rclone-v{artifact.version}-windows-amd64/"
    for item in entries:
        name = item.orig_filename
        path = PurePosixPath(name)
        mode = item.external_attr >> 16
        # Reject Windows aliases, ADS, alternate separators and links before
        # writing anything, even when the malicious member follows a good one.
        if (
            name not in artifact.archive_members
            or name.casefold() in seen
            or path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or ":" in name
            or "\x00" in name
            or not name.startswith(prefix)
            or (not item.is_dir() and len(path.parts) != 2)
            or (item.is_dir() and name != prefix)
            or item.external_attr & 0x400
            or item.flag_bits & 1
            or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
            or item.file_size > 128 * 1024 * 1024
            or item.compress_size < 0
        ):
            raise OperationError(Issue.ARCHIVE)
        seen.add(name.casefold())
        total += item.file_size
    if total > 160 * 1024 * 1024:
        raise OperationError(Issue.ARCHIVE)
    for item in entries:
        if cancel.is_set():
            raise OperationError(Issue.CANCELLED)
        if item.is_dir():
            continue
        target = destination / PurePosixPath(item.filename).name
        if len(PurePosixPath(item.filename).parts) != 2:
            raise OperationError(Issue.ARCHIVE)
        with archive.open(item) as source, target.open("xb") as output:
            copied = 0
            while chunk := source.read(65536):
                if cancel.is_set():
                    raise OperationError(Issue.CANCELLED)
                copied += len(chunk)
                if copied > item.file_size:
                    raise OperationError(Issue.ARCHIVE)
                output.write(chunk)
            if copied != item.file_size:
                raise OperationError(Issue.ARCHIVE)
            output.flush()
            os.fsync(output.fileno())
