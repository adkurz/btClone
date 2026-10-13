"""Validate the complete signed archive layout before extracting any payload."""

import os
import stat
import threading
import zipfile
from pathlib import Path, PurePosixPath

from rclone_manager.domain.installation import Artifact
from rclone_manager.domain.models import Issue, OperationError


def extract_rclone(
    artifact: Artifact, archive_path: Path, destination: Path, cancel: threading.Event
) -> None:
    try:
        with zipfile.ZipFile(archive_path) as archive:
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
                # Reject Windows path aliases, ADS, alternate separators,
                # duplicate case-insensitive names and links before writing.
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
    except OperationError:
        raise
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as exc:
        raise OperationError(Issue.ARCHIVE) from exc
