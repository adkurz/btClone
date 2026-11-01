"""Construction order must preserve every source, workload and remote guard."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from test_mount_boundaries import profile as mount_profile
from test_transfers import profile as transfer_profile

from btclone.application.mounts import MountService
from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import Endpoint, TransferKind


def services(config, transfer_first):
    if transfer_first:
        transfers = TransferService(config)
        mounts = MountService(config)
    else:
        mounts = MountService(config)
        transfers = TransferService(config)
    return mounts, transfers


def test_configuration_without_workload_owners_remains_usable(unit_configs):
    config, _ = unit_configs
    config.require_quiescent()
    assert not config.workloads()
    assert not config.running_mounts()
    assert not config.remote_referenced("config", "remote")
    assert not config.remote_recovering("config", "remote")


@pytest.mark.parametrize("transfer_first", [False, True])
def test_activity_and_mount_start_guards_keep_both_owners(unit_configs, transfer_first):
    config, _ = unit_configs
    mounts, transfers = services(config, transfer_first)
    config.require_quiescent()
    assert config.guards.mounts is mounts and config.guards.transfers is transfers
    transfers.launching = True
    assert config.workloads() and not config.running_mounts()
    with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
        config.require_quiescent()
    with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
        mounts.start(str(uuid4()))
    transfers.launching = False
    transfers.process = SimpleNamespace()
    assert config.workloads()  # Includes a child awaiting terminal observation.
    transfers.process = None
    mounts.processes["owned"] = SimpleNamespace(alive=lambda: False)
    assert config.workloads() and not transfers.running_mounts()
    with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
        config.require_quiescent()
    mounts.processes["owned"].alive = lambda: True
    assert transfers.running_mounts()
    mounts.processes.clear()
    config.require_quiescent()


@pytest.mark.parametrize("transfer_first", [False, True])
@pytest.mark.parametrize(
    "endpoint", ["source", "destination", "backup", "source_backup"]
)
def test_durable_references_and_retained_recovery_keep_both_owners(
    unit_configs, transfer_first, endpoint
):
    config, root = unit_configs
    mounts, transfers = services(config, transfer_first)
    mounted = mount_profile()
    mounts.store.save(mounted)
    mounts.store.launch(mounted.profile_id, "X:", str(root / "cache"))
    remote = str(uuid4())
    transfer = replace(
        transfer_profile(),
        kind=TransferKind.BISYNC,
        **{endpoint: Endpoint("directory", remote)},
    )
    transfers.store.save(transfer)
    assert not config.workloads() and not config.running_mounts()
    assert config.remote_referenced(mounted.config_id, mounted.remote_id)
    assert config.remote_recovering(mounted.config_id, mounted.remote_id)
    assert config.remote_referenced(transfer.config_id, remote)
    assert not config.remote_referenced(str(uuid4()), remote)
    assert not config.remote_referenced(transfer.config_id, str(uuid4()))
    assert not config.remote_recovering(transfer.config_id, remote)
    transfers.store.delete(transfer.profile_id)
    assert not config.remote_referenced(transfer.config_id, remote)
    assert config.remote_referenced(mounted.config_id, mounted.remote_id)
    mounts.store.stopped(mounted.profile_id)
    assert not config.remote_recovering(mounted.config_id, mounted.remote_id)


@pytest.mark.parametrize("kind", ["mounts", "transfers"])
def test_active_owner_replacement_is_rejected_before_storage_recovery(
    unit_configs, monkeypatch, kind
):
    config, _ = unit_configs
    mounts, transfers = services(config, False)
    if kind == "mounts":
        mounts.processes["owned"] = SimpleNamespace()
        constructor, issue, module = MountService, Issue.MOUNT_BUSY, "mounts.MountStore"
    else:
        transfers.launching = True
        constructor, issue, module = (
            TransferService,
            Issue.TRANSFER_BUSY,
            "transfers.TransferStore",
        )
    storage = MagicMock(side_effect=AssertionError("Storage must not be touched"))
    monkeypatch.setattr("btclone.application." + module, storage)
    with pytest.raises(OperationError, match=issue):
        constructor(config)
    storage.assert_not_called()
    assert config.guards.mounts is mounts and config.guards.transfers is transfers
    assert config.workloads()


@pytest.mark.parametrize("kind", ["mounts", "transfers"])
def test_idle_reconstruction_keeps_the_other_service(unit_configs, kind):
    config, _ = unit_configs
    mounts, transfers = services(config, True)
    if kind == "mounts":
        replacement = MountService(config)
        assert config.guards.mounts is replacement
        assert config.guards.transfers is transfers
    else:
        replacement = TransferService(config)
        assert config.guards.transfers is replacement
        assert config.guards.mounts is mounts


@pytest.mark.parametrize("kind", ["mounts", "transfers"])
def test_replaced_idle_owner_cannot_start_unobserved_work(unit_configs, kind):
    config, _ = unit_configs
    mounts, transfers = services(config, True)
    if kind == "mounts":
        MountService(config)
        with pytest.raises(OperationError, match=Issue.MOUNT_BUSY):
            mounts.start(str(uuid4()))
    else:
        TransferService(config)
        with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
            transfers.preview(str(uuid4()))
        with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
            transfers.execute(str(uuid4()), confirmed=True, mounts_confirmed=True)
    config.require_quiescent()


@pytest.mark.parametrize(
    "owner,method,query,args",
    [
        ("mounts", "active", "active", ()),
        ("transfers", "active", "active", ()),
        ("mounts", "running", "running_mounts", ()),
        ("mounts", "remote_referenced", "remote_referenced", ("c", "r")),
        ("transfers", "remote_referenced", "remote_referenced", ("c", "r")),
        ("mounts", "remote_recovering", "remote_recovering", ("c", "r")),
    ],
)
def test_query_errors_never_prove_absence(owner, method, query, args):
    guards = WorkloadGuards()
    checks = SimpleNamespace(
        active=lambda: False,
        running=lambda: False,
        remote_referenced=lambda *args: False,
        remote_recovering=lambda *args: False,
    )
    setattr(checks, method, MagicMock(side_effect=OperationError(Issue.STATE_STORAGE)))
    setattr(guards, owner, checks)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        getattr(guards, query)(*args)
