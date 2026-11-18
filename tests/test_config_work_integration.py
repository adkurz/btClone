"""An owned process crash releases native work receipts without replaying writes."""

import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import config_service
from test_config_work import inventory

from btclone.application.config_work import ConfigurationWorkFiles
from btclone.domain.config_work import WorkState
from btclone.domain.configuration import ConfigProtectionMode, ConfigSourceMode
from btclone.infrastructure.config_files import write_private
from btclone.infrastructure.paths import prepare_private_directory


@pytest.mark.integration
@pytest.mark.parametrize("changed", [False, True])
def test_live_other_process_is_protected_and_crash_receipt_survives_restart(
    workspace, changed
):
    service = config_service(workspace)
    root = service.repository.directory
    directory = root / "config-runtime"
    prepare_private_directory(directory)
    path = directory / f"empty-{uuid4()}.conf"
    write_private(path, b"")
    code = """
import sys
from pathlib import Path
from btclone.domain.config_work import WorkKind
from btclone.infrastructure.config_work import register
register(Path(sys.argv[1]), Path(sys.argv[2]), WorkKind.SEED)
if sys.argv[4] == "changed":
    Path(sys.argv[2]).write_bytes(b"changed during interrupted operation")
Path(sys.argv[3]).write_text("ready")
sys.stdin.buffer.read(1)
"""
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-c",
            code,
            str(root),
            str(path),
            str(root / "peer-ready"),
            "changed" if changed else "unchanged",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 8
        while not (root / "peer-ready").exists():
            assert child.poll() is None
            assert time.monotonic() < deadline
            time.sleep(0.02)
        (item,) = inventory(ConfigurationWorkFiles(service))
        assert item.state == WorkState.ACTIVE and not item.removable
    finally:
        child.kill()
        child.communicate(timeout=5)
    reopened = config_service(workspace)
    manager = ConfigurationWorkFiles(reopened)
    (item,) = inventory(manager)
    assert item.removable is not changed
    if changed:
        assert item.state == WorkState.UNVERIFIED and path.exists()
        manager.remove(item, allow_unverified=True)
        assert not path.exists()
    else:
        manager.remove(item)
        assert not path.exists()


@pytest.mark.integration
@pytest.mark.parametrize("source", list(ConfigSourceMode))
@pytest.mark.parametrize("mode", list(ConfigProtectionMode))
def test_completed_real_configuration_operations_leave_no_work_files(
    configs, monkeypatch, source, mode
):
    from btclone.application.config_transactions import ConfigTransactions

    service, root = configs
    destination = (
        None if source == ConfigSourceMode.MANAGED_PRIVATE else root / "new.conf"
    )
    if source == ConfigSourceMode.RCLONE_DEFAULT:
        monkeypatch.setenv("RCLONE_CONFIG", str(destination))
    if mode == ConfigProtectionMode.PLAINTEXT:
        monkeypatch.setattr(
            "btclone.infrastructure.credentials.backend",
            lambda: pytest.fail("Plaintext work tracking accessed credentials"),
        )
    transactions = ConfigTransactions(service)
    created = transactions.create(
        destination,
        source,
        mode,
        "Config-work-integration-Password-321!"
        if mode == ConfigProtectionMode.ENCRYPTED
        else None,
    )
    saved = transactions.save()
    remaining = inventory(ConfigurationWorkFiles(service))
    assert not remaining, [
        (
            Path(item.path).relative_to(service.repository.directory),
            item.kind,
            item.state,
        )
        for item in remaining
    ]
    assert not created.cleanup_failed and not saved.cleanup_failed
