"""Concurrent mount consent never relaxes transfer review or writer guards."""

import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_transfers import profile, run

from btclone.application.mounts import MountService
from btclone.application.transfers import TransferService
from btclone.application.workload_guards import WorkloadGuards
from btclone.domain.models import Issue, OperationError
from btclone.domain.transfers import TransferState
from btclone.infrastructure.preview_catalog import PreviewCatalog


@pytest.mark.parametrize("closing", [False, True])
def test_cancelled_mount_check_never_warns_or_executes(closing, monkeypatch):
    from btclone.ui.transfer_review import start_reviewed

    pending = []
    owner = SimpleNamespace(
        closing=False,
        submit=lambda *a, **k: pending.append(a),
    )
    service = SimpleNamespace(
        cancel=threading.Event(),
        running_mounts=MagicMock(),
        execute=MagicMock(),
        revoke_review=MagicMock(),
    )
    controller = SimpleNamespace(
        owner=owner,
        service=service,
        _=lambda s: s,
        view=SimpleNamespace(table=MagicMock()),
        enable=MagicMock(),
        failed=MagicMock(),
        selection_changed=MagicMock(),
    )
    warning = MagicMock(return_value=True)
    monkeypatch.setattr("btclone.ui.transfer_review.confirmation", warning)
    start_reviewed(controller, run())
    assert controller.preparing and len(pending) == 1
    owner.closing = closing
    service.cancel.set()
    pending[0][1](True)
    if not closing:
        assert controller.preparing and len(pending) == 2
        pending[1][1](pending[1][0]())
        service.revoke_review.assert_called_once()
    assert not controller.preparing and len(pending) == (1 if closing else 2)
    warning.assert_not_called()
    service.execute.assert_not_called()
    assert controller.selection_changed.call_count == (0 if closing else 1)
    assert service.cancel.is_set()


def test_mount_process_evidence_ignores_dead_and_retained_mounts():
    mounts = MountService.__new__(MountService)
    mounts.processes = {}
    assert not mounts.running()
    mounts.processes["dead"] = SimpleNamespace(alive=lambda: False)
    assert mounts.active() and not mounts.running()
    mounts.processes["live"] = SimpleNamespace(alive=lambda: True)
    assert mounts.running()


def test_mount_consent_is_required_per_execution_and_rechecks_live_state(
    workspace, monkeypatch
):
    running = False
    config = SimpleNamespace(
        repository=SimpleNamespace(directory=workspace),
        guards=(
            guards := WorkloadGuards(
                mounts=SimpleNamespace(
                    active=lambda: running,
                    running=lambda: running,
                    remote_referenced=lambda c, r: False,
                    remote_recovering=lambda c, r: False,
                )
            )
        ),
        workloads=guards.active,
        running_mounts=lambda: running,
        remote_referenced=guards.remote_referenced,
        cancel=threading.Event(),
    )
    monkeypatch.setattr("btclone.application.transfers.RemoteService", lambda c: None)
    service = TransferService(config)
    p = profile()
    prepared = SimpleNamespace(context=object())
    monkeypatch.setattr("btclone.application.transfers.prepare", lambda *a: prepared)
    monkeypatch.setattr("btclone.application.transfers.revalidate", lambda *a: prepared)
    launch = MagicMock(return_value=run(profile=p, preview=False))
    monkeypatch.setattr(service, "_launch", launch)

    running = True
    service.save(p)
    service.preview(p.profile_id)
    launch.assert_called_once_with(p, prepared, preview=True, bisync_resync="")
    launch.reset_mock()
    review = run(profile=p, state=TransferState.REVIEW)

    def reviewed():
        service.discard_preview()
        service.preview_catalog = PreviewCatalog(workspace, review.run_id)
        service.preview_catalog.finish(True)
        service.review = review, prepared, time.monotonic()

    reviewed()
    with pytest.raises(OperationError, match=Issue.TRANSFER_MOUNTS):
        service.execute(review.run_id, confirmed=True)
    launch.assert_not_called()
    assert service.review is not None and not service.active()
    service.execute(review.run_id, confirmed=True, mounts_confirmed=True)
    assert service.review is None
    launch.assert_called_once_with(
        p, prepared, preview=False, additions_only=False, bisync_resync=""
    )

    # A preceding Yes cannot authorize the next attempt or replace review.
    launch.reset_mock()
    reviewed()
    with pytest.raises(OperationError, match=Issue.TRANSFER_MOUNTS):
        service.execute(review.run_id, confirmed=True)
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id, mounts_confirmed=True)
    launch.assert_not_called()
    reviewed()
    service.review = review, prepared, -1000000
    with pytest.raises(OperationError, match=Issue.TRANSFER_REVIEW):
        service.execute(review.run_id, confirmed=True, mounts_confirmed=True)
    launch.assert_not_called()

    # A mount appearing after the UI check still needs explicit consent.
    running = False
    assert not service.running_mounts()
    reviewed()
    running = True
    with pytest.raises(OperationError, match=Issue.TRANSFER_MOUNTS):
        service.execute(review.run_id, confirmed=True)
    running = False
    service.execute(review.run_id, confirmed=True)
    assert config.workloads() is False
    service.launching = True
    assert config.workloads()
    with pytest.raises(OperationError, match=Issue.TRANSFER_BUSY):
        service.execute(review.run_id, confirmed=True, mounts_confirmed=True)
    service.launching = False
    running = True
    assert config.workloads()  # Source/protection changes stay protected.
    service.delete(p.profile_id)
    assert not service.profiles()
