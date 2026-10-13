"""Cancellation, truncated streams and bad containers never commit extracted tools."""

import io
import threading
import zipfile
from dataclasses import replace

import pytest

from rclone_manager.domain.installation import Dependency
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure import archives
from rclone_manager.infrastructure.manifest import approved_artifacts


def archive_fixture(tmp_path):
    source = tmp_path / "fixture.zip"
    artifact = approved_artifacts()[Dependency.RCLONE]
    prefix = f"rclone-v{artifact.version}-windows-amd64/"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(prefix, b"")
        archive.writestr(prefix + "rclone.exe", b"fixture payload")
    artifact = replace(artifact, archive_members=(prefix, prefix + "rclone.exe"))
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
