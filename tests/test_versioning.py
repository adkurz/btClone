"""Version-only TOML changes reach native build resources without source edits."""

import importlib
import shutil
import sys
from importlib import metadata
from pathlib import Path

import pytest

from btclone.infrastructure.frozen_runtime import application_version


@pytest.fixture
def versioning(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("versioning")


def test_source_display_version_uses_distribution_metadata(monkeypatch):
    assert application_version() == metadata.version("btclone")

    def missing(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", missing)
    assert application_version() is None


def test_packaged_display_version_uses_executable_resource(
    versioning, tmp_path, monkeypatch
):
    import PyInstaller
    from PyInstaller.utils.win32.versioninfo import (
        load_version_info_from_text_file,
        write_version_info_to_executable,
    )

    executable = tmp_path / "btClone.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    assert application_version() is None

    bootloader = Path(PyInstaller.__file__).parent / "bootloader" / PyInstaller.PLATFORM
    shutil.copyfile(bootloader / "runw.exe", executable)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "2.3.4rc2"\n', encoding="utf-8"
    )
    resource = tmp_path / "version.txt"
    versioning.write_windows_version(resource, versioning.project_version(tmp_path))
    write_version_info_to_executable(
        str(executable), load_version_info_from_text_file(str(resource))
    )
    assert application_version() == "2.3.4rc2"


@pytest.mark.parametrize(
    ("value", "numeric", "flags"),
    [
        ("2.3.4", (2, 3, 4, 0), 0),
        ("2.3.4rc2", (2, 3, 4, 0), 2),
        ("2.3.4a1", (2, 3, 4, 0), 2),
        ("2.3.4b1", (2, 3, 4, 0), 2),
        ("2.3.4.dev1", (2, 3, 4, 0), 2),
        ("2.3.4.post1", (2, 3, 4, 0), 0),
        ("2.3.4+local.1", (2, 3, 4, 0), 0),
        ("2.3.4.5", (2, 3, 4, 5), 0),
        ("2.3", (2, 3, 0, 0), 0),
        ("65535.0.1", (65535, 0, 1, 0), 0),
    ],
)
def test_toml_version_generates_loadable_native_resource(
    versioning, tmp_path, value, numeric, flags
):
    from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

    project = tmp_path / "pyproject.toml"
    project.write_text(f'[project]\nversion = "{value}"\n', encoding="utf-8")
    original = project.read_bytes()
    resource = tmp_path / "version ä.txt"
    versioning.write_windows_version(resource, versioning.project_version(tmp_path))
    native = load_version_info_from_text_file(str(resource))
    strings = {item.name: item.val for item in native.kids[0].kids[0].kids}
    assert strings["FileVersion"] == strings["ProductVersion"] == value
    ffi = native.ffi
    assert ffi.fileVersionMS == ffi.productVersionMS == numeric[0] << 16 | numeric[1]
    assert ffi.fileVersionLS == ffi.productVersionLS == numeric[2] << 16 | numeric[3]
    assert ffi.fileFlags == flags
    assert project.read_bytes() == original
    with pytest.raises(FileExistsError):
        versioning.write_windows_version(resource, versioning.project_version(tmp_path))


@pytest.mark.parametrize(
    "literal",
    ['"invalid"', '"1!2.3.4"', '"1.2.3.4.5"', '"65536.0.0"', "123"],
)
def test_invalid_or_unrepresentable_project_version_is_rejected(
    versioning, tmp_path, literal
):
    (tmp_path / "pyproject.toml").write_text(
        f"[project]\nversion = {literal}\n", encoding="utf-8"
    )
    with pytest.raises(ValueError):
        versioning.project_version(tmp_path)
