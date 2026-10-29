"""Bulk filler must preserve the real boundary/pruning behavior being tested."""

import subprocess
from dataclasses import replace
from types import SimpleNamespace

import pytest
from history_helpers import seed_history
from test_transfers import profile, run

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState
from btclone.infrastructure.transfer_store import TransferStore


@pytest.mark.parametrize(
    "state", [TransferState.REVIEW, TransferState.SUCCEEDED, TransferState.FAILED]
)
def test_bulk_setup_matches_individual_writes_after_real_boundary_records(
    workspace, state
):
    workspace.mkdir()
    sequential, bulk = (
        TransferStore(workspace / name) for name in ("sequential", "bulk")
    )
    original, other = profile(), profile()
    old = run(
        profile=original,
        state=state,
        issue=Issue.TRANSFER_FAILED if state == TransferState.FAILED else Issue.NONE,
    )
    filler = [run(profile=other, state=TransferState.SUCCEEDED) for _ in range(201)]
    for store in (sequential, bulk):
        store.save(original)
        store.save(other)
        store.record(old)
    for item in filler:
        sequential.record(item)
    seed_history(bulk, filler[:198])
    # These production calls cross the first pruning boundary exactly as before.
    for item in filler[198:]:
        bulk.record(item)
    assert bulk.history() == sequential.history()
    assert bulk.latest() == sequential.latest()
    assert bulk.history(bulk.history()[-1].run_id) == sequential.history(
        sequential.history()[-1].run_id
    )
    newer = replace(
        old, run_id=run().run_id, state=TransferState.SUCCEEDED, issue=Issue.NONE
    )
    for store in (sequential, bulk):
        store.record(newer)
    assert bulk.history() == sequential.history()
    assert bulk.latest() == sequential.latest()


def test_bulk_setup_failure_rolls_back_all_filler(workspace):
    store = TransferStore(workspace)
    old = run()
    store.record(old)
    with pytest.raises(OperationError, match=Issue.STATE_STORAGE):
        seed_history(store, [run(), old])
    assert store.history() == (old,)


def test_unit_configs_never_require_rclone_or_credentials(unit_configs):
    from btclone.infrastructure.credentials import backend

    service, root = unit_configs
    assert service.repository.active() is None
    assert service.executable.path == str(root / "unused-rclone.exe")
    assert service.protection_capable()
    with pytest.raises(pytest.fail.Exception, match="process or credential"):
        subprocess.Popen(["must-not-run.exe"])
    with pytest.raises(pytest.fail.Exception, match="process or credential"):
        backend()


@pytest.mark.parametrize("real,fixture", [(True, "unit_configs"), (False, "configs")])
def test_collection_rejects_real_and_unit_config_fixture_misclassification(
    real, fixture
):
    from conftest import pytest_collection_modifyitems

    item = SimpleNamespace(
        nodeid="tests/example.py::test_workflow",
        fixturenames=[fixture],
        get_closest_marker=lambda name: real,
    )
    with pytest.raises(pytest.UsageError, match="real integration/native"):
        pytest_collection_modifyitems([item])
