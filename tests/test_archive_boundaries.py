"""Cancellation, truncated streams and bad containers never commit extracted tools."""

import hashlib
import io
import stat
import threading
import zipfile
from dataclasses import replace

import pytest
import rclone_archive as archives
from rclone_archive import PREVIOUS_RCLONE

from btclone.domain.models import Issue, OperationError


def fixture_metadata(source, *, archive_members=None):
    """Pin synthetic ZIP bytes so layout faults reach the layout validator."""
    return replace(
        PREVIOUS_RCLONE,
        size=source.stat().st_size,
        sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        archive_members=archive_members or PREVIOUS_RCLONE.archive_members,
    )


def archive_fixture(tmp_path):
    source = tmp_path / "fixture.zip"
    artifact = PREVIOUS_RCLONE
    prefix = f"rclone-v{artifact.version}-windows-amd64/"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(prefix, b"")
        archive.writestr(prefix + "rclone.exe", b"fixture payload")
    artifact = fixture_metadata(source, archive_members=(prefix, prefix + "rclone.exe"))
    destination = tmp_path / "output"
    destination.mkdir()
    return artifact, source, destination


@pytest.mark.parametrize(
    "fault",
    [
        "members",
        "aggregate",
        "cancel_before",
        "cancel_stream",
        "overlong",
        "truncated",
        "invalid_container",
    ],
)
def test_archive_failure_never_claims_complete_extraction(tmp_path, monkeypatch, fault):
    artifact, source, destination = archive_fixture(tmp_path)
    cancel = threading.Event()
    if fault == "members":
        artifact = replace(artifact, archive_members=())
    elif fault == "invalid_container":
        source.write_bytes(b"not a ZIP")
        artifact = fixture_metadata(source, archive_members=artifact.archive_members)
    elif fault == "aggregate":
        original = archives.zipfile.ZipFile.infolist

        def entries(self):
            values = original(self)
            for entry in values:
                entry.file_size = 100 * 1024 * 1024
            return values

        monkeypatch.setattr(archives.zipfile.ZipFile, "infolist", entries)
    elif fault == "cancel_before":
        cancel.set()
    else:

        class Stream(io.BytesIO):
            def read(self, *args):
                if fault == "cancel_stream":
                    cancel.set()
                return super().read(*args)

        content = (
            b"x" * 20
            if fault == "overlong"
            else b""
            if fault == "truncated"
            else b"fixture payload"
        )
        monkeypatch.setattr(
            archives.zipfile.ZipFile, "open", lambda *args, **kwargs: Stream(content)
        )
    with pytest.raises(OperationError) as failure:
        archives.extract_rclone(artifact, source, destination, cancel)
    assert failure.value.issue == (
        Issue.CANCELLED if fault.startswith("cancel") else Issue.ARCHIVE
    )
    if fault in {"members", "aggregate", "cancel_before", "invalid_container"}:
        assert list(destination.iterdir()) == []


@pytest.mark.parametrize(
    "name,mode",
    [
        ("../rclone.exe", 0),
        ("/rclone.exe", 0),
        ("rclone-v1.75.1-windows-amd64/../rclone.exe", 0),
        ("rclone-v1.75.1-windows-amd64/rclone.exe:stream", 0),
        ("rclone-v1.75.1-windows-amd64\\rclone.exe", 0),
        ("rclone-v1.75.1-windows-amd64/sub/rclone.exe", 0),
        ("rclone-v1.75.1-windows-amd64/rclone.exe", stat.S_IFLNK | 0o777),
    ],
)
def test_entire_archive_validated_before_any_write(tmp_path, name, mode):
    good = "rclone-v1.75.1-windows-amd64/README.txt"
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(good, b"good")
        item = zipfile.ZipInfo(name)
        item.external_attr = mode << 16
        archive.writestr(item, b"bad")
    destination = tmp_path / "output"
    destination.mkdir()
    with pytest.raises(OperationError) as failure:
        archives.extract_rclone(
            fixture_metadata(path, archive_members=(good, name)),
            path,
            destination,
            threading.Event(),
        )
    assert failure.value.issue == Issue.ARCHIVE
    assert list(destination.iterdir()) == []


def test_duplicate_case_names_are_rejected(tmp_path):
    names = (
        "rclone-v1.75.1-windows-amd64/rclone.exe",
        "rclone-v1.75.1-windows-amd64/RCLONE.EXE",
    )
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, b"x")
    with pytest.raises(OperationError) as failure:
        archives.extract_rclone(
            fixture_metadata(path, archive_members=names),
            path,
            tmp_path,
            threading.Event(),
        )
    assert failure.value.issue == Issue.ARCHIVE


@pytest.mark.parametrize("fault", ["hash", "short", "long"])
def test_reviewed_bytes_are_required_before_extraction(tmp_path, fault):
    artifact, source, destination = archive_fixture(tmp_path)
    if fault == "hash":
        artifact = replace(artifact, sha256="0" * 64)
    else:
        artifact = replace(
            artifact, size=artifact.size + (1 if fault == "short" else -1)
        )
    with pytest.raises(OperationError) as failure:
        archives.extract_rclone(artifact, source, destination, threading.Event())
    assert failure.value.issue == Issue.HASH
    assert list(destination.iterdir()) == []


def test_valid_archive_extracts_exact_bytes_and_preserves_existing_files(tmp_path):
    artifact, source, destination = archive_fixture(tmp_path)
    archives.extract_rclone(artifact, source, destination, threading.Event())
    executable = destination / "rclone.exe"
    assert executable.read_bytes() == b"fixture payload"
    executable.write_bytes(b"existing test executable")
    with pytest.raises(OperationError):
        archives.extract_rclone(artifact, source, destination, threading.Event())
    assert executable.read_bytes() == b"existing test executable"
