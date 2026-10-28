"""Seal an onedir candidate and verify every portable ZIP member by SHA-256."""

import hashlib
import json
import zipfile
from pathlib import Path


def inventory(directory: Path) -> dict[str, dict[str, str | int]]:
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked portable payload")
        if path.is_file() and path.name != "release-manifest.json":
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            result[path.relative_to(directory).as_posix()] = {
                "size": path.stat().st_size,
                "sha256": digest,
            }
    return result


def seal(directory: Path, *, release_target: str) -> None:
    """Bind all shipped bytes, including SBOM, notices and compatibility evidence."""
    manifest = {
        "schema": 1,
        "release_target": release_target,
        "acceptance": "pending",
        "files": inventory(directory),
    }
    with (directory / "release-manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)


def verify(directory: Path) -> dict[str, dict[str, str | int]]:
    manifest = json.loads(
        (directory / "release-manifest.json").read_text(encoding="utf-8")
    )
    actual = inventory(directory)
    if manifest.get("schema") != 1 or manifest.get("files") != actual:
        raise ValueError("Portable payload does not match release manifest")
    return actual


def create(directory: Path, destination: Path) -> Path:
    """No overwrite; preserve incomplete output for diagnosis after any failure."""
    expected = verify(directory)
    manifest_path = directory / "release-manifest.json"
    with manifest_path.open("rb") as stream:
        expected[manifest_path.name] = {
            "size": manifest_path.stat().st_size,
            "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
        }
    with zipfile.ZipFile(
        destination, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        for name in expected:
            archive.write(directory / name, "btClone/" + name)
    with zipfile.ZipFile(destination) as archive:
        if archive.namelist() != ["btClone/" + name for name in expected]:
            raise ValueError("Unexpected portable ZIP inventory")
        for name, entry in expected.items():
            with archive.open("btClone/" + name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != entry["sha256"]:
                    raise ValueError("Portable ZIP hash mismatch")
    with destination.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    with destination.with_suffix(".zip.sha256").open("x", encoding="ascii") as stream:
        stream.write(f"{digest}  {destination.name}\n")
    return destination
