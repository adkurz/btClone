"""Derive build metadata from project.version; never use an installed version."""

import tomllib
from pathlib import Path

from packaging.version import Version


def project_version(root: Path) -> Version:
    """Read and validate the version before reserving a package destination.

    Windows encodes four unsigned 16-bit release components. PEP 440 suffixes
    remain in the string fields; prerelease/dev builds also carry the native
    prerelease flag. Epochs have no Windows representation and are rejected.
    """
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    value = project["project"]["version"]
    if not isinstance(value, str):
        raise ValueError("project.version must be a string")
    version = Version(value)
    if version.epoch or len(version.release) > 4 or max(version.release) > 65535:
        raise ValueError("project.version cannot be represented in Windows metadata")
    return version


def write_windows_version(destination: Path, version: Version) -> None:
    """Generate PyInstaller's version resource inside this build's work folder."""
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numeric = (*version.release, *((0,) * (4 - len(version.release))))
    resource = VSVersionInfo(
        ffi=FixedFileInfo(
            filevers=numeric,
            prodvers=numeric,
            flags=0x2 if version.is_prerelease else 0,
        ),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "040904B0",
                        [
                            StringStruct("FileDescription", "btClone"),
                            StringStruct("FileVersion", str(version)),
                            StringStruct("InternalName", "btClone"),
                            StringStruct("OriginalFilename", "btClone.exe"),
                            StringStruct("ProductName", "btClone"),
                            StringStruct("ProductVersion", str(version)),
                        ],
                    ),
                ]
            ),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )
    with destination.open("x", encoding="utf-8") as stream:
        stream.write(str(resource))
