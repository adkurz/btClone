"""Free-letter snapshots share the actual mount target collision policy."""

import pytest
import pywintypes

from btclone.domain.models import OperationError
from btclone.infrastructure.mount_targets import free_drive_letters, target_free


def missing(target):
    raise pywintypes.error(2, "QueryDosDevice", "not found")


def test_free_letters_exclude_volumes_disconnected_mappings_and_unknown_devices(
    monkeypatch,
):
    calls = []
    monkeypatch.setattr("win32api.GetLogicalDrives", lambda: (1 << 2) | (1 << 3))

    def device(target):
        calls.append(target)
        if target == "X:":
            return "disconnected network mapping"
        if target == "Y:":
            raise pywintypes.error(5, "QueryDosDevice", "access denied")
        return missing(target)

    monkeypatch.setattr("win32file.QueryDosDevice", device)
    letters = free_drive_letters()
    assert letters == tuple(
        f"{chr(i)}:" for i in range(ord("E"), ord("Z") + 1) if chr(i) not in "XY"
    )
    assert "D:" not in calls
    for target in letters:
        target_free(target)
    for target in ("D:", "X:", "Y:"):
        with pytest.raises(OperationError):
            target_free(target)


def test_all_letters_occupied(monkeypatch):
    monkeypatch.setattr("win32api.GetLogicalDrives", lambda: (1 << 26) - 1)
    monkeypatch.setattr("win32file.QueryDosDevice", lambda target: pytest.fail(target))
    assert free_drive_letters() == ()


def test_all_letters_free(monkeypatch):
    monkeypatch.setattr("win32api.GetLogicalDrives", lambda: 0)
    monkeypatch.setattr("win32file.QueryDosDevice", missing)
    assert free_drive_letters() == tuple(
        f"{chr(i)}:" for i in range(ord("D"), ord("Z") + 1)
    )


def test_logical_drive_failure_is_not_an_empty_or_fabricated_snapshot(monkeypatch):
    def failed():
        raise pywintypes.error(5, "GetLogicalDrives", "access denied")

    monkeypatch.setattr("win32api.GetLogicalDrives", failed)
    with pytest.raises(OperationError):
        free_drive_letters()
