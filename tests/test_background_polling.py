"""Slow supervision must not starve another owner of the serialized worker."""

import queue
from collections import deque
from threading import Event
from types import MethodType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.models import Issue, OperationError
from btclone.domain.transfer_queue import QueueSnapshot
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.controller import Controller
from btclone.ui.mount_controller import MountController
from btclone.ui.scheduling import SchedulingController
from btclone.ui.transfer_controller import TransferController
from btclone.ui.transfer_exit import TransferExit


@pytest.fixture
def polling(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr("time.monotonic", lambda: clock.now)
    owner = Controller.__new__(Controller)
    owner.busy = owner.background = owner.closing = False
    owner.after_background = deque()
    owner._delivering = 0
    owner._poll_transfers_first = False
    owner._ = lambda text: text
    owner.frame = MagicMock()
    owner.configuration = None
    owner.startup_discovery = False
    owner.events = []
    owner.operation_activity = OperationActivity(MagicMock())
    owner.results = queue.Queue(maxsize=4)
    pending, calls, delivered = [], [], []
    owner.executor = SimpleNamespace(submit=pending.append)
    owner.desktop = SimpleNamespace(poll=MagicMock(return_value=False))
    owner._enable = MagicMock()
    owner.render_activity = MagicMock()
    owner.activity_status = MagicMock()
    owner._dispose = MagicMock()

    def observe():
        calls.append("mount")
        return "mount"

    mount = SimpleNamespace(
        owner=owner,
        loaded=True,
        next_poll=0.0,
        service=SimpleNamespace(
            active=lambda: True,
            supervisor=SimpleNamespace(pending=lambda: False),
            take_configuration_view=lambda: None,
        ),
        activity=SimpleNamespace(pending=False),
        notifications=SimpleNamespace(inspection_failed=MagicMock()),
        observe=observe,
        observed=delivered.append,
    )
    mount.poll = MethodType(MountController.poll, mount)
    owner.mounts = mount

    def reload():
        def work():
            calls.append("transfer")
            return "transfer"

        owner.submit(work, delivered.append, "transfer", background=True)

    transfer = SimpleNamespace(
        owner=owner,
        history=MagicMock(),
        queue=SimpleNamespace(
            pending=False,
            storage_error=False,
            render=MagicMock(),
            view=SimpleNamespace(snapshot=QueueSnapshot()),
        ),
        loaded=True,
        next_poll=0.0,
        service=SimpleNamespace(
            active=lambda: True,
            take_configuration_view=lambda: None,
            queue=SimpleNamespace(snapshot=QueueSnapshot()),
        ),
        scheduling=SimpleNamespace(opened=False, service=None, poll=lambda: None),
        recovery=SimpleNamespace(poll=lambda: False),
        reload=reload,
    )
    transfer.poll = MethodType(TransferController.poll, transfer)
    owner.transfers = transfer

    def finish():
        assert len(pending) == 1
        # Both supervisors are overdue again after each batch, regardless of
        # how many timer ticks happened while it owned the worker.
        for _ in range(4):
            owner._drain(None)
        assert len(pending) == 1
        clock.now += 3.0
        pending.pop(0)()
        owner._drain(None)

    return SimpleNamespace(
        owner=owner,
        mount=mount,
        transfer=transfer,
        calls=calls,
        delivered=delivered,
        pending=pending,
        finish=finish,
    )


def test_slow_batches_alternate_without_overlapping_workers(polling):
    for _ in range(8):
        polling.owner._drain(None)
        polling.finish()
    assert polling.calls == ["mount", "transfer"] * 4
    assert polling.delivered == polling.calls


def test_session_end_defers_mount_readback_but_keeps_transfer_supervision(polling):
    owner = polling.owner
    owner.desktop.poll.return_value = True
    owner._drain(None)
    polling.finish()
    assert polling.calls == ["transfer"]

    owner.desktop.poll.return_value = False
    owner._drain(None)
    polling.finish()
    assert polling.calls == ["transfer", "mount"]


def test_failed_mount_poll_still_yields_to_transfer_supervision(polling):
    def failed():
        polling.calls.append("failed mount")
        raise OperationError(Issue.RC)

    polling.mount.observe = failed
    for _ in range(4):
        polling.owner._drain(None)
        polling.finish()
    assert polling.calls == ["failed mount", "transfer"] * 2
    assert polling.delivered == ["transfer"] * 2
    assert polling.owner.frame.mounts.status.set_text.call_count == 2
    assert [
        call.args
        for call in polling.mount.notifications.inspection_failed.call_args_list
    ] == [
        (Issue.RC,),
        (Issue.RC,),
    ]


def test_due_schedules_are_dispatched_despite_continuous_mount_work(
    polling, monkeypatch
):
    transfer = polling.transfer
    transfer.service.active = lambda: False
    transfer.preparing = False
    transfer.preview_dialog = None
    transfer.failed = MagicMock()
    transfer.service.cancel = Event()

    def tick(*, event, dispatch, reset_cancel):
        assert event is None and dispatch and not reset_cancel
        polling.calls.append("schedule")

    scheduler = SimpleNamespace(tick=tick)
    transfer.scheduling = SchedulingController(transfer, scheduler)
    monkeypatch.setattr("btclone.ui.scheduling.wx.GetTopLevelWindows", lambda: [])
    for _ in range(6):
        polling.owner._drain(None)
        polling.finish()
    assert polling.calls == ["mount", "schedule"] * 3
    assert transfer.queue.render.call_count == 3


def test_queued_schedule_cannot_launch_during_exit_mount_check(polling):
    owner, transfer = polling.owner, polling.transfer
    owner.desktop.exit_requested = True
    transfer.blocks_exit = lambda: False
    transfer.enable = MagicMock()
    transfer.service.cancel = Event()
    transfer.service.cancel.set()
    scheduling = transfer.scheduling = SchedulingController(transfer, None)
    transfer.exit = TransferExit(transfer)

    def decline_mount_stop():
        with scheduling.dispatch(reset_cancel=True) as allowed:
            assert not allowed and transfer.service.cancel.is_set()
        return False

    owner.mounts.request_exit = decline_mount_stop
    event = MagicMock()
    owner._close(event)
    event.Veto.assert_called_once_with()
    assert not owner.closing
    with scheduling.dispatch(reset_cancel=True) as allowed:
        assert allowed and not transfer.service.cancel.is_set()


@pytest.mark.parametrize("missing", ["mounts", "transfers"])
def test_absent_supervisor_does_not_waste_worker_opportunities(polling, missing):
    setattr(polling.owner, missing, None)
    for _ in range(3):
        polling.owner._drain(None)
        polling.finish()
    assert polling.calls == ["transfer" if missing == "mounts" else "mount"] * 3


def test_not_due_supervisor_does_not_block_the_other(polling):
    polling.owner._poll_transfers_first = True
    polling.transfer.next_poll = float("inf")
    for _ in range(3):
        polling.owner._drain(None)
        polling.finish()
    assert polling.calls == ["mount"] * 3


def test_queued_foreground_work_precedes_further_supervision(polling):
    owner = polling.owner
    owner._drain(None)
    owner.submit(
        lambda: polling.calls.append("foreground"), lambda _: None, "configuration"
    )
    polling.finish()
    assert owner.busy and len(polling.pending) == 1
    polling.finish()
    owner._drain(None)
    polling.finish()
    assert polling.calls == ["mount", "foreground", "transfer"]


def test_background_completion_does_not_enable_actions_during_queued_follow_up(polling):
    owner = polling.owner
    owner._drain(None)
    owner.submit(lambda: None, lambda _: None, "configuration")
    polling.finish()
    assert owner.busy and not owner.background
    assert owner._enable.call_args_list
    assert all(call.args == (False,) for call in owner._enable.call_args_list)
    polling.finish()
    assert not owner.busy
    assert owner._enable.call_args.args == (True,)


def test_closing_delivers_no_new_background_work(polling):
    polling.owner._drain(None)
    polling.owner.closing = True
    polling.finish()
    polling.owner._dispose.assert_called_once_with()
    assert polling.calls == ["mount"] and not polling.pending


def test_queued_result_precedes_unrelated_native_polling(polling):
    owner = polling.owner
    owner._drain(None)
    polling.pending.pop(0)()
    owner.desktop.poll.reset_mock()
    owner.desktop.poll.side_effect = RuntimeError("private-poll-canary")
    owner._drain(None)
    assert polling.delivered == ["mount"] and not owner.busy
    owner.desktop.poll.assert_not_called()
