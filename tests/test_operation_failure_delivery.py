"""Failure cleanup keeps the original error and exact configuration delivery order."""

import queue
from collections import deque
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from btclone.domain.configuration import ConfigState, ConfigView
from btclone.domain.models import Issue, OperationError
from btclone.infrastructure.operation_activity import OperationActivity
from btclone.ui.controller import Controller


def test_invalid_activity_code_is_rejected_before_any_operation_runs():
    owner = Controller.__new__(Controller)
    work = MagicMock()
    with pytest.raises(ValueError, match="Unknown activity code"):
        owner.submit(work, MagicMock(), "private-invalid-code")
    work.assert_not_called()


def test_activity_warning_does_not_touch_a_frame_closed_by_completion():
    owner = Controller.__new__(Controller)
    owner.closing = True
    owner.activity_issue = Issue.NONE
    owner.frame = MagicMock()
    owner.frame.SetStatusText.side_effect = RuntimeError("Destroyed frame")
    owner.activity_status(Issue.ACTIVITY_STORAGE)
    assert owner.activity_issue == Issue.ACTIVITY_STORAGE
    owner.frame.SetStatusText.assert_not_called()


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
    owner.after_background = deque()
    owner._delivering = 0
    owner._ = lambda text: text
    owner._enable = lambda enabled: None
    owner.frame = SimpleNamespace(SetStatusText=lambda text: None)
    owner.logger = MagicMock()
    owner.operation_activity = OperationActivity(owner.logger)
    owner.activity_status = MagicMock()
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
        assert owner.results.empty() and owner.after_background
        owner.busy = owner.background = False
        owner.after_background.popleft()[1]()
    assert not delivered and not owner.events
    owner.results.get_nowait()()
    if unexpected is None:
        assert delivered == [("configuration", view), ("success", Issue.NONE)]
        success.assert_called_once_with(Issue.NONE)
        owner.logger.info.assert_called_once()
        assert [(event.code, event.issue) for event in owner.events] == [
            ("mount", Issue.NONE)
        ]
        owner.activity_status.assert_called_once_with(Issue.NONE)
        return
    issue = Issue.UNEXPECTED if unexpected else Issue.MOUNT_START
    assert delivered == [
        ("configuration", view),
        ("failed", issue),
        ("error", issue),
    ]
    success.assert_not_called()
    owner.logger.info.assert_called_once()
    assert [(event.code, event.issue) for event in owner.events] == [("error", issue)]
    owner.activity_status.assert_called_once_with(Issue.NONE)


@pytest.mark.parametrize(
    "deferred,background", [(False, False), (False, True), (True, False)]
)
@pytest.mark.parametrize("outcome", ["saved", "typed", "unexpected"])
def test_logging_failure_keeps_actual_result_and_configuration_order(
    deferred, outcome, background
):
    delivered, calls = [], []
    view = ConfigView(None, ConfigState.CHANGED)
    owner = Controller.__new__(Controller)
    owner.busy = owner.background = deferred
    owner.closing = False
    owner.after_background = deque()
    owner._delivering = 0
    owner._ = lambda text: text
    owner._enable = lambda enabled: None
    owner.frame = SimpleNamespace(SetStatusText=lambda text: None)
    owner.logger = MagicMock()
    owner.logger.info.side_effect = OSError("private-logging-canary")
    owner.operation_activity = OperationActivity(owner.logger)
    owner.events = []
    owner.results = queue.Queue()
    owner.mounts = None
    owner.transfers = SimpleNamespace(
        service=SimpleNamespace(take_configuration_view=lambda: view)
    )
    owner.configuration = SimpleNamespace(
        render=lambda value: delivered.append(("configuration", value))
    )
    owner.error = lambda issue: delivered.append(("error", issue))
    owner.activity_status = lambda issue: delivered.append(("logging", issue))
    owner.executor = SimpleNamespace(submit=lambda work: work())

    def work():
        calls.append(True)
        if outcome != "saved":
            raise (
                OperationError(Issue.CONFIG_CONFLICT)
                if outcome == "typed"
                else RuntimeError("private-operation-canary")
            )
        return "durably saved"

    # Queueing foreground work behind a background operation must preserve the
    # same failed callback. Background polling itself is not a deferred action.
    owner.submit(
        work,
        lambda value: delivered.append(("success", value)),
        "transfer",
        background=background and not deferred,
        failed=lambda issue: delivered.append(("failed", issue)),
    )
    if deferred:
        assert owner.after_background and not calls
        owner.busy = owner.background = False
        owner.after_background.popleft()[1]()
    assert calls == [True] and not delivered
    owner.results.get_nowait()()
    assert delivered[0] == ("configuration", view)
    if outcome == "saved":
        assert delivered[1] == ("success", "durably saved")
        assert not any(key in {"failed", "error"} for key, _ in delivered)
    else:
        issue = Issue.CONFIG_CONFLICT if outcome == "typed" else Issue.UNEXPECTED
        assert delivered[1] == ("failed", issue)
        if not (background and not deferred):
            assert delivered[2] == ("error", issue)
    if outcome != "saved" or not (background and not deferred):
        assert delivered[-1] == ("logging", Issue.ACTIVITY_STORAGE)
    assert "canary" not in repr(owner.events)
    assert calls == [True]
