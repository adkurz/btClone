"""An absent schedule cannot be created against another configuration's path."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
import wx
from test_scheduling import schedule as schedule
from test_transfers import profile

from btclone.domain.models import OperationError
from btclone.ui.scheduling import SchedulingController
from btclone.ui.transfer_controller import TransferController


def test_shutdown_pause_detects_admitted_dispatch_and_defers_queued_work(monkeypatch):
    parent = SimpleNamespace(
        owner=MagicMock(),
        loaded=True,
        preparing=False,
        preview_dialog=None,
        service=SimpleNamespace(active=lambda: False),
        failed=MagicMock(),
    )
    scheduler = MagicMock()
    controller = SchedulingController(parent, scheduler)
    monkeypatch.setattr(wx, "GetTopLevelWindows", list)
    assert controller.poll()
    work = parent.owner.submit.call_args.args[0]
    with controller.dispatch() as dispatch:
        assert dispatch and controller.pause()
    assert work() is None
    scheduler.tick.assert_not_called()
    controller.resume()
    assert work() is scheduler.tick.return_value


def test_new_schedule_requires_its_profiles_active_binding():
    transfer = profile()
    owner = MagicMock()
    owner.busy = owner.closing = False
    service = MagicMock()
    service.store.schedules.return_value = ()
    parent = SimpleNamespace(
        owner=owner,
        view=SimpleNamespace(selected=lambda: transfer),
        service=MagicMock(),
    )
    parent.service.configurations.verified_active.return_value.config_id = str(uuid4())
    controller = SchedulingController(parent, service)
    controller.open()
    work = owner.submit.call_args.args[0]
    with pytest.raises(OperationError, match="config_conflict"):
        work()
    service.store.save.assert_not_called()


def test_pending_automatic_preview_is_polled_again_after_modal_deferral():
    parent = SimpleNamespace(
        owner=SimpleNamespace(busy=False, closing=False),
        next_poll=0,
        recovery=MagicMock(),
        loaded=True,
        service=MagicMock(),
        scheduling=SimpleNamespace(
            opened=False,
            service=SimpleNamespace(pending_preview=object()),
            poll=MagicMock(),
        ),
        reload=MagicMock(),
    )
    parent.recovery.poll.return_value = False
    parent.service.active.return_value = False
    TransferController.poll(parent)
    parent.reload.assert_called_once_with()
    parent.scheduling.poll.assert_not_called()


@pytest.mark.parametrize("background,submitted", [(True, True), (False, False)])
def test_schedule_action_uses_foreground_queue_during_background_work(
    background, submitted
):
    owner = MagicMock()
    owner.busy = True
    owner.background = background
    owner.closing = False
    parent = SimpleNamespace(owner=owner, view=MagicMock())
    controller = SchedulingController(parent, MagicMock())
    controller.open()
    assert owner.submit.called is submitted


@pytest.mark.parametrize("construction_failure", [False, True])
def test_schedule_construction_cannot_be_preempted_by_source_recovery(
    schedule, monkeypatch, construction_failure
):
    owner = MagicMock()
    owner.busy = owner.closing = False
    parent = SimpleNamespace(
        owner=owner,
        view=MagicMock(),
        service=MagicMock(),
        recovery=MagicMock(),
        loaded=True,
        next_poll=0,
    )
    parent.view.selected.return_value = schedule.profile
    parent.service.active.return_value = False
    parent.scheduling = controller = SchedulingController(parent, MagicMock())
    dialog = MagicMock()
    dialog.ShowModal.return_value = wx.ID_CANCEL

    def construct(*args):
        # Native construction can dispatch events before ShowModal begins.
        TransferController.poll(parent)
        parent.recovery.poll.assert_not_called()
        if construction_failure:
            raise RuntimeError("injected native construction failure")
        return dialog

    monkeypatch.setattr("btclone.ui.scheduling.ScheduleDialog", construct)
    controller.open()
    show = owner.submit.call_args.args[1]
    if construction_failure:
        with pytest.raises(RuntimeError, match="construction failure"):
            show((schedule, (schedule.profile,), ()))
        dialog.Destroy.assert_not_called()
    else:
        show((schedule, (schedule.profile,), ()))
        dialog.Destroy.assert_called_once()
    assert not controller.opened
