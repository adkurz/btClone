"""Failure cleanup keeps the original error and exact configuration delivery order."""

import queue
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.ui.controller import Controller


@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("unexpected", [None, False, True])
def test_operation_callbacks_wait_for_configuration_and_preserve_errors(
    monkeypatch, deferred, unexpected
):
    delivered = []
    view = ConfigView(None, ConfigState.UNAVAILABLE)
    owner = Controller.__new__(Controller)
    owner.transfers = None
    owner.busy = owner.background = deferred
    owner.closing = False
    owner.after_background = None
    owner._ = lambda text: text
    owner._enable = lambda enabled: None
    owner.frame = SimpleNamespace(SetStatusText=lambda text: None)
    owner.logger = MagicMock()
    owner.events = []
    owner.results = queue.Queue()
    owner.mounts = SimpleNamespace(
        service=SimpleNamespace(take_configuration_view=lambda: view)
    )
    owner.configuration = SimpleNamespace(
        render=lambda value: delivered.append(("configuration", value))
    )
    owner.error = lambda issue: delivered.append(("error", issue))
    owner.executor = SimpleNamespace(submit=lambda work: work())
    event = object()
    record = MagicMock(return_value=event)
    monkeypatch.setattr("btclone.ui.controller.record", record)

    def work():
        if unexpected is None:
            return Issue.NONE
        raise (
            OSError("private-canary")
            if unexpected
            else OperationError(Issue.MOUNT_START)
        )

    success = MagicMock(side_effect=lambda value: delivered.append(("success", value)))
    owner.submit(
        work,
        success,
        "mount",
        failed=lambda issue: delivered.append(("failed", issue)),
    )
    if deferred:
        assert owner.results.empty() and owner.after_background is not None
        owner.busy = owner.background = False
        owner.after_background()
    assert not delivered and not owner.events
    owner.results.get_nowait()()
    if unexpected is None:
        assert delivered == [("configuration", view), ("success", Issue.NONE)]
        success.assert_called_once_with(Issue.NONE)
        record.assert_called_once_with(owner.logger, "mount", Issue.NONE)
        assert owner.events == [event]
        return
    issue = Issue.UNEXPECTED if unexpected else Issue.MOUNT_START
    assert delivered == [
        ("configuration", view),
        ("failed", issue),
        ("error", issue),
    ]
    success.assert_not_called()
    record.assert_called_once_with(owner.logger, "error", issue)
    assert owner.events == [event]
