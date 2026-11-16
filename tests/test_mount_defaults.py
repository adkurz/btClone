"""Read-only rclone defaults for the mount editor."""

import threading

import pytest

from btclone.domain.models import OperationError
from btclone.domain.mounts import PRESETS, CacheMode, VfsSettings
from btclone.infrastructure.dependencies import WindowsDependencies
from btclone.infrastructure.mount_defaults import parse_defaults, read_defaults


@pytest.mark.parametrize("invalid", [b"{}", b"[]", b"not JSON"])
def test_invalid_defaults_response_is_rejected(invalid):
    with pytest.raises(OperationError):
        parse_defaults(invalid)


def test_cache_size_arguments_and_validation():
    assert "--vfs-cache-max-size" not in VfsSettings().arguments()
    assert VfsSettings(max_size_mib=-1).arguments() == ("--vfs-cache-max-size", "off")
    assert PRESETS["general"].arguments() == (
        "--vfs-cache-mode",
        "full",
        "--vfs-cache-max-size",
        "10240Mi",
    )
    with pytest.raises(OperationError):
        VfsSettings(max_size_mib=-2)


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
    assert defaults.numeric["min_free_mib"] is None
    assert defaults.numeric["buffer_mib"] == 16
