"""Portable archive inventory and overwrite refusal."""

import zipfile
from pathlib import Path

import pytest


def test_portable_integrity_and_failure_preservation(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import portable

    directory = tmp_path / "app"
    directory.mkdir()
    (directory / "btClone.exe").write_bytes(b"test-only executable")
    expected = portable.inventory(directory)
    archive = portable.create(directory, tmp_path / "portable.zip", expected=expected)
    with zipfile.ZipFile(archive) as contents:
        assert contents.namelist() == ["btClone/btClone.exe"]
        assert contents.read("btClone/btClone.exe") == b"test-only executable"
    with pytest.raises(FileExistsError):
        portable.create(directory, archive, expected=expected)
    (directory / "btClone.exe").write_bytes(b"TEST-ONLY EXECUTABLE")
    with pytest.raises(ValueError, match="Portable payload changed"):
        portable.create(directory, tmp_path / "rejected.zip", expected=expected)
    assert not (tmp_path / "rejected.zip").exists()
