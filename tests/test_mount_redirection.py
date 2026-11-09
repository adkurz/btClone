"""RedirectionGuard is respected before launching a folder mount."""

import ctypes
from ctypes import wintypes
from unittest.mock import MagicMock

import pytest
from native_faults import library
from test_mount_boundaries import profile

from btclone.domain.models import Issue, OperationError
from btclone.infrastructure import mount_targets


@pytest.mark.parametrize(
    "flags,blocked", [(0, False), (1, True), (2, False), (3, True)]
)
def test_redirection_policy_distinguishes_enforcement_and_audit(
    monkeypatch, flags, blocked
):
    def query(process, policy, buffer, size):
        assert process.value == wintypes.HANDLE(-1).value
        assert policy == 16 and size == ctypes.sizeof(wintypes.DWORD)
        ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD)).contents.value = flags
        return True

    kernel = library(GetProcessMitigationPolicy=query)
    monkeypatch.setattr(mount_targets.ctypes, "WinDLL", lambda *a, **kw: kernel)
    assert mount_targets.folder_mounts_blocked() == blocked


def test_unknown_redirection_policy_is_not_assumed_compatible(monkeypatch):
    kernel = library(GetProcessMitigationPolicy=lambda *args: False)
    monkeypatch.setattr(mount_targets.ctypes, "WinDLL", lambda *a, **kw: kernel)
    monkeypatch.setattr(mount_targets.ctypes, "get_last_error", lambda: 5)
    with pytest.raises(OperationError, match=Issue.MOUNT_START):
        mount_targets.folder_mounts_blocked()


def test_blocked_folder_leaves_target_untouched_and_releases_reservation(
    tmp_path, monkeypatch
):
    target = tmp_path / "mounted"
    item = profile(target=str(target))
    monkeypatch.setattr(mount_targets, "folder_mounts_blocked", lambda: True)
    with (
        pytest.raises(OperationError, match=Issue.MOUNT_REDIRECTION),
        mount_targets.reserve(item),
    ):
        pytest.fail("Blocked folder must not be reserved for launch")
    assert not target.exists() and not tuple(tmp_path.iterdir())
    monkeypatch.setattr(mount_targets, "folder_mounts_blocked", lambda: False)
    with mount_targets.reserve(item) as reserved:
        assert reserved == str(target) and not target.exists()
    assert not tuple(tmp_path.iterdir())


def test_drive_reservation_does_not_depend_on_folder_policy(monkeypatch):
    unexpected = MagicMock(side_effect=AssertionError("Drive queried folder policy"))
    monkeypatch.setattr(mount_targets, "folder_mounts_blocked", unexpected)
    monkeypatch.setattr(mount_targets, "target_free", lambda target: None)
    with mount_targets.reserve(profile()) as reserved:
        assert len(reserved) == 2
    unexpected.assert_not_called()


@pytest.mark.integration
def test_blocked_folder_never_launches_a_process_or_records_mount_intent(
    configs, monkeypatch
):
    from pathlib import Path

    from test_mount_recovery_integration import fixture

    from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
    from btclone.infrastructure.mount_process import MountProcess

    config, service, item, _ = fixture(
        configs,
        monkeypatch,
        ConfigProtectionMode.PLAINTEXT,
        ConfigSourceMode.EXPLICIT_PATH,
        folder=True,
    )
    monkeypatch.setattr(mount_targets, "folder_mounts_blocked", lambda: True)
    unexpected = MagicMock(side_effect=AssertionError("Blocked mount was launched"))
    monkeypatch.setattr(MountProcess, "start", unexpected)
    before = Path(config.repository.active().path).read_bytes()
    with pytest.raises(OperationError, match=Issue.MOUNT_REDIRECTION):
        service.start(item.profile_id)
    assert service.store.previous(item.profile_id) is None
    assert service.profiles() == (item,) and not service.processes
    assert not Path(item.target).exists()
    assert Path(config.repository.active().path).read_bytes() == before
    unexpected.assert_not_called()
