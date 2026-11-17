"""Read-only rclone defaults for the mount editor."""

import json
import threading

import pytest

from btclone.domain.models import Issue, OperationError
from btclone.domain.mounts import PRESETS, CacheMode, VfsSettings
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.mount_defaults import parse_defaults, read_defaults


@pytest.mark.parametrize("invalid", [b"{}", b"[]", b"not JSON"])
def test_invalid_defaults_response_is_rejected(invalid):
    with pytest.raises(OperationError):
        parse_defaults(invalid)


@pytest.mark.parametrize("buffer", [True, 1024**2 + 1])
def test_defaults_reject_invalid_or_unrepresentable_units(buffer):
    vfs = {
        "CacheMode": "off",
        "CacheMaxSize": -1,
        "CacheMaxAge": 3600 * 10**9,
        "CacheMinFreeSpace": -1,
        "CachePollInterval": 60 * 10**9,
        "WriteBack": 5 * 10**9,
        "DirCacheTime": 300 * 10**9,
        "PollInterval": 60 * 10**9,
        "ReadAhead": 0,
    }
    with pytest.raises(OperationError, match=Issue.CHECK_FAILED):
        parse_defaults(
            json.dumps({"vfs": vfs, "main": {"BufferSize": buffer}}).encode()
        )


@pytest.mark.parametrize(
    ("field", "flag"),
    [
        ("max_size_mib", "--vfs-cache-max-size"),
        ("min_free_mib", "--vfs-cache-min-free-space"),
    ],
)
def test_cache_quota_arguments_and_validation(field, flag):
    assert flag not in VfsSettings().arguments()
    assert VfsSettings(**{field: -1}).arguments() == (flag, "off")
    assert VfsSettings(**{field: 0}).arguments() == (flag, "0Mi")
    with pytest.raises(OperationError):
        VfsSettings(**{field: -2})


def test_general_preset_sets_the_cache_size_limit():
    assert PRESETS["general"].arguments() == (
        "--vfs-cache-mode",
        "full",
        "--vfs-cache-max-size",
        "10240Mi",
    )


@pytest.mark.integration
def test_read_defaults_from_selected_rclone(external_rclone, monkeypatch):
    cancel = threading.Event()
    selected = WindowsDependencies(cancel).rclone(external_rclone)
    monkeypatch.setenv("RCLONE_VFS_CACHE_MODE", "full")
    monkeypatch.setenv("RCLONE_VFS_CACHE_MAX_AGE", "13s")
    defaults = read_defaults(selected, cancel)
    assert defaults.cache_mode == CacheMode.OFF
    assert defaults.numeric["max_size_mib"] == -1
    assert defaults.numeric["max_age_s"] == 3600
    assert defaults.numeric["min_free_mib"] == -1
    assert defaults.numeric["buffer_mib"] == 16
