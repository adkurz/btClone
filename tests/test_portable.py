"""Candidate manifest, archive inventory, checksums and overwrite refusal."""

import hashlib
import json
import zipfile
from pathlib import Path

import pytest


def test_portable_integrity_and_failure_preservation(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import portable

    directory = tmp_path / "app"
    directory.mkdir()
    (directory / "btClone.exe").write_bytes(b"test-only executable")
    portable.seal(directory, release_target="2.3")
    original = (directory / "release-manifest.json").read_bytes()
    assert json.loads(original)["release_target"] == "2.3"
    assert json.loads(original)["acceptance"] == "pending"
    with pytest.raises(FileExistsError):
        portable.seal(directory, release_target="2.3")
    assert (directory / "release-manifest.json").read_bytes() == original
    archive = portable.create(directory, tmp_path / "portable.zip")
    assert (
        archive.with_suffix(".zip.sha256")
        .read_text()
        .startswith(hashlib.sha256(archive.read_bytes()).hexdigest())
    )
    with zipfile.ZipFile(archive) as contents:
        assert set(contents.namelist()) == {
            "btClone/btClone.exe",
            "btClone/release-manifest.json",
        }
    with pytest.raises(FileExistsError):
        portable.create(directory, archive)
    (directory / "btClone.exe").write_bytes(b"changed")
    with pytest.raises(ValueError, match="manifest"):
        portable.verify(directory)
    with pytest.raises(ValueError):
        portable.create(directory, tmp_path / "rejected.zip")
    assert not (tmp_path / "rejected.zip").exists()
