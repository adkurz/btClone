"""Snapshot an onedir candidate and verify every portable ZIP member by SHA-256."""

import hashlib
import zipfile
from pathlib import Path


def inventory(directory: Path) -> dict[str, str]:
    """Hash all payload files without adding any files to the package."""
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked portable payload")
        if path.is_file():
            with path.open("rb") as stream:
                result[path.relative_to(directory).as_posix()] = hashlib.file_digest(
                    stream, "sha256"
                ).hexdigest()
    return result


def create(directory: Path, destination: Path, *, expected: dict[str, str]) -> Path:
    """Create and verify a new ZIP from the previously checked payload."""
    if inventory(directory) != expected:
        raise ValueError("Portable payload changed after assembly")
    with zipfile.ZipFile(
        destination, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        for name in expected:
            archive.write(directory / name, "btClone/" + name)
    with zipfile.ZipFile(destination) as archive:
        if archive.namelist() != ["btClone/" + name for name in expected]:
            raise ValueError("Unexpected portable ZIP inventory")
        for name, digest in expected.items():
            with archive.open("btClone/" + name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    raise ValueError("Portable ZIP hash mismatch")
    return destination
