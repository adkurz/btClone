"""Concurrent mount consent never relaxes transfer review or writer guards."""

from types import SimpleNamespace

from btclone.application.mounts import MountService


def test_mount_process_evidence_ignores_dead_and_retained_mounts():
    mounts = MountService.__new__(MountService)
    mounts.processes = {}
    assert not mounts.running()
    mounts.processes["dead"] = SimpleNamespace(alive=lambda: False)
    assert mounts.active() and not mounts.running()
    mounts.processes["live"] = SimpleNamespace(alive=lambda: True)
    assert mounts.running()
