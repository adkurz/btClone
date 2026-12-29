"""Exit decisions must survive a busy worker without losing or replaying jobs."""

from unittest.mock import MagicMock

import pytest
import wx
from test_background_polling import polling as polling
from test_transfer_queue import queue as queue

from btclone.domain.models import Issue, OperationError
from btclone.ui.scheduling import SchedulingController
from btclone.ui.transfer_exit import TransferExit


@pytest.mark.parametrize("failure", [None, Issue.STATE_STORAGE, Issue.QUEUE_CHANGED])
def test_exit_discards_once_after_foreground_work(polling, queue, monkeypatch, failure):
    owner, transfer = polling.owner, polling.transfer
    jobs, profile, binding = queue
    original = jobs.add(profile, binding)
    transfer.service.queue = jobs
    transfer.queue.view.snapshot = original
    transfer.queue.render = lambda snapshot: setattr(
        transfer.queue.view, "snapshot", snapshot
    )
    transfer.blocks_exit = lambda: False
    transfer.enable = MagicMock()
    transfer.scheduling = SchedulingController(transfer, None)
    gate = transfer.exit = TransferExit(transfer)
    owner.error = MagicMock()
    owner.desktop.exit = MagicMock(side_effect=gate.request)
    dialog = MagicMock()
    dialog.return_value.ShowModal.return_value = wx.ID_NO
    monkeypatch.setattr(wx, "MessageDialog", dialog)
    monkeypatch.setattr(wx, "GetTopLevelWindows", list)
    clear = MagicMock(wraps=jobs.change)
    if failure == Issue.STATE_STORAGE:
        clear.side_effect = OperationError(Issue.STATE_STORAGE)
    monkeypatch.setattr(jobs, "change", clear)

    def foreground():
        if failure == Issue.QUEUE_CHANGED:
            jobs.add(profile, binding)

    owner.submit(foreground, lambda _: None, "configuration")
    assert owner.busy and not owner.background
    assert not gate.request() and transfer.scheduling.launch_paused
    assert not gate.request() and not gate.poll()
    clear.assert_not_called()
    polling.finish()
    assert gate.poll() and owner.busy
    assert not gate.request() and not gate.poll()
    polling.finish()
    if failure == Issue.QUEUE_CHANGED:
        clear.assert_not_called()
    else:
        clear.assert_called_once_with("clear")
    dialog.return_value.ShowModal.assert_called_once_with()
    if failure:
        owner.error.assert_called_once_with(failure)
        saved = jobs.store.load()
        assert saved.manual[0] == original.manual[0]
        assert len(saved.manual) == (2 if failure == Issue.QUEUE_CHANGED else 1)
        assert not gate.poll() and not transfer.scheduling.launch_paused
        owner.desktop.exit.assert_not_called()
        dialog.return_value.ShowModal.return_value = wx.ID_YES
        assert gate.request()
    else:
        assert not jobs.store.load().manual
        assert gate.poll() and not gate.poll()
        owner.desktop.exit.assert_called_once_with()
        assert transfer.scheduling.launch_paused
        owner.error.assert_not_called()
