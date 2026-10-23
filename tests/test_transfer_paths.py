"""Backend paths, rather than credentials/default spellings, decide collisions."""

from dataclasses import replace

import pytest

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_paths import StoragePath, remote_path


def web(url="https://example.invalid/parent/", path="", **options):
    return remote_path({"type": "webdav", "url": url, **options}, path)


@pytest.mark.parametrize(
    "options",
    [
        {"vendor": "other"},
        {"user": "other-user"},
        {"pass": "different-secret"},
        {"bearer_token": "renewed-secret"},
        {"pacer_min_sleep": "20ms"},
    ],
)
def test_webdav_nonlocation_settings_cannot_hide_collisions(options):
    assert web(path="child").conflicts(web(path="child/nested", **options))
    assert not web(path="source").conflicts(web(path="destination", **options))
    assert "secret" not in repr(web(**options))


@pytest.mark.parametrize(
    "url,path",
    [
        ("https://EXAMPLE.invalid/parent/child/", ""),
        ("https://example.invalid./parent/child", ""),
        ("http://example.invalid:8080/parent/child/", ""),
        ("https://example.invalid/parent/%63hild/", ""),
        ("https://example.invalid/parent/./child/", ""),
        ("https://example.invalid/parent/other/../child/", ""),
        ("https://example.invalid//parent/child/", ""),
        ("https://example.invalid/parent/", "child/grandchild"),
    ],
)
def test_webdav_effective_url_roots_are_compared_bidirectionally(url, path):
    first, second = web(path="child"), web(url, path)
    assert first.conflicts(second) and second.conflicts(first)
    assert not web(path="children").conflicts(second)


def test_url_decoding_does_not_decode_literal_remote_paths():
    assert web("https://example.invalid/%C3%BC%20dir/", "child").conflicts(
        web("https://example.invalid/", "ü dir/child")
    )
    assert not web(path="%63hild").conflicts(web(path="child"))
    assert web("https://example.invalid/").conflicts(web())
    assert not web().conflicts(web("https://other.invalid/parent/"))
    assert web("https://[::1]/parent/").conflicts(
        web("https://[0:0:0:0:0:0:0:1]/parent/child/")
    )


@pytest.mark.parametrize(
    "url",
    [
        "",
        "file:///parent",
        "https:///parent",
        "https://u:p@example.invalid/",
        "https://example.invalid/path?token=value",
        "https://example.invalid/path#part",
        "https://example.invalid:99999/",
        "https://example.invalid:bad/",
        "https://example.invalid/%GG/",
        "https://example.invalid/%FF/",
        "https://example.invalid/%252f/",
        "https://example.invalid/a%5Cb/",
        "https://example.invalid/%00/",
        "https://example.invalid /parent",
    ],
)
def test_ambiguous_webdav_urls_fail_without_echoing_input(url):
    with pytest.raises(OperationError, match=Issue.TRANSFER_INPUT):
        web(url)


@pytest.mark.parametrize(
    "options", [{"encoding": "Slash"}, {"vendor": "sharepoint-ntlm"}]
)
def test_filename_transforms_reserve_webdav_base_root(options):
    assert web(path="source", **options).conflicts(web(path="destination"))
    assert not web("https://example.invalid/separate/", **options).conflicts(web())


def test_unix_socket_does_not_establish_host_separation():
    socket = web("https://different.invalid/", unix_socket="private-socket")
    assert socket.conflicts(web()) and web().conflicts(socket)


def test_opaque_backend_differences_are_uncertainty_not_disjointness():
    fields = {"type": "sftp", "host": "server", "pass": "secret"}
    source = remote_path(fields, "source")
    assert not source.conflicts(remote_path(fields, "destination"))
    assert source.conflicts(remote_path(fields, "source/child"))
    other = remote_path(dict(fields, pass_="different"), "destination")
    assert source.conflicts(other) and other.conflicts(source)
    assert not source.conflicts(StoragePath("local", "", "C:/source"))
    assert "secret" not in repr(source)
    assert replace(source, namespace="different").conflicts(source)
