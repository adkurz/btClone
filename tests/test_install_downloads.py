"""Untrusted HTTP/ZIP fixtures; no network or external installation mutation."""

import hashlib
import stat
import threading
import zipfile
from dataclasses import replace

import httpx
import pytest

from rclone_manager.domain.installation import Artifact, Dependency, Stage
from rclone_manager.domain.models import Issue, OperationError
from rclone_manager.infrastructure.archives import extract_rclone
from rclone_manager.infrastructure.download import Downloader, approved_redirect
from rclone_manager.infrastructure.manifest import approved_artifacts


def artifact(data=b"approved-data"):
    return Artifact(
        Dependency.RCLONE,
        "1.75.1",
        "https://downloads.rclone.org/v1.75.1/rclone-v1.75.1-windows-amd64.zip",
        hashlib.sha256(data).hexdigest(),
        len(data),
    )


def client(monkeypatch, handler):
    original = httpx.Client

    def factory(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr("rclone_manager.infrastructure.download.httpx.Client", factory)


def response(request, data, headers=None):
    return httpx.Response(
        200, stream=httpx.ByteStream(data), headers=headers or {}, request=request
    )


@pytest.mark.parametrize("known", [True, False])
def test_bytes_are_real_and_unknown_total_remains_unknown(monkeypatch, tmp_path, known):
    data = b"approved-data"
    client(
        monkeypatch,
        lambda request: response(
            request, data, {"Content-Length": str(len(data))} if known else {}
        ),
    )
    events = []
    target = tmp_path / "artifact.part"
    Downloader(threading.Event()).download(artifact(data), target, events.append)
    assert target.read_bytes() == data
    assert events[-1].completed_bytes == len(data)
    assert events[-1].total_bytes == (len(data) if known else None)
    assert all(event.stage == Stage.DOWNLOADING for event in events)


@pytest.mark.parametrize(
    "data,headers,issue",
    [
        (b"wrong-data", {}, Issue.HASH),
        (b"approved-data-extra", {}, Issue.DOWNLOAD),
        (b"approved-data", {"Content-Length": "99"}, Issue.DOWNLOAD),
        (b"approved-data", {"Content-Encoding": "gzip"}, Issue.DOWNLOAD),
    ],
)
def test_download_rejects_hash_size_and_encoding(
    monkeypatch, tmp_path, data, headers, issue
):
    client(monkeypatch, lambda request: response(request, data, headers))
    with pytest.raises(OperationError) as failure:
        Downloader(threading.Event()).download(
            artifact(), tmp_path / "part", lambda value: None
        )
    assert failure.value.issue == issue


def test_offline_and_cancel_never_return_success(monkeypatch, tmp_path):
    def offline(request):
        raise httpx.ConnectError("secret-bearing-fixture", request=request)

    client(monkeypatch, offline)
    with pytest.raises(OperationError) as failure:
        Downloader(threading.Event()).download(
            artifact(), tmp_path / "part", lambda value: None
        )
    assert str(failure.value) == "download" and not (tmp_path / "part").exists()
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(OperationError) as failure:
        Downloader(cancel).download(artifact(), tmp_path / "part", lambda value: None)
    assert failure.value.issue == Issue.CANCELLED


def test_unapproved_redirect_is_not_followed(monkeypatch, tmp_path):
    visits = []

    def redirect(request):
        visits.append(str(request.url))
        return httpx.Response(
            302, headers={"Location": "https://attacker.invalid/artifact"}
        )

    client(monkeypatch, redirect)
    with pytest.raises(OperationError):
        Downloader(threading.Event()).download(
            artifact(), tmp_path / "part", lambda value: None
        )
    assert visits == [artifact().url]


@pytest.mark.parametrize(
    "url",
    [
        "http://release-assets.githubusercontent.com/github-production-release-asset/a",
        "https://user:secret@release-assets.githubusercontent.com/github-production-release-asset/a",
        "https://release-assets.githubusercontent.com.evil.invalid/github-production-release-asset/a",
        "https://release-assets.githubusercontent.com:444/github-production-release-asset/a",
        "https://release-assets.githubusercontent.com/other/a",
    ],
)
def test_github_redirect_policy(url):
    winfsp = approved_artifacts()[Dependency.WINFSP]
    assert not approved_redirect(winfsp, url)
    assert approved_redirect(
        winfsp,
        "https://release-assets.githubusercontent.com/github-production-release-asset/a?signature=example",
    )


def test_download_preserves_preexisting_file(monkeypatch, tmp_path):
    target = tmp_path / "part"
    target.write_bytes(b"existing")
    client(monkeypatch, lambda request: response(request, b"approved-data"))
    with pytest.raises(OperationError):
        Downloader(threading.Event()).download(artifact(), target, lambda value: None)
    assert target.read_bytes() == b"existing"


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
        extract_rclone(
            replace(artifact(), archive_members=(good, name)),
            path,
            destination,
            threading.Event(),
        )
    assert failure.value.issue == Issue.ARCHIVE
    assert list(destination.iterdir()) == []


def test_duplicate_case_and_cancellation(tmp_path):
    names = (
        "rclone-v1.75.1-windows-amd64/rclone.exe",
        "rclone-v1.75.1-windows-amd64/RCLONE.EXE",
    )
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, b"x")
    with pytest.raises(OperationError) as failure:
        extract_rclone(
            replace(artifact(), archive_members=names),
            path,
            tmp_path,
            threading.Event(),
        )
    assert failure.value.issue == Issue.ARCHIVE
