"""Compile the checked onedir payload with an existing Inno Setup 7 compiler."""

import os
import re
import subprocess
from pathlib import Path

from packaging.version import Version


def find_compiler(requested: Path | None) -> Path:
    """Find ISCC without searching the current directory implicitly."""
    if requested is not None:
        if not requested.is_absolute() or not requested.is_file():
            raise ValueError("--inno-compiler must name an existing absolute path")
        return requested
    standard = (
        Path(os.environ[name]) / "Inno Setup 7"
        for name in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
        if os.environ.get(name)
    )
    for directory in (*standard, *map(Path, os.get_exec_path())):
        candidate = directory / "ISCC.exe"
        if candidate.is_absolute() and candidate.is_file():
            return candidate
    raise ValueError(
        "Inno Setup 7 was not found. Install it or pass --inno-compiler, "
        "or use --portable-only to build the ZIP."
    )


def compiler_version(compiler: Path) -> str:
    """Require the compiler major version used by the installer definition."""
    result = subprocess.run(
        [str(compiler), "--version"], capture_output=True, check=True, timeout=15
    )
    version = result.stdout.strip()
    if not re.fullmatch(rb"7\.[0-9]+(?:\.[0-9]+)*", version):
        raise ValueError(f"Expected an Inno Setup 7 compiler: {compiler}")
    return version.decode("ascii")


def compile_setup(
    compiler: Path, script: Path, source: Path, path: Path, version: Version
) -> Path:
    """Write the expected versioned setup to a private staging directory."""
    subprocess.run(
        [
            str(compiler),
            "--no-ide-signtools",
            "--quiet-progress",
            f"--define=MyAppVersion={version}",
            f"--define=MyWindowsVersion={'.'.join(map(str, version.release))}",
            f"--define=MySourceDir={source}",
            f"--output-dir={path.parent}",
            str(script),
        ],
        cwd=script.parent,
        check=True,
        timeout=1200,
    )
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"Inno Setup did not create the expected executable: {path}")
    return path
